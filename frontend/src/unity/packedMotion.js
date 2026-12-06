/**
 * Packed landmark motion: the same track as a composed motion payload, with each channel stored
 * as one flat Float32Array instead of nested `[frame][landmark][xyz]` arrays.
 *
 * Why it exists: a composed chunk is a few hundred thousand tiny JS arrays. Handing that to the
 * avatar iframe with `postMessage` structured-clones every one of them on the iframe's main thread
 * (measured: ~45 ms for a 20 s chunk, ~190 ms for a 65 s one, before GC), and that thread is the
 * one streaming frames to Unity. Unity blends to its bind pose once its newest frame is 0.2 s
 * old, so a long enough clone shows up as a frozen avatar followed by a T-pose flash. Flat typed
 * arrays clone as a single memory copy (or move, with a transfer list), so a chunk can be queued
 * on the avatar while another is playing without disturbing it.
 *
 * The samples are bit-for-bit the recorded values rounded to float32 (about 7 significant digits),
 * so the motion itself is unchanged.
 *
 * Shared by the Signora frontend (SignoraPlayer) and, through extension/tools/sync-vendor.mjs, the
 * Chrome extension's service worker and content script. Framework-free and DOM-free.
 */

export const PACKED_MOTION_VERSION = 1

// Channel name in a composed payload -> [field in a packed payload, values per frame].
const CHANNELS = [
  ['pose', 'poseData', 33 * 3],
  ['leftHand', 'leftHandData', 21 * 3],
  ['rightHand', 'rightHandData', 21 * 3],
]
const FACE = ['faceBlendshapes', 'faceData', 52]

export function isPackedMotion(payload) {
  return Boolean(payload) && payload.packed === PACKED_MOTION_VERSION
}

function flatten(frames, width, frameCount) {
  const out = new Float32Array(frameCount * width)
  let k = 0
  for (let f = 0; f < frameCount; f += 1) {
    const frame = frames[f]
    for (let p = 0; p < frame.length; p += 1) {
      const point = frame[p]
      if (typeof point === 'number') {
        out[k] = point
        k += 1
      } else {
        out[k] = point[0]
        out[k + 1] = point[1]
        out[k + 2] = point[2]
        k += 3
      }
    }
  }
  if (k !== out.length) throw new Error(`Cannot pack motion: expected ${out.length} values, found ${k}.`)
  return out
}

/**
 * Pack a composed motion payload. Everything other than the landmark channels (segments,
 * blendQuality, timing hints, a neutral pose, ...) is carried across unchanged.
 */
export function packMotion(motion) {
  if (isPackedMotion(motion)) return motion
  const frameCount = Number(motion?.frameCount)
  if (!Number.isInteger(frameCount) || frameCount < 1) throw new Error('Cannot pack motion: invalid frameCount.')
  const packed = { ...motion, packed: PACKED_MOTION_VERSION }
  for (const [name, field, width] of CHANNELS) {
    if (!Array.isArray(motion[name]) || motion[name].length !== frameCount) {
      throw new Error(`Cannot pack motion: ${name} does not have ${frameCount} frames.`)
    }
    packed[field] = flatten(motion[name], width, frameCount)
    delete packed[name]
  }
  const [faceName, faceField, faceWidth] = FACE
  if (Array.isArray(motion[faceName])) {
    packed[faceField] = flatten(motion[faceName], faceWidth, frameCount)
  }
  delete packed[faceName]
  return packed
}

/** The ArrayBuffers of a packed motion, for a postMessage transfer list. */
export function packedBuffers(packed) {
  return [...CHANNELS.map(([, field]) => field), FACE[1]]
    .map((field) => packed[field]?.buffer)
    .filter((buffer) => buffer instanceof ArrayBuffer)
}

function toBase64(floats) {
  const bytes = new Uint8Array(floats.buffer, floats.byteOffset, floats.byteLength)
  if (typeof bytes.toBase64 === 'function') return bytes.toBase64()
  let binary = ''
  for (let i = 0; i < bytes.length; i += 0x8000) {
    binary += String.fromCharCode.apply(null, bytes.subarray(i, i + 0x8000))
  }
  return btoa(binary)
}

function fromBase64(text) {
  let bytes
  if (typeof Uint8Array.fromBase64 === 'function') {
    bytes = Uint8Array.fromBase64(text)
  } else {
    const binary = atob(text)
    bytes = new Uint8Array(binary.length)
    for (let i = 0; i < binary.length; i += 1) bytes[i] = binary.charCodeAt(i)
  }
  // A fresh, aligned buffer of exactly this channel, so it can be transferred on its own.
  return new Float32Array(bytes.buffer, bytes.byteOffset, bytes.byteLength / 4)
}

/**
 * JSON-safe form of a packed motion (each channel as base64 text), for channels that only carry
 * JSON such as chrome.runtime messaging between the extension's service worker and content script.
 */
export function encodePackedMotion(packed) {
  const encoded = { ...packed, encoding: 'base64-f32le' }
  for (const field of [...CHANNELS.map(([, f]) => f), FACE[1]]) {
    if (packed[field]) encoded[field] = toBase64(packed[field])
  }
  return encoded
}

export function decodePackedMotion(encoded) {
  if (!encoded || encoded.packed !== PACKED_MOTION_VERSION || encoded.encoding !== 'base64-f32le') {
    throw new Error('Not an encoded packed motion.')
  }
  const packed = { ...encoded }
  delete packed.encoding
  for (const field of [...CHANNELS.map(([, f]) => f), FACE[1]]) {
    if (typeof encoded[field] === 'string') packed[field] = fromBase64(encoded[field])
  }
  return packed
}

/** The packed counterpart of canonicalFrame.assertPayloadShape: same rules, flat storage. */
export function assertPackedShape(packed) {
  const problems = []
  const frameCount = packed?.frameCount
  if (!Number.isInteger(frameCount) || frameCount < 1) problems.push('invalid frameCount')
  if (!Number.isFinite(packed?.fps) || !(packed.fps > 0)) problems.push(`invalid fps ${packed?.fps}`)
  const checkChannel = (field, width, range = null) => {
    const data = packed?.[field]
    if (!(data instanceof Float32Array) || data.length !== frameCount * width) {
      problems.push(`${field} must hold ${frameCount} frames of ${width} values`)
      return
    }
    for (let i = 0; i < data.length; i += 1) {
      const value = data[i]
      if (!Number.isFinite(value) || (range && (value < range[0] || value > range[1]))) {
        problems.push(`${field} contains invalid values`)
        return
      }
    }
  }
  for (const [, field, width] of CHANNELS) checkChannel(field, width)
  if (packed?.faceData !== undefined || packed?.faceBlendshapeNames !== undefined) {
    if (!Array.isArray(packed?.faceBlendshapeNames) || packed.faceBlendshapeNames.length !== FACE[2]) {
      problems.push(`faceBlendshapeNames must list ${FACE[2]} channels`)
    }
    checkChannel(FACE[1], FACE[2], [0, 1])
  }
  if (packed?.segments) {
    let cursor = 0
    for (const segment of packed.segments) {
      if (!Number.isInteger(segment.startFrame) || !Number.isInteger(segment.endFrame)
          || segment.startFrame !== cursor || segment.endFrame <= segment.startFrame) problems.push('invalid segment coverage')
      cursor = segment.endFrame
    }
    if (cursor !== frameCount) problems.push('segments do not cover the full track')
  }
  if (problems.length) throw new Error(`Landmark payload is unusable: ${[...new Set(problems)].join('; ')}`)
}

function points(data, width, i, j, f) {
  const count = width / 3
  const a = i * width
  const b = j * width
  const out = new Array(count)
  for (let p = 0; p < count; p += 1) {
    const x = a + p * 3
    const y = b + p * 3
    out[p] = f <= 0 || i === j
      ? [data[x], data[x + 1], data[x + 2]]
      : [
          data[x] + (data[y] - data[x]) * f,
          data[x + 1] + (data[y + 1] - data[x + 1]) * f,
          data[x + 2] + (data[y + 2] - data[x + 2]) * f,
        ]
  }
  return out
}

function scalars(data, width, i, j, f) {
  const out = new Array(width)
  for (let k = 0; k < width; k += 1) {
    const a = data[i * width + k]
    out[k] = f <= 0 || i === j ? a : a + (data[j * width + k] - a) * f
  }
  return out
}

/**
 * The pose at `time` seconds, linearly blended between the two bracketing frames - the same
 * result SignoraPlayer's sampler gives for the nested form of this track.
 */
export function samplePacked(packed, time) {
  const { frameCount, fps } = packed
  const exact = Math.max(time * fps, 0)
  const i = Math.min(Math.floor(exact), frameCount - 1)
  const j = Math.min(i + 1, frameCount - 1)
  const f = exact - i
  return {
    index: i,
    pose: points(packed.poseData, CHANNELS[0][2], i, j, f),
    leftHand: points(packed.leftHandData, CHANNELS[1][2], i, j, f),
    rightHand: points(packed.rightHandData, CHANNELS[2][2], i, j, f),
    faceBlendshapes: packed.faceData ? scalars(packed.faceData, FACE[2], i, j, f) : null,
  }
}
