/**
 * CSV play-order playback (src/plan/csv-sequence.js) against the real MockAvatarAdapter, on a
 * fake clock: exact order, 0.5 s word pauses that speed never scales, 0 ms phrase pauses, waiting
 * (never skipping) for chunks still composing, blocking on missing recordings, viewer pause and
 * resume, continuing after the video ends, bounded look-ahead, and a safe stop.
 */
import assert from 'node:assert/strict'
import test from 'node:test'
import { MockAvatarAdapter } from '../src/avatar/adapter.js'
import {
  CsvSequencePlayer, csvBlockers, csvEstimate, csvItems, describeCsv, formatDuration, isCsvPlan,
} from '../src/plan/csv-sequence.js'

const FPS = 60

/** Plan units as the backend serialises them. `spec`: 'G1 G2' sign chunk | 'pause-word' | 'pause-phrase'. */
function planUnits(specs, { frames = 30 } = {}) {
  let step = 0
  return specs.map((spec, ordinal) => {
    if (spec === 'added-hold') {
      // A hold the backend added after a fingerspelled word: no CSV step of its own.
      return {
        id: 100 + ordinal, ordinal, status: 'csv-pause', glosses: [], issues: [],
        text: `Hold 0.5 s after WORD fingerspelling (added before step ${step + 1}; no pause row in the CSV)`,
        motionAvailable: false, motionDurationMs: 0, motionUrl: null,
        csv: { kind: 'pause', steps: [], items: ['fingerspell-hold'], pauseMs: 500, added: true },
      }
    }
    if (spec.startsWith('pause-')) {
      step += 1
      const pauseMs = spec === 'pause-word' ? 500 : 0
      return {
        id: 100 + ordinal, ordinal, status: 'csv-pause', glosses: [], issues: [],
        text: pauseMs ? `Hold 0.5 s before WORD fingerspelling (${spec}, step ${step})` : `No hold (${spec}, step ${step})`,
        motionAvailable: false, motionDurationMs: 0, motionUrl: null,
        csv: { kind: 'pause', steps: [step], items: [spec], pauseMs },
      }
    }
    const glosses = spec.split(' ')
    const steps = glosses.map(() => { step += 1; return step })
    return {
      id: 100 + ordinal, ordinal, status: 'csv-order', glosses, issues: [], text: spec,
      motionAvailable: true, motionDurationMs: Math.round((glosses.length * frames / FPS) * 1000),
      motionUrl: `/m/${100 + ordinal}`,
      csv: { kind: 'signs', steps, items: glosses.map(() => 'sign'), pauseMs: 0 },
    }
  })
}

/** Composed motion for a unit: each gloss `frames` long, segments in order. */
function motionFor(unit, frames = 30) {
  return {
    fps: FPS, frameCount: unit.glosses.length * frames,
    segments: unit.glosses.map((gloss, i) => ({
      kind: 'sign', gloss, startFrame: i * frames, endFrame: (i + 1) * frames, occurrenceIndex: i,
    })),
  }
}

function harness(units, { speed = 1, frames = 30, loadMotion = null } = {}) {
  const clock = { t: 0 }
  const now = () => clock.t
  let nextId = 1
  const timeouts = new Map()
  const intervals = new Map()
  const timers = {
    setTimeout: (fn, ms) => { const id = nextId++; timeouts.set(id, { fn, at: clock.t + ms }); return id },
    clearTimeout: (id) => timeouts.delete(id),
    setInterval: (fn, ms) => { const id = nextId++; intervals.set(id, { fn, every: ms, next: clock.t + ms }); return id },
    clearInterval: (id) => intervals.delete(id),
  }
  const adapter = new MockAvatarAdapter({ now })
  const played = []
  const rates = []
  const originalPlay = adapter.play.bind(adapter)
  adapter.play = (motion) => { played.push(motion.segments.map((s) => s.gloss).join(' ')); originalPlay(motion) }
  const originalRate = adapter.setPlaybackRate.bind(adapter)
  adapter.setPlaybackRate = (rate) => { rates.push(rate); originalRate(rate) }
  const loads = []
  const player = new CsvSequencePlayer({
    adapter,
    loadMotion: loadMotion ?? (async (unit) => { loads.push(unit.id); return motionFor(unit, frames) }),
    speed, now, tickMs: 40, ...timers,
  })
  const flush = async () => { for (let i = 0; i < 5; i += 1) await Promise.resolve() }
  async function run(ms, step = 5) {
    for (let elapsed = 0; elapsed < ms; elapsed += step) {
      clock.t += step
      for (const [id, timer] of [...timeouts]) {
        if (timer.at <= clock.t) { timeouts.delete(id); timer.fn() }
      }
      for (const timer of intervals.values()) {
        if (timer.next <= clock.t) { timer.next += timer.every; timer.fn() }
      }
      await flush()
    }
  }
  player.setUnits(units, 'ready')
  return { player, adapter, played, rates, loads, run, flush, clock, timeouts, intervals }
}

test('independent speeds apply to sign and letter chunks and leave holds unchanged', async () => {
  const units = planUnits(['HI', 'pause-word', 'A B', 'pause-word', 'BYE'], { frames: 60 })
  units[2].csv.motionType = 'fingerspelling'
  const h = harness(units, { frames: 60 })
  h.player.setSpeed(2)
  h.player.setFingerspellingSpeed(1)
  h.player.begin()
  h.player.videoPlaying()
  await h.run(5000)
  assert.deepEqual(h.played, ['HI', 'A B', 'BYE'])
  assert.deepEqual(h.rates, [2, 1, 2])
  const timeline = h.player.timeline
  assert.ok(timeline.filter((entry) => entry.kind === 'pause').every((entry) => entry.endMs - entry.startMs >= 500))
  assert.equal(csvEstimate(units, 2, 1).totalMs, 4000)
})

test('waits for the whole CSV plan before starting playback', async () => {
  const units = planUnits(['HI', 'BYE'], { frames: 60 })
  const h = harness(units, { frames: 60 })
  h.player.setUnits(units, 'processing')
  h.player.begin()
  h.player.videoPlaying()
  await h.run(1500)
  assert.deepEqual(h.played, [])
  h.player.setUnits(units, 'ready')
  await h.run(2500)
  assert.deepEqual(h.played, ['HI', 'BYE'])
})

test('a CSV plan is recognised by its kind, and its units are ordered by ordinal', () => {
  assert.equal(isCsvPlan({ kind: 'csv-play-order' }), true)
  assert.equal(isCsvPlan({ kind: 'captions' }), false)
  const units = planUnits(['A B', 'pause-word', 'C', 'pause-phrase', 'D'])
  const shuffled = [units[3], units[0], units[4], units[2], units[1]]
  assert.deepEqual(csvItems(shuffled).map((item) => [item.kind, item.pauseMs]),
    [['signs', 0], ['pause', 500], ['signs', 0], ['pause', 0], ['signs', 0]])
})

test('every chunk plays exactly once, in order, nothing before the video plays', async () => {
  const h = harness(planUnits(['HI EVERYBODY', 'IN THIS VIDEO', 'S U B', 'WE GOING']))
  h.player.begin()
  await h.run(1000)
  assert.deepEqual(h.played, [], 'waits for the video (or the Start button)')
  assert.equal(h.player.state, 'waiting-to-start')
  h.player.videoPlaying()
  await h.run(10000)
  assert.deepEqual(h.played, ['HI EVERYBODY', 'IN THIS VIDEO', 'S U B', 'WE GOING'])
  assert.equal(h.player.state, 'finished')
})

test('a word pause holds 0.5 s, a phrase pause holds nothing, and speed scales neither', async () => {
  for (const speed of [1, 2.5]) {
    const units = planUnits(['A', 'pause-word', 'B', 'pause-phrase', 'C'], { frames: 60 })
    const h = harness(units, { speed, frames: 60 })
    h.player.begin()
    h.player.videoPlaying()
    await h.run(6000)
    assert.equal(h.player.state, 'finished')
    const timeline = h.player.timeline
    const pauses = timeline.filter((entry) => entry.kind === 'pause')
    assert.equal(pauses.length, 2)
    const word = pauses[0].endMs - pauses[0].startMs
    assert.ok(word >= 500 && word <= 510, `word pause at ${speed}x lasted ${word} ms`)
    assert.ok(pauses[1].endMs - pauses[1].startMs <= 5, 'phrase pause adds no hold')
    const motions = timeline.filter((entry) => entry.kind === 'motion')
    for (const motion of motions) {
      const ms = motion.endMs - motion.startMs
      const expected = 1000 / speed
      assert.ok(ms >= expected - 1 && ms <= expected + 50, `1 s sign at ${speed}x lasted ${ms} ms`)
    }
    assert.ok(h.rates.every((rate) => rate === speed))
  }
})

test('a chunk still composing is waited for in order, never skipped', async () => {
  const units = planUnits(['A', 'B', 'C'])
  units[1].motionAvailable = false
  units[1].status = 'pending'
  const h = harness(units)
  h.player.begin()
  h.player.videoPlaying()
  await h.run(3000)
  assert.deepEqual(h.played, ['A'])
  assert.equal(h.player.state, 'buffering')
  h.player.setUnits(planUnits(['A', 'B', 'C']), 'ready')
  await h.run(3000)
  assert.deepEqual(h.played, ['A', 'B', 'C'])
})

test('missing recordings block the whole sequence before anything plays', async () => {
  const units = planUnits(['A', 'pause-word', 'B'])
  units[2].status = 'unsupported'
  units[2].motionAvailable = false
  units[2].issues = [{ code: 'csv-missing-recording', steps: [3], message: 'No canonical library recording for step 3 B.' }]
  const h = harness(units)
  h.player.begin()
  h.player.videoPlaying()
  await h.run(3000)
  assert.deepEqual(h.played, [])
  assert.equal(h.player.state, 'blocked')
  assert.deepEqual(csvBlockers(units).map((b) => b.steps), [[3]])
  const view = describeCsv(h.player.snapshot())
  assert.equal(view.status, 'csv-blocked')
  assert.match(view.detail, /step 3 B/)
  assert.equal(view.csv.toggleDisabled, true)
})

test('a chunk rejected while playing stops the sequence when reached, after playing everything before it', async () => {
  const units = planUnits(['A', 'B', 'C'])
  units[2].motionAvailable = false
  units[2].status = 'pending'
  const h = harness(units)
  h.player.begin()
  h.player.videoPlaying()
  await h.run(100)
  const rejected = planUnits(['A', 'B', 'C'])
  rejected[2] = { ...rejected[2], status: 'motion-rejected', motionAvailable: false, issues: [{ code: 'motion-rejected', message: 'C failed.' }] }
  h.player.setUnits(rejected, 'ready')
  assert.match(describeCsv(h.player.snapshot()).detail, /will stop at: C failed/)
  await h.run(3000)
  assert.deepEqual(h.played, ['A', 'B'])
  assert.equal(h.player.state, 'blocked')
})

test('a viewer pause freezes signing and pause holds; resume continues where it stopped', async () => {
  const h = harness(planUnits(['A', 'pause-word', 'B'], { frames: 60 }), { frames: 60 })
  h.player.begin()
  h.player.videoPlaying()
  await h.run(1200) // A (1 s) done, 200 ms into the 500 ms hold
  assert.equal(h.player.state, 'pause-hold')
  h.player.videoPaused()
  await h.run(5000)
  assert.equal(h.player.state, 'paused')
  assert.deepEqual(h.played, ['A'])
  h.player.videoPlaying()
  await h.run(250)
  assert.equal(h.player.state, 'pause-hold', 'about 300 ms of the hold remained')
  await h.run(100)
  assert.deepEqual(h.played, ['A', 'B'])

  h.player.pauseByUser()
  assert.equal(h.adapter.snapshot().paused, true, 'the avatar itself is paused mid-sign')
  await h.run(3000)
  assert.equal(h.player.state, 'paused')
  h.player.resumeByUser()
  await h.run(1200)
  assert.equal(h.player.state, 'finished')
  const pause = h.player.timeline.find((entry) => entry.kind === 'pause')
  assert.ok(Math.abs(pause.endMs - pause.startMs - 500) <= 10, 'paused time is not counted in the hold')
})

test('the sequence keeps going after the video ends, and Start works with the video paused', async () => {
  const h = harness(planUnits(['A', 'B', 'C'], { frames: 60 }), { frames: 60 })
  h.player.begin()
  h.player.videoPlaying()
  await h.run(500)
  h.player.videoPaused({ ended: true })
  await h.run(4000)
  assert.deepEqual(h.played, ['A', 'B', 'C'])
  assert.equal(h.player.state, 'finished')

  const g = harness(planUnits(['X', 'Y']))
  g.player.begin()
  g.player.resumeByUser() // overlay "Start signing" with the video never started
  await g.run(3000)
  assert.deepEqual(g.played, ['X', 'Y'])
})

test('an advertisement freezes the sequence until it ends', async () => {
  const h = harness(planUnits(['A', 'B'], { frames: 60 }), { frames: 60 })
  h.player.begin()
  h.player.videoPlaying()
  h.player.setExternalPause(true)
  await h.run(3000)
  assert.equal(h.player.state, 'paused')
  h.player.setExternalPause(false)
  await h.run(3000)
  assert.deepEqual(h.played, ['A', 'B'])
})

test('only the current chunk and a short look-ahead are held in memory', async () => {
  const specs = Array.from({ length: 40 }, (_, i) => (i % 5 === 4 ? 'pause-word' : `G${i}`))
  const h = harness(planUnits(specs, { frames: 12 }), { frames: 12 })
  h.player.begin()
  h.player.videoPlaying()
  let peak = 0
  for (let i = 0; i < 400 && h.player.state !== 'finished'; i += 1) {
    await h.run(50)
    peak = Math.max(peak, h.player.cache.size)
  }
  assert.equal(h.player.state, 'finished')
  assert.equal(h.played.length, 32)
  assert.ok(peak <= 3, `peak cached motions ${peak}`)
  assert.equal(new Set(h.loads).size, h.loads.length, 'each chunk downloaded once')
})

test('stop() is final: no later chunk, pause timer or late download plays anything', async () => {
  let release
  const gate = new Promise((resolve) => { release = resolve })
  const h = harness(planUnits(['A', 'pause-word', 'B']), {
    loadMotion: async (unit) => { if (unit.glosses[0] === 'B') await gate; return motionFor(unit) },
  })
  h.player.begin()
  h.player.videoPlaying()
  await h.run(600) // A done, inside the pause, B's download pending
  h.player.stop()
  release()
  await h.run(3000)
  assert.deepEqual(h.played, ['A'])
  assert.equal(h.player.state, 'stopped')
  assert.equal(h.timeouts.size, 0)
  assert.equal(h.intervals.size, 0)
  assert.equal(h.adapter.isPlaying(), false)
  h.player.videoPlaying()
  h.player.resumeByUser()
  await h.run(1000)
  assert.deepEqual(h.played, ['A'])
})

test('changing speed mid-sequence re-times motion immediately and is reported, never chosen', async () => {
  const h = harness(planUnits(['A', 'B'], { frames: 60 }), { frames: 60 })
  h.player.begin()
  h.player.videoPlaying()
  await h.run(500)
  h.player.setSpeed(2)
  await h.run(250)
  assert.equal(h.played.length, 1)
  await h.run(50)
  assert.equal(h.played.length, 2, 'the second half of A ran at 2x')
  assert.equal(h.player.speed, 2)
})

test('the estimate scales signing by speed but never pauses, and gives the 7:00 speed', () => {
  const units = planUnits(['A', 'pause-word', 'B', 'pause-phrase'])
  units[0].motionDurationMs = 600_000
  units[2].motionDurationMs = 300_000
  const at1 = csvEstimate(units, 1)
  assert.equal(at1.pauseMs, 500)
  assert.equal(at1.totalMs, 900_500)
  assert.equal(csvEstimate(units, 2).totalMs, 450_500)
  assert.ok(Math.abs(at1.speedFor(7 * 60 * 1000) - 900_000 / 419_500) < 1e-9)
  assert.equal(at1.complete, true)
  units[2].motionAvailable = false
  assert.equal(csvEstimate(units, 1).complete, false)
  assert.equal(formatDuration(65_400), '1:05')
})

test('overlay wording names steps, pause kinds, and the chosen speed, never a target', async () => {
  const units = planUnits(['A B', 'pause-word', 'C', 'pause-phrase', 'D'], { frames: 60 })
  const h = harness(units, { frames: 60, speed: 1.5 })
  h.player.begin()
  let view = describeCsv(h.player.snapshot())
  assert.equal(view.status, 'csv-waiting')
  assert.equal(view.csv.toggleLabel, 'Start signing')
  assert.match(view.csv.progressText, /Steps 1–2 of 6/)
  assert.match(view.csv.estimateText, /at 1\.50×/)
  assert.doesNotMatch(view.csv.estimateText, /would need/)
  assert.match(view.csv.estimateText, /check that signs stay readable/)
  h.player.videoPlaying()
  await h.run(1400)
  view = describeCsv(h.player.snapshot())
  assert.equal(view.status, 'csv-pause-hold')
  assert.match(view.csv.progressText, /Hold 0\.5 s before WORD fingerspelling \(pause-word, step 3\)/)
  assert.equal(view.csv.toggleLabel, 'Pause signing')
  h.player.pauseByUser()
  view = describeCsv(h.player.snapshot())
  assert.equal(view.status, 'csv-paused')
  assert.equal(view.csv.toggleLabel, 'Resume signing')
  h.player.resumeByUser()
  await h.run(5000)
  view = describeCsv(h.player.snapshot())
  assert.equal(view.status, 'csv-finished')
  assert.match(view.csv.progressText, /All 6 steps signed in \d+:\d\d at 1\.50×/)
})

test('an avatar that refuses a chunk stops the sequence there instead of skipping it', async () => {
  const h = harness(planUnits(['A', 'B', 'C'], { frames: 60 }), { frames: 60 })
  h.player.begin()
  h.player.videoPlaying()
  await h.run(1200) // A finished, B started
  assert.deepEqual(h.played, ['A', 'B'])
  // What UnityIframeAvatarAdapter does when the host page rejects 'play': not playing, error.
  h.adapter.clear()
  h.player.failCurrent('Avatar calibration must complete before playback starts.')
  await h.run(3000)
  assert.deepEqual(h.played, ['A', 'B'], 'C is never played after B failed')
  assert.equal(h.player.state, 'error')
  const view = describeCsv(h.player.snapshot())
  assert.equal(view.status, 'csv-error')
  assert.match(view.detail, /Steps 2 were not signed: Avatar calibration/)
})

test('an added fingerspelling hold (no CSV step) holds 0.5 s and leaves step numbering intact', async () => {
  const units = planUnits(['N O U N', 'added-hold', 'OKAY'], { frames: 60 })
  const h = harness(units, { frames: 60 })
  h.player.begin()
  h.player.videoPlaying()
  await h.run(4100) // NOUN 4 s, then inside the added hold
  let view = describeCsv(h.player.snapshot())
  assert.equal(view.status, 'csv-pause-hold')
  assert.match(view.csv.progressText, /Hold 0\.5 s after WORD fingerspelling \(added before step 5/)
  assert.equal(h.player.snapshot().stepTotal, 5)
  await h.run(3000)
  assert.equal(h.player.state, 'finished')
  const hold = h.player.timeline.find((entry) => entry.kind === 'pause')
  assert.ok(Math.abs(hold.endMs - hold.startMs - 500) <= 10)
  assert.deepEqual(h.played, ['N O U N', 'OKAY'])
  view = describeCsv(h.player.snapshot())
  assert.match(view.csv.progressText, /All 5 steps signed/)
})
