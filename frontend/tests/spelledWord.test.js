import assert from 'node:assert/strict'
import test from 'node:test'
import { spelledRuns, spelledWordAt } from '../src/video/spelledWord.js'

const words = (unit) => unit.glosses.map((_, index) => spelledWordAt(unit, index))

test('each letter of a fingerspelled word names the whole word; ordinary signs name nothing', () => {
  const unit = { glosses: ['HELLO', 'B', 'E', 'N', 'D', 'FATHER'], fingerspelledWords: ['bend'] }
  assert.deepEqual(words(unit), [null, 'BEND', 'BEND', 'BEND', 'BEND', null])
})

test('back-to-back, repeated and nested words are told apart', () => {
  const unit = { glosses: ['A', 'A', 'N', 'O', 'N', 'A', 'N'], fingerspelledWords: ['a', 'an', 'on'] }
  assert.deepEqual(words(unit), ['A', 'AN', 'AN', 'ON', 'ON', 'AN', 'AN'])
})

test('punctuation is shown in the word but is not a letter', () => {
  const unit = { glosses: ['D', 'O', 'N', 'T'], fingerspelledWords: ["don't"] }
  assert.deepEqual(words(unit), ["DON'T", "DON'T", "DON'T", "DON'T"])
})

test('a CSV letter chunk is its word, even when the word is split across chunks', () => {
  const chunk = (glosses, fingerspelledWords, motionType = 'fingerspelling') => (
    { glosses, fingerspelledWords, csv: { kind: 'signs', motionType } })
  assert.equal(spelledWordAt(chunk(['S', 'U', 'B', 'J'], ['SUBJECTIVE'])), 'SUBJECTIVE')
  // No word column: the backend lists the distinct letters, so the letters signed are joined.
  assert.equal(spelledWordAt(chunk(['B', 'E', 'E'], ['B', 'E'])), 'BEE')
  assert.equal(spelledWordAt(chunk(['HI'], [], 'sign')), null)
})

test('missing units, words and positions never name a word', () => {
  assert.equal(spelledWordAt(null, 0), null)
  assert.equal(spelledWordAt({ glosses: ['A'], fingerspelledWords: ['a'] }, null), null)
  assert.deepEqual(spelledRuns({ glosses: ['HELLO'], fingerspelledWords: [] }), [])
})
