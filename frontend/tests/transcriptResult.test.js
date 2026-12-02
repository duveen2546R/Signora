import assert from 'node:assert/strict'
import test from 'node:test'
import { createElement } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { createServer } from 'vite'

test('transcript result interleaves unmatched sentences and shows the verdict', async () => {
  const server = await createServer({ server: { middlewareMode: true, watch: null, hmr: false, ws: false }, appType: 'custom' })
  try {
    const { TranscriptResult } = await server.ssrLoadModule('/src/pages/Transcripts.jsx')
    const { transcriptRows } = await server.ssrLoadModule('/src/transcriptRows.js')
    const pair = (s, a, label, reasons = []) => ({ srt: [s], audio: [a], srtText: `S${s}`, audioText: `A${a}`, label, reasons, cosine: 0.9, entailSrtToAudio: 0.9, entailAudioToSrt: 0.8 })
    const result = {
      decision: 'PARTIAL', reason: 'Some content is missing.', coverage: { subtitle: 0.6, audio: 0.9 }, meanSimilarity: 0.8, contradictions: 1,
      pairs: [pair(0, 0, 'same'), pair(2, 2, 'contradiction', ['number mismatch: [7] vs [9]'])],
      unmatched: { subtitle: [1], audio: [1] },
      subtitleUnits: [{ text: 'S0' }, { text: 'S1' }, { text: 'S2' }], audioUnits: [{ text: 'A0' }, { text: 'A1' }, { text: 'A2' }],
      asrUncertainUnits: [2], scope: 'This pair only.', thresholdsCalibration: { test_macro_f1: 0.9 },
    }
    assert.deepEqual(transcriptRows(result).map((row) => row.key), ['p0-0', 'a1', 's1', 'p2-2'])
    const html = renderToStaticMarkup(createElement(TranscriptResult, { result }))
    assert.match(html, /PARTIAL/)
    assert.match(html, /60%/)
    assert.match(html, /number mismatch/)
    assert.match(html, /Only in the audio/)
    assert.match(html, /low confidence/)
    assert.match(html, /macro-F1 0.90/)
  } finally {
    await server.close()
  }
})
