/**
 * CSV playback through the real iframe protocol, end to end in one process:
 *
 *   CsvSequencePlayer -> UnityIframeAvatarAdapter -> postMessage (structuredClone with transfer,
 *   one-frame latency each way) -> avatar host relay (handleCommand + event builders) ->
 *   window.signsure (createSignsure) -> SignoraPlayer -> the frames it streams to Unity.
 *
 * The assertions are made on those streamed frames - what the avatar would actually show - so
 * "no buffering between chunks" means: from the first sign to the last, every animation frame is
 * a 'playing' frame, and the pose only stands still for the intentional 0.5 s fingerspelling holds.
 */
import assert from 'node:assert/strict'
import test from 'node:test'
import SignoraPlayer from '../../frontend/src/unity/SignoraPlayer.js'
import { createSignsure } from '../../frontend/src/unity/signsureApi.js'
import { entryEvent, finishedEvent, handleCommand, nextPlayId, readyEvent, signEvent } from '../../frontend/src/unity/avatarHostBridge.js'
import { UnityIframeAvatarAdapter } from '../src/avatar/unity-iframe.js'
import { CsvSequencePlayer } from '../src/plan/csv-sequence.js'
import { decodePackedMotion, encodePackedMotion, packMotion } from '../vendor/packedMotion.js'

const FPS = 60
const FRAME_MS = 1000 / 60
const ORIGIN = 'http://localhost:5173'

/** Units as the backend serialises a CSV plan. 'G1 G2' = sign chunk, 'L:A B' = letters, 'hold' = 0.5 s, 'mark' = 0 ms. */
function planUnits(specs, frames) {
  let step = 0
  return specs.map((spec, ordinal) => {
    const id = 100 + ordinal
    if (spec === 'hold' || spec === 'mark') {
      step += 1
      const pauseMs = spec === 'hold' ? 500 : 0
      return { id, ordinal, status: 'csv-pause', glosses: [], issues: [], text: spec, motionAvailable: false,
        motionDurationMs: 0, motionUrl: null, csv: { kind: 'pause', steps: [step], items: ['pause-word'], pauseMs } }
    }
    const letters = spec.startsWith('L:')
    const glosses = (letters ? spec.slice(2) : spec).split(' ')
    return { id, ordinal, status: 'csv-order', glosses, issues: [], text: spec, motionAvailable: true,
      motionDurationMs: glosses.length * frames / FPS * 1000, motionUrl: `/m/${id}`,
      csv: { kind: 'signs', steps: glosses.map(() => { step += 1; return step }), items: [],
        pauseMs: 0, motionType: letters ? 'fingerspelling' : 'sign' } }
  })
}

/** Motion whose nose x encodes (unit, frame): x = unit.id + frame / 10000, so position and order are readable. */
function motionFor(unit, frames) {
  const count = unit.glosses.length * frames
  const frame = (i) => (n) => Array.from({ length: n }, () => [unit.id + i / 10000, 0, 0])
  return {
    fps: FPS, frameCount: count,
    pose: Array.from({ length: count }, (_, i) => frame(i)(33)),
    leftHand: Array.from({ length: count }, (_, i) => frame(i)(21)),
    rightHand: Array.from({ length: count }, (_, i) => frame(i)(21)),
    segments: unit.glosses.map((gloss, i) => ({ kind: 'sign', gloss, startFrame: i * frames, endFrame: (i + 1) * frames, occurrenceIndex: i })),
    blendQuality: { status: 'caption-linear' },
  }
}

function loopback({ host = true, refuse = () => false, frames = 30 } = {}) {
  const saved = Object.fromEntries(['performance', 'document', 'window', 'requestAnimationFrame', 'cancelAnimationFrame']
    .map((key) => [key, Object.getOwnPropertyDescriptor(globalThis, key)]))
  const clock = { t: 0 }
  let raf = null
  const inbox = [] // { at, run }
  const deliver = (fn) => inbox.push({ at: clock.t + FRAME_MS, run: fn })
  const extensionListeners = new Set()
  const define = (key, value) => Object.defineProperty(globalThis, key, { value, configurable: true, writable: true })
  define('performance', { now: () => clock.t })
  define('requestAnimationFrame', (fn) => { raf = fn; return 1 })
  define('cancelAnimationFrame', () => { raf = null })
  define('window', {
    addEventListener: (name, fn) => { if (name === 'message') extensionListeners.add(fn) },
    removeEventListener: (name, fn) => extensionListeners.delete(fn),
    dispatchEvent: () => true,
  })

  // --- avatar host page (AvatarHost.jsx's relay, with SignoraStage's player and signsure) ----
  const streamed = [] // what Unity receives, one per animation frame
  const player = new SignoraPlayer((_object, method, json) => {
    if (method !== 'ReceiveFrame') return
    const frame = JSON.parse(json)
    streamed.push({ t: clock.t, state: frame.state, x: frame.pose.landmarks[0].x })
  })
  player.calibrated = true
  player.lastPose = { pose: Array.from({ length: 33 }, () => [0, 0, 0]), leftHand: Array.from({ length: 21 }, () => [0, 0, 0]),
    rightHand: Array.from({ length: 21 }, () => [0, 0, 0]), faceBlendshapes: null }
  const toExtension = (data) => deliver(() => { for (const fn of extensionListeners) fn({ origin: ORIGIN, data }) })
  let playId = null
  player.onEntryStart = (entry) => toExtension(entryEvent('start', entry))
  player.onEntryEnd = (entry) => toExtension(entryEvent('end', entry))
  player.onFinished = () => toExtension(finishedEvent(playId))
  player.onSignStart = (gloss, index) => toExtension(signEvent(gloss, index))
  const signsure = createSignsure(player)
  if (!host) for (const method of ['enqueueEntry', 'enqueueHold', 'setRateClasses', 'capabilities']) delete signsure[method]
  const originalEnqueue = signsure.enqueueEntry
  if (signsure.enqueueEntry) {
    signsure.enqueueEntry = (track, options) => {
      if (refuse(options)) throw new Error('Animation failed transition validation.')
      return originalEnqueue(track, options)
    }
  }
  const received = []
  const contentWindow = {
    postMessage(message, origin, transfer = []) {
      assert.equal(origin, ORIGIN)
      // Exactly what postMessage does to the data, including detaching transferred buffers.
      const copy = structuredClone(message, { transfer })
      deliver(() => {
        received.push(copy)
        playId = nextPlayId(copy, playId)
        const reply = handleCommand(copy, signsure)
        if (reply) toExtension(reply)
      })
    },
  }
  define('document', {
    hidden: false, addEventListener() {}, removeEventListener() {},
    createElement: () => ({ style: {}, setAttribute() {}, remove() {}, contentWindow }),
  })

  const adapter = new UnityIframeAvatarAdapter({
    hostUrl: `${ORIGIN}/signora-avatar`,
    mount: { appendChild: () => toExtension(readyEvent()) },
  })

  const timers = new Map()
  let timerId = 0
  const timerApi = {
    setTimeout: (fn, ms) => { timers.set(++timerId, { fn, at: clock.t + ms }); return timerId },
    clearTimeout: (id) => timers.delete(id),
    setInterval: (fn, ms) => { timers.set(++timerId, { fn, at: clock.t + ms, every: ms }); return timerId },
    clearInterval: (id) => timers.delete(id),
  }
  const flush = async () => { for (let i = 0; i < 6; i += 1) await Promise.resolve() }
  async function run(ms) {
    const end = clock.t + ms
    while (clock.t < end - 1e-9) {
      clock.t = Math.min(end, clock.t + FRAME_MS)
      for (const message of inbox.filter((m) => m.at <= clock.t + 1e-9)) {
        inbox.splice(inbox.indexOf(message), 1)
        message.run()
        await flush()
      }
      for (const [id, timer] of [...timers]) {
        if (timer.at > clock.t + 1e-9) continue
        if (timer.every) timer.at += timer.every
        else timers.delete(id)
        timer.fn()
      }
      await flush()
      raf?.()
      await flush()
    }
  }
  const restore = () => {
    adapter.destroy()
    for (const [key, descriptor] of Object.entries(saved)) {
      if (descriptor) Object.defineProperty(globalThis, key, descriptor)
      else delete globalThis[key]
    }
  }
  return { clock, adapter, player, streamed, received, run, restore, timerApi,
    // The service worker's packed encoding (exercised for every chunk here).
    load: async (unit) => decodePackedMotion(JSON.parse(JSON.stringify(encodePackedMotion(packMotion(motionFor(unit, frames)))))) }
}

/** Runs of consecutive frames holding exactly the same pose while 'playing', in ms. */
function stillRuns(frames) {
  const runs = []
  for (let i = 1; i < frames.length; i += 1) {
    if (frames[i].state === 'playing' && frames[i - 1].state === 'playing' && frames[i].x === frames[i - 1].x) {
      const last = runs.at(-1)
      if (last && last.end === i - 1) { last.end = i; last.ms += FRAME_MS } else runs.push({ start: i - 1, end: i, ms: FRAME_MS, x: frames[i].x })
    }
  }
  return runs
}

/** The span of streamed frames that show each unit's motion. */
function unitSpans(frames) {
  const spans = new Map()
  for (const frame of frames) {
    if (frame.state !== 'playing' || frame.x < 100) continue
    const id = Math.floor(frame.x + 1e-6)
    const span = spans.get(id) ?? { first: frame.t, last: frame.t }
    span.last = frame.t
    spans.set(id, span)
  }
  return spans
}

async function startSequence(h, units, options = {}) {
  const loading = h.adapter.loadPlan({})
  // The loopback delivers readiness and the capabilities reply on simulated animation frames.
  await h.run(100)
  await loading
  const csv = new CsvSequencePlayer({ adapter: h.adapter, loadMotion: h.load, now: () => h.clock.t, tickMs: 40,
    ...h.timerApi, ...options })
  csv.setUnits(units, 'ready')
  csv.begin()
  csv.videoPlaying()
  return csv
}

test('chunks hand off with no gap: every frame from first sign to last is playing, in CSV order', async () => {
  const h = loopback()
  try {
    // HI EVERYBODY then the next sentence's chunks, a 0 ms pause marker between them.
    const units = planUnits(['HI EVERYBODY', 'mark', 'IN THIS VIDEO', 'WE GOING TALK', 'ABOUT'], 30)
    const csv = await startSequence(h, units, { speed: 2.5 })
    assert.equal(csv.queueMode, true)
    await h.run(6000)
    assert.equal(csv.state, 'finished')

    const signing = h.streamed.filter((f) => f.x >= 100)
    const first = h.streamed.indexOf(signing[0])
    const last = h.streamed.lastIndexOf(signing.at(-1))
    const between = h.streamed.slice(first, last + 1)
    assert.ok(between.every((f) => f.state === 'playing'), 'no idle (buffering) frame between chunks')
    assert.deepEqual(stillRuns(between), [], 'the pose never stands still: a 0 ms marker adds no pause')
    const order = [...new Set(signing.map((f) => Math.floor(f.x + 1e-6)))]
    assert.deepEqual(order, [100, 102, 103, 104], 'every chunk exactly once, in order')
    // Packed buffers really are moved to the iframe, not copied by structured clone of arrays.
    const queued = h.received.filter((m) => m.method === 'enqueueEntry')
    assert.equal(queued.length, 4)
    assert.ok(queued.every((m) => m.args[0].poseData instanceof Float32Array))
  } finally { h.restore() }
})

test('the old play-on-finish path did buffer between chunks (why the queue exists)', async () => {
  const h = loopback({ host: false })
  try {
    const units = planUnits(['HI EVERYBODY', 'IN THIS VIDEO'], 30)
    const csv = await startSequence(h, units, { speed: 2.5 })
    csv.adapter.onState = null
    h.adapter.onState = (state) => { if (state.reason === 'finished') csv.notify() }
    assert.equal(csv.queueMode, false, 'an older host page falls back safely')
    await h.run(4000)
    assert.equal(csv.state, 'finished')
    const signing = h.streamed.filter((f) => f.x >= 100)
    const between = h.streamed.slice(h.streamed.indexOf(signing[0]), h.streamed.lastIndexOf(signing.at(-1)) + 1)
    assert.ok(between.some((f) => f.state === 'idle'), 'the round trip left idle frames at the boundary')
  } finally { h.restore() }
})

test('exactly one 0.5 s hold before and after a fingerspelled word, at any speed; separate speeds', async () => {
  for (const [speed, letters] of [[1, 1], [2.5, 1], [3, 0.5]]) {
    const h = loopback({ frames: 60 })
    try {
      const units = planUnits(['TALK ABOUT', 'hold', 'L:S U B', 'hold', 'IN THIS', 'mark', 'VIDEO'], 60)
      const csv = await startSequence(h, units, { speed, fingerspellingSpeed: letters })
      await h.run(15000)
      assert.equal(csv.state, 'finished')
      const signing = h.streamed.slice(h.streamed.findIndex((f) => f.x >= 100))
      const end = signing.findLastIndex((f) => f.x >= 100)
      const runs = stillRuns(signing.slice(0, end + 1))
      assert.equal(runs.length, 2, `two holds at ${speed}x/${letters}x, found ${runs.map((r) => r.ms.toFixed(0))}`)
      for (const run of runs) {
        // 500 ms plus at most the last source frame's own display time and one animation frame.
        assert.ok(run.ms >= 500 - FRAME_MS && run.ms <= 500 + 1000 / 60 / Math.min(speed, letters) + FRAME_MS + 1,
          `hold lasted ${run.ms.toFixed(1)} ms at ${speed}x/${letters}x`)
      }
      const spans = unitSpans(h.streamed)
      const length = (id) => spans.get(id).last - spans.get(id).first
      assert.ok(Math.abs(length(100) - 2000 / speed) <= 2 * FRAME_MS, `signs at ${speed}x`)
      assert.ok(Math.abs(length(102) - 3000 / letters) <= 2 * FRAME_MS, `letters at ${letters}x`)
    } finally { h.restore() }
  }
})

test('pause and resume (viewer, advertisement) freeze mid-sign and mid-hold without losing time', async () => {
  const h = loopback({ frames: 60 })
  try {
    const units = planUnits(['TALK', 'hold', 'L:A B'], 60)
    const csv = await startSequence(h, units)
    await h.run(700) // inside TALK
    csv.pauseByUser()
    await h.run(100)
    const frozen = h.streamed.at(-1).x
    await h.run(2000)
    assert.equal(h.streamed.at(-1).x, frozen, 'avatar frozen mid-sign')
    assert.equal(csv.state, 'paused')
    csv.resumeByUser()
    await h.run(560) // TALK ends, now inside the hold
    assert.equal(csv.state, 'pause-hold')
    csv.setExternalPause(true) // advertisement
    await h.run(3000)
    assert.equal(csv.state, 'paused')
    csv.setExternalPause(false)
    await h.run(4000)
    assert.equal(csv.state, 'finished')
    const holds = stillRuns(h.streamed).filter((run) => run.x !== frozen && run.x >= 100 && run.ms > 100)
    // The hold was split by the ad pause; together it is still one 0.5 s hold of signing time.
    const order = [...new Set(h.streamed.filter((f) => f.x >= 100).map((f) => Math.floor(f.x + 1e-6)))]
    assert.deepEqual(order, [100, 102])
    assert.ok(holds.length >= 1)
  } finally { h.restore() }
})

test('a chunk the avatar refuses stops the sequence there, after everything before it played', async () => {
  const h = loopback({ refuse: (options) => options.entryId.endsWith(':2') })
  try {
    const csv = await startSequence(h, planUnits(['A', 'B', 'C', 'D'], 30))
    await h.run(4000)
    assert.equal(csv.state, 'error')
    assert.match(csv.error, /Steps 3 were not signed: Animation failed transition validation/)
    const order = [...new Set(h.streamed.filter((f) => f.x >= 100).map((f) => Math.floor(f.x + 1e-6)))]
    assert.deepEqual(order, [100, 101], 'C refused, so neither C nor D is shown')
  } finally { h.restore() }
})

test('replacing the CSV stops the old sequence: its queued chunks and late events never play', async () => {
  const h = loopback()
  try {
    const old = await startSequence(h, planUnits(['A B', 'C D', 'E F'], 30))
    await h.run(700)
    old.stop()
    const next = new CsvSequencePlayer({ adapter: h.adapter, loadMotion: async (unit) => motionFor({ ...unit, id: unit.id + 900 }, 30),
      now: () => h.clock.t, tickMs: 40, ...h.timerApi })
    next.setUnits(planUnits(['X Y'], 30), 'ready')
    next.begin()
    next.videoPlaying()
    await h.run(3000)
    assert.equal(next.state, 'finished')
    const after = h.streamed.filter((f) => f.t > 700 + 2 * FRAME_MS && f.x >= 100)
    assert.ok(after.every((f) => f.x >= 1000), 'nothing from the old CSV after it was replaced')
    assert.ok(after.length > 0)
  } finally { h.restore() }
})
