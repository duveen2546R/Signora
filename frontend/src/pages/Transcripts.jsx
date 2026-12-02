import { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { api } from '../api/client'
import { transcriptRows } from '../transcriptRows'

const STAGES = {
  queued: 'Waiting to start…',
  transcribing: 'Transcribing the audio…',
  aligning: 'Lining up the sentences by meaning…',
  scoring: 'Comparing every sentence pair…',
}
const VERDICT_STYLE = {
  EQUIVALENT: { backgroundColor: '#e6ffe6', borderColor: '#4CAF50', color: '#1b5e20' },
  PARTIAL: { backgroundColor: '#fff8e1', borderColor: '#f9a825', color: '#7a5a00' },
  'NOT EQUIVALENT': { backgroundColor: '#ffebee', borderColor: '#e53935', color: '#b71c1c' },
}
const LABEL_STYLE = {
  same: { background: '#e6f4ea' },
  partial: { background: '#fff4d6' },
  contradiction: { background: '#fde2e1' },
  different: { background: '#eceff1' },
  unmatched: { background: '#f3e5f5' },
}
const AUDIO_ACCEPT = '.wav,.mp3,.m4a,.aac,.flac,.ogg,.opus,.aiff,.aif,.mp4,.mov,.webm,.mkv,audio/*,video/*'
const percent = (value) => Number.isFinite(value) ? `${Math.round(value * 100)}%` : '—'
const two = (value) => Number.isFinite(value) ? value.toFixed(2) : '—'

export function TranscriptResult({ result }) {
  return (
    <section aria-labelledby="transcript-result" style={{ marginTop: '2rem' }}>
      <div className="analysis__notice" style={{ ...(VERDICT_STYLE[result.decision] ?? VERDICT_STYLE.PARTIAL), marginBottom: '1rem' }}>
        <strong id="transcript-result">{result.decision}</strong>
        <p style={{ margin: 0 }}>{result.reason}</p>
      </div>
      <p>Subtitle meaning found in the audio: <strong>{percent(result.coverage.subtitle)}</strong> · audio meaning found in the subtitle: <strong>{percent(result.coverage.audio)}</strong> · mean similarity {two(result.meanSimilarity)} · contradictions {result.contradictions}</p>
      <p className="hint">{result.scope}{result.thresholdsCalibration?.test_macro_f1 != null && <> Thresholds calibrated on spoken test passages (held-out macro-F1 {two(result.thresholdsCalibration.test_macro_f1)}).</>}</p>
      {result.asrUncertainUnits?.length > 0 && <p className="hint">{result.asrUncertainUnits.length} audio sentence(s) were transcribed with low confidence; differences there may be transcription errors.</p>}
      <div className="analysis__table-wrap"><table>
        <thead><tr><th>Label</th><th>Subtitle</th><th>Audio (transcribed)</th><th>Why</th></tr></thead>
        <tbody>{transcriptRows(result).map((row) => <tr key={row.key} style={LABEL_STYLE[row.label]}>
          <td>{row.label}</td><td>{row.subtitle}</td><td>{row.audio}</td>
          <td>{row.pair ? <>cos {two(row.pair.cosine)} · entail {two(row.pair.entailSrtToAudio)}/{two(row.pair.entailAudioToSrt)}{row.pair.reasons.map((reason) => <div key={reason}>{reason}</div>)}</> : row.note}</td>
        </tr>)}</tbody>
      </table></div>
      {result.transcript && <details className="analysis__advanced"><summary>Full audio transcript ({result.asr?.model})</summary><p>{result.transcript}</p></details>}
    </section>
  )
}

export default function Transcripts() {
  const [params, setParams] = useSearchParams()
  const jobId = params.get('job')
  const [readiness, setReadiness] = useState(null)
  const [files, setFiles] = useState({ subtitle: null, audio: null })
  const [job, setJob] = useState(null)
  const [error, setError] = useState('')
  const [uploading, setUploading] = useState(false)

  useEffect(() => { api.transcriptReadiness().then(setReadiness).catch((e) => setError(e.message)) }, [])

  useEffect(() => {
    if (!jobId) return undefined
    const controller = new AbortController()
    let timer
    const poll = async () => {
      try {
        const result = await api.transcriptStatus(jobId, controller.signal)
        setJob(result)
        if (!['done', 'failed'].includes(result.status)) timer = setTimeout(poll, 1500)
      } catch (e) {
        if (e.name !== 'AbortError') setError(e.message)
      }
    }
    poll()
    return () => { controller.abort(); clearTimeout(timer) }
  }, [jobId])

  const submit = async (event) => {
    event.preventDefault()
    setError('')
    if (!files.subtitle || !files.audio) { setError('Select both a subtitle file and an audio file.'); return }
    setUploading(true)
    try {
      const created = await api.createTranscriptComparison(files.subtitle, files.audio)
      setJob(created)
      setParams({ job: created.id })
    } catch (e) {
      setError(e.message)
    } finally {
      setUploading(false)
    }
  }

  const busy = uploading || (job && !['done', 'failed'].includes(job.status))
  return (
    <section className="analysis">
      <header className="page-masthead"><p>05 / Transcripts</p><h1>Compare the<br />meaning.</h1><span>Subtitle against speech.<br />Sentence by sentence.</span></header>
      <div className="analysis__body">
        <div className="analysis__intro"><h2>Do two tellings say the same thing?</h2><p>Upload an SRT transcript and an audio recording of an independent telling. The audio is transcribed, both are split into sentences, lined up by meaning, and checked for missing, added and contradicting content.</p></div>
        {readiness && !readiness.ready && <p className="analysis__notice">{readiness.issue}</p>}
        {readiness?.note && <p className="hint">{readiness.note}</p>}
        <form onSubmit={submit}><fieldset disabled={!!busy} className="analysis__form"><legend className="analysis__eyebrow">01 · Upload both tellings</legend>
          <div className="analysis__uploads">
            {[['subtitle', 'Subtitle transcript', '.srt,.vtt', 'SRT or WebVTT, UTF-8.'], ['audio', 'Audio recording', AUDIO_ACCEPT, 'Speech in English; a video file works too.']].map(([key, title, accept, hint], index) => <div className="analysis__upload" key={key}>
              <span className="analysis__number">0{index + 1}</span><h3>{title}</h3><p className="hint">{hint}</p>
              <label className="field">Select the {title.toLowerCase()}<input type="file" accept={accept} onChange={(e) => setFiles((current) => ({ ...current, [key]: e.target.files?.[0] ?? null }))} /></label>
              {files[key] && <p className="analysis__filename">{files[key].name} · {(files[key].size / 1024 / 1024).toFixed(1)} MB</p>}
            </div>)}
          </div>
          <div className="analysis__submit"><button className="button" type="submit" disabled={readiness && !readiness.ready}>{uploading ? 'Uploading…' : 'Compare transcripts'}</button><p className="hint">Transcription takes about a tenth of the audio's length; the first run also downloads the models.</p></div>
        </fieldset></form>
        {error && <p className="analysis__notice" role="alert">{error}</p>}
        {job && STAGES[job.status] && <p className="status" aria-live="polite">{STAGES[job.status]}</p>}
        {job?.status === 'failed' && <p className="analysis__notice" role="alert">{job.error}</p>}
        {job?.status === 'done' && <TranscriptResult result={job.result} />}
      </div>
    </section>
  )
}
