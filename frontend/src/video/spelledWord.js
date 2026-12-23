/**
 * Which whole word the avatar is fingerspelling, for the speech bubble above its head.
 *
 * A plan unit lists its signs as `glosses` (a fingerspelled word is one gloss per letter) and the
 * words it spells as `fingerspelledWords`, each word once. This puts the two back together, so a
 * sign's position in the unit names the word it is a letter of. It only reads what the backend
 * already decided; it never decides what is fingerspelled.
 *
 * Shared with the Chrome extension, which vendors this file (extension/tools/sync-vendor.mjs).
 */

const lettersOf = (word) => [...String(word ?? '')]
  .filter((character) => /\p{L}/u.test(character))
  .map((character) => character.toUpperCase())

/** Every fingerspelled word in a unit, in order: `{ word, start, end }` over gloss positions. */
export function spelledRuns(unit) {
  const glosses = unit?.glosses ?? []
  const words = (unit?.fingerspelledWords ?? []).filter((word) => lettersOf(word).length)
  if (!glosses.length || !words.length) return []

  if (unit.csv) {
    // A CSV chunk of letters is one word, or part of one too long for a single chunk - so the
    // word is taken whole, not matched. With no word in the CSV the letters themselves are listed.
    if (unit.csv.motionType !== 'fingerspelling') return []
    const named = words.length === 1 && lettersOf(words[0]).length > 1
    return [{ word: (named ? words[0] : glosses.join('')).toUpperCase(), start: 0, end: glosses.length }]
  }

  // Longest first, so "an" is never read as the word "a" followed by a stray N.
  const candidates = words.map((word) => ({ word: word.toUpperCase(), letters: lettersOf(word) }))
    .sort((a, b) => b.letters.length - a.letters.length)
  const runs = []
  for (let start = 0; start < glosses.length;) {
    const match = candidates.find(({ letters }) => letters.every((letter, i) => glosses[start + i] === letter))
    if (match) runs.push({ word: match.word, start, end: start + match.letters.length })
    start += match ? match.letters.length : 1
  }
  return runs
}

/** The word being spelled by the sign at `index` in the unit, or null for an ordinary sign. */
export function spelledWordAt(unit, index) {
  const runs = spelledRuns(unit)
  if (unit?.csv) return runs[0]?.word ?? null // the whole chunk is one word
  if (!Number.isInteger(index)) return null
  return runs.find((run) => index >= run.start && index < run.end)?.word ?? null
}
