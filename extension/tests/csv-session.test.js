/**
 * The orchestrator (SignoraSession) with a CSV play-order plan, end to end against stubbed
 * chrome messaging, a fake <video> and the real MockAvatarAdapter, in real time:
 *   - a CSV plan is played by the CSV player, never by the caption scheduler;
 *   - the video is never paused, played or seeked by Signora while it plays;
 *   - the sequence completes after the video ends;
 *   - replacing the file stops the previous sequence (including a late motion download);
 *   - a subtitle plan still goes to YouTubeSignScheduler unchanged.
 */
import assert from 'node:assert/strict'
import test from 'node:test'
import { saveConfig } from '../src/config.js'
import { createYouTubeMedia } from '../src/media/youtube-media.js'
import { SignoraSession } from '../src/main.js'

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms))

globalThis.location = { href: 'https://www.youtube.com/watch?v=abcdefghijk' }
globalThis.window ??= { addEventListener() {}, removeEventListener() {} }

function csvPlan(id, specs, { composed = true } = {}) {
  let step = 0
  return {
    id, kind: 'csv-play-order', status: composed ? 'ready' : 'processing', coverage: { percent: 100 },
    units: specs.map((spec, ordinal) => {
      if (spec === 'pause-word') {
        step += 1
        return { id: `${id}-${ordinal}`, ordinal, status: 'csv-pause', glosses: [], issues: [], text: 'Pause',
          motionAvailable: false, csv: { kind: 'pause', steps: [step], items: [spec], pauseMs: 500 } }
      }
      const glosses = spec.split(' ')
      return {
        id: `${id}-${ordinal}`, ordinal, status: composed ? 'csv-order' : 'pending', glosses, issues: [], text: spec,
        motionAvailable: composed, motionDurationMs: glosses.length * 100, motionUrl: composed ? `/motion/${id}/${ordinal}` : null,
        csv: { kind: 'signs', steps: glosses.map(() => { step += 1; return step }), items: glosses.map(() => 'sign'), pauseMs: 0 },
      }
    }),
  }
}

function setup(plans) {
  const posted = []
  const motionRequests = []
  const gates = new Map()
  const queue = [...plans]
  let current = null
  globalThis.chrome = {
    runtime: {
      lastError: null,
      sendMessage({ type, payload }, reply) {
        const answer = async () => {
          if (type === 'createVideoPlan') { posted.push(payload); current = queue.shift(); return current }
          if (type === 'getVideoPlan') return plans.find((plan) => plan.id === payload)
          if (type === 'getUnitMotion') {
            motionRequests.push(payload)
            if (gates.has(payload)) await gates.get(payload)
            const [, , planId, ordinal] = payload.split('/')
            const unit = plans.find((plan) => plan.id === planId).units[Number(ordinal)]
            return {
              fps: 60, frameCount: unit.glosses.length * 6,
              segments: unit.glosses.map((gloss, i) => ({ kind: 'sign', gloss, startFrame: i * 6, endFrame: i * 6 + 6, occurrenceIndex: i })),
            }
          }
          throw new Error(`unexpected ${type}`)
        }
        answer().then((value) => reply({ ok: true, value }), (error) => reply({ ok: false, error: error.message }))
      },
    },
  }
  const listeners = new Map()
  const calls = []
  const video = {
    paused: true, ended: false, playbackRate: 1, duration: 3, readyState: 4,
    _time: 0,
    get currentTime() { return this._time },
    set currentTime(value) { calls.push(`seek:${value}`); this._time = value },
    pause() { calls.push('pause'); this.paused = true },
    play() { calls.push('play'); this.paused = false; return Promise.resolve() },
    addEventListener(name, fn) { listeners.set(name, [...(listeners.get(name) ?? []), fn]) },
    removeEventListener(name, fn) { listeners.set(name, (listeners.get(name) ?? []).filter((f) => f !== fn)) },
    emit(name) { for (const fn of listeners.get(name) ?? []) fn() },
  }
  const updates = []
  const overlay = {
    state: {},
    update(patch) { Object.assign(this.state, patch); updates.push(patch) },
    renderMock() {}, avatarMount: () => null, destroy() {},
  }
  const session = new SignoraSession()
  Object.assign(session, {
    overlay, video, media: createYouTubeMedia(video), allUnits: [], readyIds: new Set(),
    planStatusValue: 'pending', lastVtt: '',
  })
  return { session, video, calls, overlay, updates, posted, motionRequests, gates, listeners }
}

const played = (session) => session.csvPlayer?.timeline.filter((e) => e.kind === 'motion').map((e) => e.ordinal) ?? []

test('a CSV plan plays in order through the CSV player, never touching the video', async () => {
  await saveConfig({ avatarAdapter: 'mock', planPollMs: 5, csvSpeed: 1 })
  const plan = csvPlan('p1', ['A B', 'pause-word', 'C', 'D E F', 'pause-word', 'G'])
  const h = setup([plan])
  await h.session.buildPlan('step,...', { filename: 'play-order.csv' })
  assert.equal(h.posted[0].filename, 'play-order.csv')
  assert.equal(h.session.scheduler, null, 'the caption scheduler is not used for CSV')
  assert.ok(h.session.csvPlayer)
  assert.equal(h.overlay.state.playbackMode, 'play-together')
  await sleep(150)
  assert.equal(h.session.csvPlayer.state, 'waiting-to-start')

  h.video.paused = false
  h.video.emit('playing')
  await sleep(400)
  // The viewer seeks and changes speed: CSV order is unaffected.
  h.video._time = 2.5
  h.video.emit('seeking')
  h.video.emit('seeked')
  h.video.playbackRate = 2
  h.video.emit('ratechange')
  // The video ends long before the avatar does.
  h.video.ended = true
  h.video.paused = true
  h.video.emit('pause')
  h.video.emit('ended')
  for (let i = 0; i < 100 && h.session.csvPlayer.state !== 'finished'; i += 1) await sleep(30)
  assert.equal(h.session.csvPlayer.state, 'finished')
  assert.deepEqual(played(h.session), [0, 2, 3, 5])
  assert.deepEqual(h.calls, [], 'Signora never paused, played or seeked the video')
  h.session.paintStatus()
  assert.equal(h.overlay.state.status, 'csv-finished')
  h.session.destroy()
})

test('replacing the file stops the previous sequence, including a late download', async () => {
  await saveConfig({ avatarAdapter: 'mock', planPollMs: 5, csvSpeed: 1 })
  const first = csvPlan('old', ['A', 'B', 'C'])
  const second = csvPlan('new', ['X', 'Y'])
  const h = setup([first, second])
  let release
  h.gates.set('/motion/old/1', new Promise((resolve) => { release = resolve }))
  await h.session.buildPlan('first', { filename: 'play-order.csv' })
  h.video.paused = false
  h.video.emit('playing')
  await sleep(300) // A played; B's download is held
  const oldPlayer = h.session.csvPlayer
  assert.deepEqual(played(h.session), [0])

  h.session.teardownScheduler()
  assert.equal(oldPlayer.state, 'stopped')
  assert.equal(h.session.csvPlayer, null)
  release()
  await h.session.buildPlan('second', { filename: 'play-order.csv' })
  await sleep(500)
  assert.equal(oldPlayer.timeline.filter((e) => e.kind === 'motion').length, 1, 'the old sequence never resumed')
  assert.deepEqual(played(h.session), [0, 1])
  assert.equal(h.session.csvPlayer.state, 'finished')
  assert.ok(h.session.csvPlayer !== oldPlayer)
  h.session.destroy()
})

test('a CSV plan that failed on missing recordings reports the steps and plays nothing', async () => {
  await saveConfig({ avatarAdapter: 'mock', planPollMs: 5, csvSpeed: 1 })
  const plan = csvPlan('missing', ['A', 'NOPE'])
  plan.status = 'failed'
  plan.error = 'CSV playback blocked: 1 sign step(s) have no canonical recording, so the sequence was not played. Missing: step 2 NOPE.'
  plan.units[1] = { ...plan.units[1], status: 'unsupported', motionAvailable: false, motionUrl: null,
    issues: [{ code: 'csv-missing-recording', steps: [2], sourceWords: ['NOPE (step 2)'], message: 'No canonical library recording for step 2 NOPE.' }] }
  plan.units[0] = { ...plan.units[0], status: 'csv-blocked', motionAvailable: false, motionUrl: null }
  const h = setup([plan])
  await h.session.buildPlan('csv', { filename: 'play-order.csv' })
  h.video.paused = false
  h.video.emit('playing')
  await sleep(200)
  h.session.paintStatus()
  assert.equal(h.session.csvPlayer.state, 'blocked')
  assert.deepEqual(played(h.session), [])
  assert.equal(h.overlay.state.status, 'csv-blocked')
  assert.match(h.overlay.state.detail, /step 2 NOPE/)
  assert.deepEqual(h.overlay.state.unsupported, ['NOPE (step 2)'])
  h.session.destroy()
})

test('a subtitle plan still uses the caption scheduler', async () => {
  await saveConfig({ avatarAdapter: 'mock', planPollMs: 5 })
  const plan = {
    id: 'srt', kind: 'captions', status: 'ready', coverage: { percent: 100 },
    units: [{ id: 1, ordinal: 0, startMs: 0, endMs: 1000, status: 'literal-preview', glosses: ['A'], issues: [],
      text: 'a', motionAvailable: true, motionUrl: '/motion/srt/0', sourceCueIds: ['1'] }],
  }
  const h = setup([plan])
  await h.session.buildPlan('WEBVTT', { filename: 'captions.vtt' })
  assert.ok(h.session.scheduler, 'YouTubeSignScheduler is attached')
  assert.equal(h.session.csvPlayer, null)
  h.session.destroy()
})
