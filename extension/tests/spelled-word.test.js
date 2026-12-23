/**
 * The speech bubble: which word the session reports as being fingerspelled, moment by moment, for
 * caption and CSV playback and for both avatar adapters.
 */
import assert from 'node:assert/strict'
import test from 'node:test'

globalThis.location ??= { href: 'https://www.youtube.com/watch?v=abcdefghijk' }
globalThis.window ??= { addEventListener() {}, removeEventListener() {} }

const { SignoraSession } = await import('../src/main.js')
const { MockAvatarAdapter } = await import('../src/avatar/adapter.js')
const { UnityIframeAvatarAdapter } = await import('../src/avatar/unity-iframe.js')
const { CsvSequencePlayer } = await import('../src/plan/csv-sequence.js')

// HELLO, then B E N D, each sign 0.5 s with a 0.1 s transition before the next one.
const unit = { id: 'u1', glosses: ['HELLO', 'B', 'E', 'N', 'D', 'FATHER'], fingerspelledWords: ['bend'] }
const motion = {
  fps: 60, frameCount: 216,
  segments: unit.glosses.map((gloss, i) => (
    { kind: 'sign', gloss, startFrame: i * 36, endFrame: i * 36 + 30, occurrenceIndex: i })),
}

test('captions: the word shows from its first letter to its last, without flickering between letters', () => {
  let now = 0
  const adapter = new MockAvatarAdapter({ now: () => now })
  const session = new SignoraSession()
  Object.assign(session, { adapter, allUnits: [unit], scheduler: { active: { id: 'u1' } } })
  adapter.play(motion)
  const at = (ms) => { now = ms; adapter.isPlaying(); return session.spelledWordNow() }
  assert.equal(at(100), null, 'HELLO is an ordinary sign')
  assert.equal(at(650), 'BEND')
  assert.equal(at(1150), 'BEND', 'kept through the transition between two letters')
  assert.equal(at(2700), 'BEND')
  adapter.pause()
  assert.equal(at(2900), 'BEND', 'kept while the viewer has paused')
  adapter.resume()
  session.adShowing = true
  assert.equal(session.spelledWordNow(), null, 'hidden during an advertisement')
  session.adShowing = false
  assert.equal(at(3400), null, 'FATHER is an ordinary sign')
  assert.equal(at(9000), null, 'finished')
})

test('the Unity adapter takes the position from the sign event and drops it when the motion ends', () => {
  const adapter = new UnityIframeAvatarAdapter({ hostUrl: 'http://localhost:5173/signora-avatar' })
  adapter.origin = 'http://localhost:5173'
  const say = (data) => adapter.onMessage({ origin: adapter.origin, data: { signora: 'event', ...data } })
  say({ name: 'sign', gloss: 'B', occurrenceIndex: 1 })
  assert.equal(adapter.snapshot().activeOccurrence, 1)
  say({ name: 'finished' })
  assert.equal(adapter.snapshot().activeOccurrence, null)
})

test('CSV: the word shows for its letter chunk only, not for signs or the holds around it', async () => {
  let now = 0
  const adapter = new MockAvatarAdapter({ now: () => now })
  const signs = (id, ordinal, glosses, words, motionType) => ({
    id, ordinal, glosses, fingerspelledWords: words, status: 'csv-order', motionAvailable: true, motionUrl: id,
    csv: { kind: 'signs', steps: [ordinal + 1], motionType },
  })
  const hold = (id, ordinal) => ({ id, ordinal, glosses: [], status: 'csv-pause', csv: { kind: 'pause', steps: [], pauseMs: 500 } })
  const player = new CsvSequencePlayer({
    adapter, now: () => now,
    loadMotion: async () => ({ fps: 60, frameCount: 60, segments: [] }),
    setInterval: () => 1, clearInterval() {}, setTimeout: () => 1, clearTimeout() {},
  })
  const session = new SignoraSession()
  Object.assign(session, { adapter, csvPlayer: player })
  player.setUnits([
    signs('a', 0, ['HI'], [], 'sign'), hold('h1', 1),
    signs('b', 2, ['N', 'O', 'U', 'N'], ['NOUN'], 'fingerspelling'), hold('h2', 3),
    signs('c', 4, ['FATHER'], [], 'sign'),
  ], 'ready')
  player.begin()
  player.videoPlaying()
  const seen = []
  for (; now < 6000 && !player.finished; now += 40) {
    player.tick()
    await Promise.resolve().then(() => new Promise((resolve) => setImmediate(resolve)))
    const entry = [player.current?.unit.id ?? null, session.spelledWordNow()]
    if (entry[0] && entry[0] !== seen.at(-1)?.[0]) seen.push(entry)
    else if (entry[0]) assert.deepEqual(entry, seen.at(-1), 'steady for the whole chunk')
  }
  assert.deepEqual(seen, [['a', null], ['h1', null], ['b', 'NOUN'], ['h2', null], ['c', null]])
  assert.equal(session.spelledWordNow(), null)
  player.stop()
})
