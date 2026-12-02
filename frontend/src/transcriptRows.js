// One row per aligned pair, with sentences found on one side only placed where they occur.
export function transcriptRows(result) {
  const rows = result.pairs.map((pair) => ({ key: `p${pair.srt[0]}-${pair.audio[0]}`, order: pair.srt[0], tie: pair.audio[0], label: pair.label, subtitle: pair.srtText, audio: pair.audioText, pair }))
  for (const index of result.unmatched.subtitle) {
    rows.push({ key: `s${index}`, order: index, tie: -1, label: 'unmatched', subtitle: result.subtitleUnits[index].text, audio: '', note: 'Only in the subtitle' })
  }
  for (const index of result.unmatched.audio) {
    const before = result.pairs.filter((pair) => pair.audio.at(-1) < index).at(-1)
    rows.push({ key: `a${index}`, order: (before ? before.srt.at(-1) : -1) + 0.5, tie: index, label: 'unmatched', subtitle: '', audio: result.audioUnits[index].text, note: 'Only in the audio' })
  }
  return rows.sort((a, b) => a.order - b.order || a.tie - b.tie)
}
