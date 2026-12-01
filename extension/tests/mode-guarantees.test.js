/**
 * The guarantees both playback modes make, end to end: the real vendored scheduler, the real
 * MockAvatarAdapter, the real `createYouTubeMedia` wrapper (including its ad probe and its
 * snap-back seek marker) around a fake <video> whose events are routed as main.js routes them,
 * and plan units mapped as main.js maps them (`toScheduleUnits`).
 *
 * Core rule under test: a sign is never skipped because the video moved ahead. Play together
 * never pauses the video for the avatar; Sync and pause holds the video at every caption for the
 * whole sign. Viewer pauses freeze the avatar on its frame, seeks drop stale motion, and an
 * advertisement's clock never schedules a lesson sign.
 */
import assert from 'node:assert/strict'
import test from 'node:test'
import YouTubeSignScheduler from '../vendor/YouTubeSignScheduler.js'
import { MockAvatarAdapter } from '../src/avatar/adapter.js'
import { UnityIframeAvatarAdapter } from '../src/avatar/unity-iframe.js'
import { createYouTubeMedia, videoEventToPlayerState } from '../src/media/youtube-media.js'
import { DEFAULTS, avatarRateFor, overrunPolicyFor } from '../src/config.js'
import { toScheduleUnits } from '../src/plan/progressive.js'
import { isLessonTimedText } from '../src/captions/discover.js'
import { playbackStatus } from '../src/overlay/overlay.js'

const FPS = 60
const MODES = ['play-together', 'sync-pause']

/** A plan unit as GET /video-plans returns it. `frames` sets its natural motion length. */
const READY = (id, startMs, endMs, frames = 120) => ({
  id, startMs, endMs, status: 'ready', motionAvailable: true, motionUrl: `/m/${id}`,
  text: `unit ${id}`, glosses: [`SIGN${id}`], frames,
})
const COMPOSING = (id, startMs, endMs, frames = 120) => ({
  ...READY(id, startMs, endMs, frames), status: 'pending', motionAvailable: false, motionUrl: null,
})

const motionFor = (unit) => ({
  fps: FPS,
  frameCount: unit.frames,
  segments: [{ kind: 'sign', gloss: unit.glosses[0], startFrame: 0, endFrame: unit.frames, occurrenceIndex: 0 }],
})

function harness(planUnits, { mode, rate = 1, ad = false, loadMotion = null } = {}) {
  const state = { t: 0, ad }
  const now = () => state.t
  const queued = []
  let position = 0
  const video = {
    playbackRate: rate,
    paused: true,
    get currentTime() { return position },
    // Any assignment is a seek, and the browser reports it.
    set currentTime(seconds) { position = seconds; queued.push('seeking') },
    pause() { if (!this.paused) { this.paused = true; queued.push('pause') } },
    play() { if (this.paused) { this.paused = false; queued.push('playing') } return Promise.resolve() },
  }
  const media = createYouTubeMedia(video)
  media.isAdvertisement = () => state.ad // stands in for YouTube's `.ad-showing` player class
  let signoraPauses = 0
  const pauseVideo = media.pauseVideo
  media.pauseVideo = () => { signoraPauses += 1; pauseVideo() }

  const avatar = new MockAvatarAdapter({ now })
  const launched = []
  const scheduler = new YouTubeSignScheduler({
    media,
    avatar,
    units: toScheduleUnits(planUnits, 'processing'),
    now,
    overrunPolicy: overrunPolicyFor({ ...DEFAULTS, playbackMode: mode }),
    loadMotion: loadMotion ?? (async (unit) => motionFor(unit)),
    // Exactly what main.js does as each sign starts.
    prepareMotion: (motion, unit, policy) => {
      avatar.setPlaybackRate(avatarRateFor(policy, media.getPlaybackRate()))
      launched.push({ id: unit.id, atMediaMs: Math.round(position * 1000), videoPaused: video.paused })
      return policy === 'sync-pause' ? motion
        : { ...motion, playbackTiming: { targetDurationMs: Math.max(250, unit.endMs - unit.startMs) } }
    },
  })

  /** main.js's video event routing. */
  function emit(name) {
    if (name === 'seeking') {
      if (!media.consumeExtensionSeek()) scheduler.noteSeek()
      return
    }
    if (name === 'pause' && !media.isPausedByExtension()) media.noteExternalPause()
    const mapped = videoEventToPlayerState(name)
    if (mapped !== null) scheduler.setPlayerState(mapped)
  }
  const flush = () => { while (queued.length) emit(queued.shift()) }

  async function run(ms, step = 100) {
    for (let elapsed = 0; elapsed < ms; elapsed += step) {
      state.t += step
      if (!video.paused) position += (step * video.playbackRate) / 1000
      scheduler.tick()
      await Promise.resolve()
      await Promise.resolve()
      flush()
    }
  }

  async function until(predicate, limit = 300000) {
    const started = state.t
    while (!predicate()) {
      if (state.t - started > limit) throw new Error('condition never became true')
      await run(100)
    }
    return state.t - started
  }

  function compose(...ids) {
    for (const unit of planUnits) {
      if (ids.includes(unit.id)) Object.assign(unit, { status: 'ready', motionAvailable: true, motionUrl: `/m/${unit.id}` })
    }
    scheduler.updateUnits(toScheduleUnits(planUnits, 'processing'))
  }

  const user = {
    play() { video.play(); flush() },
    pause() { video.pause(); flush() },
    seek(seconds) { video.currentTime = seconds; flush() },
  }

  /** YouTube swaps the stream: an ad (or the lesson again) with its own clock, no seek event. */
  function swapStream({ ad: showing, atSeconds }) {
    state.ad = showing
    position = atSeconds
  }

  /** The overlay status main.js would paint right now. */
  function status() {
    const snapshot = avatar.snapshot()
    return playbackStatus({
      policy: scheduler.overrunPolicy,
      autoPaused: scheduler.autoPaused,
      buffering: Boolean(scheduler.bufferingUnit),
      waiting: Boolean(scheduler.waitingUnit),
      active: scheduler.active,
      avatarPlaying: snapshot.playing && !snapshot.paused,
      videoPaused: video.paused,
      videoEnded: false,
      mediaMs: position * 1000,
    })
  }

  video.paused = false
  emit('playing')
  /** The avatar's position in its motion now (the mock settles its clock when polled). */
  function elapsed() {
    avatar.isPlaying()
    return avatar.snapshot().elapsedMs
  }

  return {
    scheduler, avatar, media, video, launched, state, run, until, compose, user, swapStream, status, elapsed,
    get signoraPauses() { return signoraPauses },
    get mediaMs() { return Math.round(position * 1000) },
  }
}

// --- Play together ---------------------------------------------------------------------------

test('play together never pauses the video for a long blended action, and the next caption is still signed', async () => {
  // 10 s of motion for a 0.5 s caption: even at the avatar's 4× ceiling it runs ~2 s past it,
  // straight through the whole of the next (0.2 s) caption.
  const h = harness([READY(1, 1000, 1500, 600), READY(2, 1600, 1800, 60)], { mode: 'play-together' })
  await h.until(() => h.avatar.isPlaying())
  await h.run(1000)
  assert.equal(h.status(), 'signing-behind', 'honest about running late, never a hold')
  await h.until(() => h.launched.length === 2)
  assert.deepEqual(h.launched.map((l) => l.id), [1, 2], 'the next caption is signed, not missed')
  assert.ok(h.launched[1].atMediaMs > 1800, 'late, after the long sign, rather than skipped')
  await h.until(() => !h.avatar.isPlaying())
  assert.equal(h.signoraPauses, 0, 'the video was never paused for the avatar')
  assert.equal(h.video.paused, false)
  assert.equal(h.scheduler.autoPaused, false)
})

test('play together fits each sign to its own caption window at the viewer’s speed', async () => {
  const h = harness([READY(1, 1000, 3000, 240)], { mode: 'play-together', rate: 1.5 })
  await h.until(() => h.avatar.isPlaying())
  // 4 s of motion over a 2 s caption, and the video itself at 1.5×.
  assert.equal(h.avatar.snapshot().rate, 3)
})

test('play together: a sign composed while the viewer is paused waits frozen on its first frame', async () => {
  const units = [COMPOSING(1, 1000, 4000, 120)]
  const h = harness(units, { mode: 'play-together' })
  await h.run(1500)
  h.user.pause()
  h.compose(1)
  await h.run(2000)
  assert.equal(h.launched.length, 1)
  assert.equal(h.avatar.snapshot().paused, true, 'it does not sign while the viewer has paused')
  assert.equal(h.avatar.snapshot().elapsedMs, 0)
  h.user.play()
  await h.run(500)
  assert.ok(h.avatar.snapshot().elapsedMs > 0, 'and it starts when the viewer resumes')
})

// --- Sync and pause --------------------------------------------------------------------------

test('sync and pause pauses on every caption boundary, at 1.5× with ticks off the boundaries', async () => {
  // 150 ms of media per tick: the first tick past 1080 ms lands at 1200 ms and is put back.
  const starts = [1080, 2370, 4090]
  const h = harness(starts.map((start, i) => READY(i + 1, start, start + 200, 30)), { mode: 'sync-pause', rate: 1.5 })
  await h.until(() => h.launched.length === 3)
  assert.equal(h.launched[0].atMediaMs, 1080, 'a pause 120 ms late is snapped back to the boundary')
  h.launched.forEach((l, i) => {
    const late = l.atMediaMs - starts[i]
    assert.ok(late >= 0 && late <= 40, `unit ${l.id} signed ${late} ms from its boundary`)
  })
  assert.ok(h.launched.every((l) => l.videoPaused), 'each sign starts with the video already held')
})

test('sync and pause holds through the whole of a 90 s action, even after a 70 s composing wait', async () => {
  const h = harness([COMPOSING(1, 1000, 2000, 90 * FPS)], { mode: 'sync-pause' })
  await h.until(() => h.video.paused)
  assert.equal(h.status(), 'sync-buffering')
  await h.run(70000) // longer than the 60 s no-finish watchdog
  h.compose(1)
  const held = await h.until(() => !h.video.paused)
  assert.ok(held >= 72000 && held <= 72300, `held ${held} ms for a 90 000 ms sign at 1.25x`)
  const done = h.avatar.snapshot()
  assert.equal(done.durationMs, 90000, 'not cut short by the watchdog')
  assert.equal(done.elapsedMs, 90000, 'performed to its last frame')
  assert.equal(h.mediaMs, 1000)
})

test('sync and pause: a long blended action cannot make its word, or the next, be missed', async () => {
  // 15 s of motion for a 0.1 s caption, and the next caption starts 50 ms after it ends.
  const h = harness([READY(1, 1000, 1100, 15 * FPS), READY(2, 1150, 1300, 60)], { mode: 'sync-pause' })
  await h.until(() => h.launched.length === 2)
  assert.deepEqual(h.launched.map((l) => [l.id, l.atMediaMs]), [[1, 1000], [2, 1150]])
  assert.ok(h.state.t >= 12000, 'the second sign waited for the whole first one at 1.25x')
  await h.until(() => !h.video.paused)
  assert.equal(h.status(), 'ready')
})

test('switching to play together while a sign is buffering hands the video back', async () => {
  const units = [COMPOSING(1, 1000, 2000)]
  const h = harness(units, { mode: 'sync-pause' })
  await h.until(() => h.video.paused)
  h.scheduler.setOverrunPolicy(overrunPolicyFor({ ...DEFAULTS, playbackMode: 'play-together' }))
  await h.run(100)
  assert.equal(h.video.paused, false, 'play together never keeps a hold')
  assert.equal(h.scheduler.autoPaused, false)
  assert.notEqual(h.status(), 'sync-buffering')
  h.compose(1)
  await h.run(200)
  assert.deepEqual(h.launched.map((l) => l.id), [1], 'and the sign is still made, late')
  assert.equal(h.video.paused, false)
})

// --- Both modes ------------------------------------------------------------------------------

for (const mode of MODES) {
  test(`${mode}: motion still composing is waited for and signed in order, never skipped`, async () => {
    const units = [COMPOSING(1, 1000, 1200, 60), COMPOSING(2, 1300, 1500, 60), COMPOSING(3, 1600, 1800, 60)]
    const h = harness(units, { mode })
    await h.run(3000)
    h.compose(2) // out of order: unit 1 is still composing
    await h.run(500)
    assert.deepEqual(h.launched, [], 'unit 2 does not jump the queue')
    assert.equal(h.scheduler.signingUnit?.id, 1, 'the overlay shows the caption being waited for')
    h.compose(1, 3)
    await h.until(() => h.launched.length === 3)
    assert.deepEqual(h.launched.map((l) => l.id), [1, 2, 3])
    if (mode === 'sync-pause') {
      assert.deepEqual(h.launched.map((l) => l.atMediaMs), [1000, 1300, 1600], 'each at its own words')
    } else {
      assert.equal(h.signoraPauses, 0)
    }
  })

  test(`${mode}: a viewer pause freezes the avatar on its frame and resuming continues from it`, async () => {
    const h = harness([READY(1, 1000, 5000, 600)], { mode })
    await h.until(() => h.avatar.isPlaying())
    if (mode === 'sync-pause') {
      assert.equal(h.video.paused, true, 'Signora holds the video…')
      const before = h.avatar.snapshot().elapsedMs
      await h.run(500)
      assert.ok(h.avatar.snapshot().elapsedMs > before, '…and the avatar keeps signing through its own hold')
      h.user.play() // the viewer's choice wins over the hold
      assert.equal(h.scheduler.autoPaused, false)
    }
    await h.run(800)
    h.user.pause()
    const frozen = h.elapsed()
    assert.equal(h.avatar.snapshot().paused, true)
    await h.run(3000)
    assert.equal(h.elapsed(), frozen, 'not one frame further while paused')
    assert.equal(h.video.paused, true, 'and the viewer’s pause is never auto-resumed')
    assert.equal(h.status(), 'paused')

    h.user.play()
    const rate = h.avatar.snapshot().rate
    await h.run(500)
    assert.equal(h.avatar.snapshot().paused, false)
    assert.equal(h.elapsed(), frozen + 500 * rate, 'continues from the frozen frame')
    if (mode === 'sync-pause') assert.equal(h.video.paused, false, 'the overridden unit is not held again')
  })

  test(`${mode}: even a short seek clears the sign from the old position`, async () => {
    const h = harness([READY(1, 1000, 6000, 600)], { mode })
    await h.until(() => h.avatar.isPlaying())
    if (mode === 'sync-pause') h.user.play() // let the video run on so there is somewhere to seek
    await h.run(1000)
    h.user.seek(h.video.currentTime - 0.4) // shorter than the clock-drift seek threshold
    await h.run(100)
    assert.equal(h.avatar.isPlaying(), false, 'stale motion is dropped')
    assert.equal(h.scheduler.active, null)
    assert.equal(h.scheduler.autoPaused, false)
  })

  test(`${mode}: motion still loading for the old position never plays after a seek`, async () => {
    let release
    const late = new Promise((resolve) => { release = resolve })
    const units = [READY(1, 1000, 2000), READY(2, 8000, 9000)]
    const h = harness(units, { mode, loadMotion: (unit) => (unit.id === 1 ? late : motionFor(unit)) })
    await h.run(1300) // unit 1 reached; its motion is still on its way
    h.user.seek(7.5)
    await h.run(100)
    release(motionFor(units[0]))
    await h.run(200)
    assert.equal(h.avatar.isPlaying(), false)
    await h.until(() => h.launched.length === 1)
    assert.equal(h.launched[0].id, 2, 'only the unit at the new position is signed')
  })

  test(`${mode}: an advertisement before the lesson never triggers a lesson sign`, async () => {
    const h = harness([READY(1, 1000, 2000)], { mode, ad: true })
    await h.run(5000) // the ad's clock runs straight through unit 1's caption window
    assert.deepEqual(h.launched, [])
    assert.equal(h.signoraPauses, 0, 'and the ad is never paused by Signora')
    assert.equal(h.avatar.isPlaying(), false)

    h.swapStream({ ad: false, atSeconds: 0 })
    await h.until(() => h.launched.length === 1)
    assert.equal(h.launched[0].id, 1)
    if (mode === 'sync-pause') assert.equal(h.launched[0].atMediaMs, 1000)
  })

  test(`${mode}: a mid-roll ad’s clock never replays earlier lesson signs`, async () => {
    const units = [READY(1, 500, 1000, 30), READY(2, 9000, 9500, 30), READY(3, 20000, 21000, 30)]
    const h = harness(units, { mode })
    await h.until(() => h.mediaMs >= 12000)
    assert.deepEqual(h.launched.map((l) => l.id), [1, 2])

    h.swapStream({ ad: true, atSeconds: 0 })
    await h.run(10000) // the ad's 0–10 s crosses units 1 and 2 again
    assert.deepEqual(h.launched.map((l) => l.id), [1, 2], 'nothing scheduled on the ad clock')

    h.swapStream({ ad: false, atSeconds: 12 })
    await h.until(() => h.launched.length === 3)
    assert.deepEqual(h.launched.map((l) => l.id), [1, 2, 3])
    assert.ok(h.launched[2].atMediaMs >= 20000, 'the lesson carries on from where it was')
  })
}

test('play together: an ad mid-sign freezes the avatar on its frame and the lesson resumes it', async () => {
  const h = harness([READY(1, 1000, 6000, 300)], { mode: 'play-together' })
  await h.until(() => h.avatar.isPlaying())
  await h.run(1000)
  h.swapStream({ ad: true, atSeconds: 0 })
  await h.run(100)
  const frozen = h.elapsed()
  await h.run(5000)
  assert.equal(h.avatar.snapshot().paused, true)
  assert.equal(h.elapsed(), frozen, 'not one frame further during the ad')

  h.swapStream({ ad: false, atSeconds: 2.1 })
  await h.run(300)
  assert.equal(h.avatar.snapshot().paused, false)
  // The lesson's return is noticed on the next 100 ms tick; from then on the sign moves again.
  assert.equal(h.elapsed(), frozen + 200 * h.avatar.snapshot().rate, 'the same sign continues from its frame')
  assert.equal(h.launched.length, 1, 'it is not restarted or replaced')
})

test('ad stream seek events preserve a pending queue through video end', async () => {
  const h = harness([READY(1, 1000, 1500, 600), READY(2, 2000, 2500, 120)], { mode: 'play-together' })
  await h.until(() => h.avatar.isPlaying())
  h.swapStream({ ad: true, atSeconds: 0 })
  h.scheduler.noteSeek()
  await h.run(1000)
  h.swapStream({ ad: false, atSeconds: 1.2 })
  h.scheduler.noteSeek()
  await h.run(1500)
  h.video.paused = true
  h.scheduler.setPlayerState(0)
  await h.run(15000)
  assert.deepEqual(h.launched.map((item) => item.id), [1, 2])
  assert.equal(h.scheduler.index, 2)
})

test('captions an advertisement fetches are never taken as the lesson’s', () => {
  assert.equal(isLessonTimedText('/api/timedtext?v=AdVideo123&lang=en&fmt=json3', 'bobPMUfr_c0'), false)
  assert.equal(isLessonTimedText('/api/timedtext?v=bobPMUfr_c0&lang=en&fmt=json3', 'bobPMUfr_c0'), true)
  assert.equal(isLessonTimedText('/api/timedtext?lang=en', 'bobPMUfr_c0'), true, 'unattributable: kept')
})

// --- Status line -----------------------------------------------------------------------------

test('play together never shows a hold, buffering-hold or "Video resumed" state', () => {
  const base = {
    policy: 'continue', buffering: false, waiting: false, active: null, avatarPlaying: false,
    videoPaused: false, videoEnded: false, mediaMs: 5000, resumedAgoMs: 0,
  }
  for (const autoPaused of [false]) {
    for (const avatarPlaying of [false, true]) {
      for (const videoPaused of [false, true]) {
        const status = playbackStatus({ ...base, autoPaused, avatarPlaying, videoPaused })
        assert.ok(!['sync-hold', 'sync-buffering', 'sync-resumed', 'catch-up'].includes(status), status)
      }
    }
  }
  assert.equal(playbackStatus({ ...base, autoPaused: false, waiting: true }), 'buffering-signs')
})

test('sync and pause names its hold, its buffering and its resume', () => {
  const base = {
    policy: 'sync-pause', autoPaused: false, buffering: false, waiting: false, active: null,
    avatarPlaying: false, videoPaused: false, videoEnded: false, mediaMs: 5000,
  }
  assert.equal(playbackStatus({ ...base, autoPaused: true, buffering: true }), 'sync-buffering')
  assert.equal(playbackStatus({ ...base, autoPaused: true, avatarPlaying: true }), 'sync-hold')
  assert.equal(playbackStatus({ ...base, resumedAgoMs: 400 }), 'sync-resumed')
  assert.equal(playbackStatus({ ...base, resumedAgoMs: 5000 }), 'ready')
})

// --- Unity avatar ----------------------------------------------------------------------------

function unityAdapter() {
  const sent = []
  const adapter = new UnityIframeAvatarAdapter({ hostUrl: 'http://localhost:5173/signora-avatar', mount: null })
  adapter.origin = 'http://localhost:5173'
  adapter.frame = { contentWindow: { postMessage: (message) => sent.push(message) } }
  const receive = (data) => adapter.onMessage({ origin: adapter.origin, data })
  return { adapter, sent, receive }
}

test('a late "finished" from an earlier Unity sign never ends the sign now playing', async () => {
  const { adapter, sent, receive } = unityAdapter()
  adapter.play({ fps: 60, frameCount: 60 })
  const first = sent.at(-1).id
  adapter.resetToIdle() // a seek
  adapter.play({ fps: 60, frameCount: 600 })
  const second = sent.at(-1).id
  receive({ signora: 'event', name: 'finished', playId: first })
  assert.equal(adapter.isPlaying(), true, 'in Sync and pause this would have released the video early')
  receive({ signora: 'event', name: 'finished', playId: second })
  assert.equal(adapter.isPlaying(), false)
  for (const message of sent) receive({ signora: 'ack', id: message.id })
})

test('a motion the Unity host refuses is reported at once instead of holding the video', async () => {
  const { adapter, sent, receive } = unityAdapter()
  adapter.play({ fps: 60, frameCount: 60 })
  receive({ signora: 'ack', id: sent.at(-1).id, error: 'Avatar calibration must complete before playback starts.' })
  await Promise.resolve()
  await Promise.resolve()
  assert.equal(adapter.isPlaying(), false)
  assert.match(adapter.lastError, /calibration/)
})
