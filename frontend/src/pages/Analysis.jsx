import { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { api } from '../api/client'
import { BASELINE_SOURCES, EQUIVALENCE_SOURCES, SEPARATE_SOURCES, SOURCES, TAKE_SOURCES, buildAnalysisOptions, buildEquivalenceOptions, buildSeparateOptions } from '../analysisForm'


const STAGES = { queued: 'Waiting for the comparison to start…', inspecting: 'Checking files and recording clocks…', extracting: 'Tracking the joints in your video…', scoring: 'Comparing motion and preparing the report…' }
const INITIAL_WINDOWS = { suit: { start: '', end: '' }, non_suit: { start: '', end: '' }, video: { start: '', end: '' } }
const INITIAL_TIMING = Object.fromEntries(['suit', 'non_suit'].map((key) => [key, { description: '', video: '', fbx: '', rate: '1', evidence: '', rateEvidence: '' }]))
const observedDecision = (value) => ({ EQUIVALENT: 'Observed tolerance satisfied', 'NOT EQUIVALENT': 'Observed tolerance exceeded' }[value] ?? value)
const format = (value) => Number.isFinite(value) ? value.toFixed(3) : '—'


const VERDICT_STYLE = {
  EQUIVALENT: { backgroundColor: '#e6ffe6', borderColor: '#4CAF50', color: '#1b5e20' },
  'NOT EQUIVALENT': { backgroundColor: '#ffebee', borderColor: '#e53935', color: '#b71c1c' },
  INCONCLUSIVE: { backgroundColor: '#fff8e1', borderColor: '#f9a825', color: '#7a5a00' },
  'PARTIALLY EQUIVALENT': { backgroundColor: '#eef7ee', borderColor: '#7cb342', color: '#33691e' },
}
const angleList = (names) => (names ?? []).map((name) => name.replaceAll('_', ' ')).join(', ')

const upper = (pair) => Array.isArray(pair) ? format(pair[1]) : '—'
const percent = (value) => Number.isFinite(value) ? `${Math.round(value * 100)}%` : '—'

export function SecondaryResult({ job, secondary }) {
  const figure = job.summary.artifacts?.secondary_plot
  const margins = secondary.claim_margins ?? {}
  const timing = secondary.timing ?? {}
  const orientation = secondary.orientation ?? {}
  return (
    <section className="analysis__secondary" aria-labelledby="secondary-heading" style={{ marginTop: '2rem' }}>
      <div className="panel__head"><div><p className="analysis__eyebrow">Shape, timing and orientation</p><h3 id="secondary-heading">Exploratory secondary analysis</h3></div><span className="status">Exploratory — provisional margins, not pre-registered</span></div>
      <div className="analysis__notice" style={{ ...(VERDICT_STYLE[secondary.decision] ?? VERDICT_STYLE.INCONCLUSIVE), marginBottom: '1rem' }}>
        <strong>Secondary decision (exploratory): {secondary.decision}</strong>
        <p style={{ margin: 0 }}>{secondary.label} Confirmed: {angleList(secondary.confirmed) || 'none'}.{secondary.stopped_at && <> Stopped at: {angleList(secondary.stopped_at)}.</>} It never changes the verdict above.</p>
      </div>
      <p>{timing.status === 'ok'
        ? <>Timing (Fisher–Rao warp, local timing after synchronisation): <strong>{timing.decision}</strong> — weighted RMS shift {format(timing.value)} ms (upper {upper(timing.ci)}, margin {format(timing.margin)} ms); largest shift {format(timing.max_shift_ms)} ms.</>
        : <>Timing and shape unavailable: {timing.reason}</>}</p>
      <div className="analysis__table-wrap"><table>
        <thead><tr><th>Angle</th><th>Shape after alignment (RMS, upper, °)</th><th>Functional limits of agreement (this take)</th></tr></thead>
        <tbody>{Object.entries(secondary.angles ?? {}).map(([name, angle]) => <tr key={name}>
          <td>{name.replaceAll('_', ' ')}</td>
          <td>{angle.elastic_shape?.decision ?? '—'} · {format(angle.elastic_shape?.rms_deg)} (upper {upper(angle.elastic_shape?.rms_ci_deg)}) <span className="hint">margin ±{margins.elastic_shape_deg ?? '—'}°</span></td>
          <td>max |LoA| {format(angle.functional_limits?.max_abs_loa_deg)}° · {percent(angle.functional_limits?.fraction_within_margin)} of the sign within the margin{angle.functional_limits?.simultaneous_within_margin ? ' (simultaneously)' : ''}</td>
        </tr>)}</tbody>
      </table></div>
      {orientation.status === 'ok'
        ? <div className="analysis__table-wrap"><table>
          <thead><tr><th>SO(3) orientation (trunk frame)</th><th>Decision</th><th>RMS geodesic (upper, °)</th><th>Offset (°)</th><th>Masked</th></tr></thead>
          <tbody>{Object.entries(orientation.measures ?? {}).map(([name, measure]) => <tr key={name}>
            <td>{name.replaceAll('_', ' ')}</td>
            <td><strong>{measure.decision}</strong>{measure.reason && <span className="hint"> ({measure.reason})</span>}</td>
            <td>{format(measure.rms_deg)} (upper {upper(measure.rms_ci_deg)}) <span className="hint">margin {format(measure.margin_deg)}°</span></td>
            <td>{measure.offset_estimated === false ? 'not estimable (straight arm at rest)' : format(measure.offset_deg)}</td>
            <td>{percent(measure.masked_fraction)}</td>
          </tr>)}</tbody>
        </table></div>
        : <p className="hint">SO(3) orientation unavailable: {orientation.reason}</p>}
      <HandshapeResult job={job} fingers={secondary.fingers} />
      <HandshapeResult job={job} fingers={secondary.fingers_front} view="front" />
      <HandshapeResult job={job} fingers={secondary.fingers_hamer} view="hamer" />
      {figure && <figure className="analysis__figure" style={{ border: '1px solid var(--rule-on-light, #e2e8f0)', margin: '1.5rem 0', padding: '1.25rem', background: '#fff', borderRadius: '16px' }}>
        <img src={api.analysisFile(job.jobId, figure)} alt="Exploratory Fisher–Rao timing shift, shape after alignment, and SO(3) geodesic orientation error" style={{ width: '100%', height: 'auto', display: 'block', borderRadius: '8px' }} />
        <figcaption style={{ marginTop: '0.85rem' }}>Exploratory. Top: video timing shift against the FBX after elastic alignment. Middle: RMS difference left after alignment. Bottom: hand and upper-arm orientation error in the trunk frame.</figcaption>
      </figure>}
    </section>
  )
}

export function HandshapeResult({ job, fingers, view }) {
  if (!fingers?.status) return null
  const front = view === 'front'
  const hamer = view === 'hamer'
  if (fingers.status !== 'ok') return <p className="hint">{hamer ? 'Handshape against HaMeR' : front ? 'Front-view handshape' : 'Handshape'} unavailable: {fingers.reason}</p>
  const figure = front ? job.summary.artifacts?.fingers_front_plot : job.summary.artifacts?.fingers_plot
  return (
    <div className="analysis__handshape" style={{ marginTop: '1.5rem' }}>
      <h4>Handshape{hamer ? ' against HaMeR (3D hand model)' : front ? ' as seen from the front camera' : ''}, {fingers.hand} (signing) hand{hamer ? '' : ' — exploratory'}: <strong>{fingers.handshape_decision}</strong></h4>
      {hamer && <p className="hint">{fingers.view === 'hamer_3d'
        ? 'Compared in 3D: finger angles from HaMeR\'s 3D hand against the suit\'s 3D hand (pre-registered). The earlier image-plane comparison is kept in the full report as exploratory.'
        : 'Compared in the image plane (HaMeR projected onto the front view).'}</p>}
      {hamer && fingers.excluded_measures?.length > 0 && <p className="hint">Excluded from the handshape decision: {angleList(fingers.excluded_measures)} ({fingers.exclusion_reason})</p>}
      {front && fingers.scope && <p className="hint">{fingers.scope}</p>}
      <p className="hint">All seven finger measures must pass (intersection–union). Each finger's flexion is its whole length (knuckle to tip) against the palm line; tested on the {fingers.tested_on ?? 'sign window'}{Number.isFinite(fingers.held_s) ? ` (${fingers.held_s.toFixed(2)} s)` : ''}. Finger points need millimetre precision; expect INCONCLUSIVE unless the hands are filmed sharply.</p>
      <div className="analysis__table-wrap"><table>
        <thead><tr><th>Measure</th><th>Decision</th><th>RMS (upper, °)</th><th>Rest-pose offset (°, not removed)</th><th>Masked</th></tr></thead>
        <tbody>{Object.entries(fingers.measures ?? {}).map(([name, measure]) => <tr key={name}>
          <td>{name.replaceAll('_', ' ')}</td>
          <td><strong>{measure.decision}</strong>{measure.excluded && <span className="hint"> (excluded)</span>}{measure.reason && <span className="hint"> ({measure.reason})</span>}</td>
          <td>{format(measure.rms_deg)} (upper {upper(measure.rms_ci_deg)}) <span className="hint">margin {format(measure.margin_deg)}°</span></td>
          <td>{hamer ? '—' : measure.offset_rule === 'none' ? format(measure.hold_offset_deg) : (measure.offset_estimated === false ? 'not estimable' : format(measure.offset_deg))}</td>
          <td>{percent(measure.masked_fraction)}</td>
        </tr>)}</tbody>
      </table></div>
      {figure && <figure className="analysis__figure" style={{ border: '1px solid var(--rule-on-light, #e2e8f0)', margin: '1.5rem 0', padding: '1.25rem', background: '#fff', borderRadius: '16px' }}>
        <img src={api.analysisFile(job.jobId, figure)} alt="Exploratory handshape measures of the signing hand from the FBX and the two-view video, and their difference" style={{ width: '100%', height: 'auto', display: 'block', borderRadius: '8px' }} />
      </figure>}
    </div>
  )
}

const DEPTH_LABEL = { index: 'knuckle centre', index_mcp: 'index knuckle', pinky_mcp: 'pinky knuckle' }
const depthName = (name) => { const [side, ...part] = name.split('_'); return `${side} ${DEPTH_LABEL[part.join('_')] ?? part.join(' ')}` }
const centimetres = (value) => Number.isFinite(value) ? value.toFixed(1) : '—'

export function DepthResult({ job, depth }) {
  const figure = job.summary.artifacts?.depth_plot
  return (
    <section className="analysis__depth" aria-labelledby="depth-heading" style={{ marginTop: '2rem' }}>
      <div className="panel__head"><div><p className="analysis__eyebrow">Arms and hands in 3D</p><h3 id="depth-heading">Depth in front of the chest</h3></div><span className="status">Descriptive — not part of the verdict</span></div>
      {depth.status === 'ok'
        ? <><p className="hint">{depth.scope} Distances use the suit's shoulder width of {centimetres(depth.shoulder_width_cm)} cm.</p>
          <div className="analysis__table-wrap"><table>
            <thead><tr><th>Point</th><th>RMS depth difference (cm)</th><th>After the hold offset (cm)</th><th>Hold offset (cm)</th><th>Largest difference (cm)</th><th>Video noise SD (cm)</th></tr></thead>
            <tbody>{Object.entries(depth.points ?? {}).map(([name, point]) => <tr key={name}>
              <td>{depthName(name)}</td>
              {point.status === 'ok'
                ? <><td>{centimetres(point.rms_cm)}</td><td>{centimetres(point.rms_offset_corrected_cm)}</td><td>{centimetres(point.hold_offset_cm)}</td><td>{centimetres(point.max_abs_cm)}</td><td>{centimetres(point.measurement_sd_cm)}</td></>
                : <td colSpan={5}>{point.reason}</td>}
            </tr>)}</tbody>
          </table></div></>
        : <p className="hint">Depth unavailable: {depth.reason}</p>}
      {figure && <figure className="analysis__figure" style={{ border: '1px solid var(--rule-on-light, #e2e8f0)', margin: '1.5rem 0', padding: '1.25rem', background: '#fff', borderRadius: '16px' }}>
        <img src={api.analysisFile(job.jobId, figure)} alt="Depth of each elbow, wrist and hand point in front of the chest over the sign, from the suit and from the two-view video" style={{ width: '100%', height: 'auto', display: 'block', borderRadius: '8px' }} />
        <figcaption style={{ marginTop: '0.85rem' }}>How far each point is in front of the chest during the sign: suit (dark) and two-view video (blue) with the video's 90% measurement band.</figcaption>
      </figure>}
    </section>
  )
}

const score = (value) => Number.isFinite(value) ? `${Math.round(value)}%` : '—'
const scoreRange = (pair) => Array.isArray(pair) ? `${score(pair[0])}–${score(pair[1])}` : '—'

// Descriptive suit–video agreement (backend similarity.py): 50% sits exactly at the pre-registered
// margin, so it restates the RMS results and never replaces the equivalence decision.
export function AgreementResult({ similarity }) {
  const groups = Object.values(similarity?.groups ?? {})
  if (groups.length === 0) return null
  return (
    <section aria-labelledby="agreement-heading" style={{ marginBottom: '1.5rem' }}>
      <p className="analysis__eyebrow">Suit–video agreement</p>
      <h3 id="agreement-heading" style={{ margin: 0 }}>How closely the suit and the video agree on this take</h3>
      <div className="analysis__metrics">{groups.map((group) => <div key={group.name}>
        <span>{group.name}</span>
        <strong>{score(group.score)}</strong>
        {group.score === null || group.score === undefined
          ? <small>Unavailable: {group.reason}</small>
          : <small>{group.total > 1 ? <>Range {scoreRange(group.range)} ({group.range_meaning}). Weakest: {group.weakest.name.replaceAll('_', ' ')} {score(group.weakest.score)}.{group.scored < group.total && <> Scored {group.scored} of {group.total}.</>}</> : <>Range {scoreRange(group.range)}.</>}</small>}
      </div>)}</div>
      <p className="hint">{similarity.label} Score = {similarity.formula}.</p>
    </section>
  )
}

const itemName = (name) => name.replaceAll('_', ' ')

export function ProblemList({ problems }) {
  if (!problems?.length) return null
  return (
    <div className="analysis__notice" style={{ ...VERDICT_STYLE.INCONCLUSIVE, marginBottom: '1.5rem' }} role="alert">
      <strong>Problems</strong>
      <ul style={{ margin: '0.5rem 0 0', paddingLeft: '1.2rem' }}>{problems.map((problem, index) => <li key={index}>{problem}</li>)}</ul>
    </div>
  )
}

export function SingleTakeResult({ job }) {
  const summary = job.summary
  const similarity = summary.similarity ?? {}
  const overall = similarity.overall ?? {}
  const groups = similarity.groups ?? {}
  const parts = overall.parts ?? {}
  const timing = groups.timing?.score === null || groups.timing?.score === undefined ? null : groups.timing
  // Hand location stays in the full report only: its body frame inherits the video's shoulder-keypoint offset.
  const cards = [['Upper body', parts.arms_trunk], ['Fingers', parts.handshape], ['Timing', timing]]
  const rows = [...Object.entries(groups.arms_trunk?.items ?? {}), ...Object.entries(groups.handshape?.items ?? {})]
  const pck = similarity.pck ?? {}
  return (
    <section className="analysis__results" aria-labelledby="results-heading">
      <div className="panel__head"><div><p className="analysis__eyebrow">{summary.performance_id}</p><h2 id="results-heading">Similarity score</h2></div></div>
      <ProblemList problems={summary.problems} />
      <div className="analysis__metrics" style={{ gridTemplateColumns: '1fr' }}><div>
        <span>Overall — upper body and fingers</span>
        <strong>{score(overall.score)}</strong>
        <small>{scoreRange(overall.range)}{overall.missing?.length > 0 && ` · not measured: ${overall.missing.map(itemName).join(', ')}`}</small>
      </div></div>
      <div className="analysis__metrics">{cards.map(([label, part]) => <div key={label}>
        <span>{label}</span><strong>{score(part?.score)}</strong><small>{part ? scoreRange(part.range) : 'not measured'}</small>
        {label === 'Upper body' && pck.mean !== null && pck.mean !== undefined && <small>{score(pck.mean)} of the sign within margin (PCK)</small>}
      </div>)}</div>
      <div className="analysis__table-wrap"><table>
        <thead><tr><th>Measure</th><th>Score</th><th>Range</th><th title="Share of the sign within the margin">Within margin</th><th>Decision</th></tr></thead>
        <tbody>{rows.map(([name, item]) => <tr key={name}>
          <td>{itemName(name)}</td><td><strong>{score(item.score)}</strong></td>
          <td>{item.score === null || item.score === undefined ? (item.reason ?? '—') : scoreRange(item.range)}</td>
          <td>{score(item.pck)}</td>
          <td>{item.decision ?? '—'}</td>
        </tr>)}</tbody>
      </table></div>
      {summary.artifacts?.single_take_report && <p><a className="button button--ghost" href={api.analysisFile(job.jobId, summary.artifacts.single_take_report, true)}>Download full report (JSON)</a></p>}
    </section>
  )
}

const CATEGORY_LABEL = { paths: 'Paths', posture: 'Posture', palm: 'Palm orientation', handshape: 'Handshape' }
const PARAMETER_LABEL = { handshape: 'Handshape', location: 'Location', orientation: 'Orientation', movement: 'Movement' }
const pts = (value) => Number.isFinite(value) ? value.toFixed(1) : '—'
const ptsRange = (pair) => Array.isArray(pair) && Number.isFinite(pair[0]) ? `${pts(pair[0])}–${pts(pair[1])}` : '—'
const difference = (value, unit) => Number.isFinite(value) ? `${value.toFixed(unit === 'deg' ? 1 : 3)}${unit === 'deg' ? '°' : ` ${unit}`}` : '—'
const totalText = (section) => section?.total !== null && section?.total !== undefined ? `${pts(section.total)} / 100` : section?.range ? `${ptsRange(section.range)} / 100` : 'Unavailable'

export function SeparateTakeResult({ job }) {
  const summary = job.summary
  const section = summary.score
  const artifacts = summary.artifacts ?? {}
  const download = (name) => api.analysisFile(job.jobId, name, true)
  if (!section) {
    return <section className="analysis__results" aria-labelledby="results-heading">
      <p className="analysis__eyebrow">{summary.performance_id} · 3D movement similarity</p>
      <h2 id="results-heading">Review the inputs</h2>
      <ProblemList problems={[summary.reason ?? 'These performances could not be scored.', ...(summary.warnings ?? [])]} />
      <p className="hint">No score is shown: the cameras could not measure the movement well enough. Check that both videos show the whole sign, that the side phone is 60–90° to the side, and that the signer holds still before the sign.</p>
    </section>
  }
  const items = summary.items ?? {}
  const baseline = summary.baseline
  const sign = summary.sign_parameters
  return (
    <section className="analysis__results" aria-labelledby="results-heading">
      <div className="panel__head"><div><p className="analysis__eyebrow">{summary.performance_id} · separate performances</p><h2 id="results-heading">3D movement similarity</h2></div><span className="status">Exploratory</span></div>
      <ProblemList problems={summary.review} />
      {sign?.score && <>
        <div className="analysis__metrics" style={{ gridTemplateColumns: '1fr' }}><div>
          <span>Same sign? Handshape, location, orientation and movement in the main part of the sign</span>
          <strong>{totalText(sign.score)}</strong>
          <small>Only the main part counts: the move into and out of the sign, speed, timing and which joint moves first are left out, because two performances never match exactly.{sign.movement_applicable === false ? ' This sign holds still in its main part, so the score comes from handshape, location and orientation.' : ''}</small>
          {baseline?.parameters?.score && <small>Signer's own repetition (video vs video): {totalText(baseline.parameters.score)}</small>}
        </div></div>
        <div className="analysis__metrics">{Object.entries(sign.score.categories ?? {}).map(([key, category]) => <div key={key}>
          <span>{PARAMETER_LABEL[key] ?? key}</span>
          <strong>{category.applicable === false ? 'Not applicable' : `${category.missing > 0 ? ptsRange(category.range) : pts(category.earned)} / ${category.points}`}</strong>
          <small>{category.applicable === false ? 'no movement in the main part' : category.missing > 0 ? `${pts(category.missing)} points not measured` : 'complete'}</small>
        </div>)}</div>
        <div className="analysis__table-wrap"><table>
          <thead><tr><th>Parameter</th><th>Measure</th><th>Difference</th><th>Points</th><th>Note</th></tr></thead>
          <tbody>{Object.entries(sign.items ?? {}).flatMap(([category, entries]) => Object.entries(entries).map(([name, item]) => <tr key={`sign-${category}-${name}`}>
            <td>{PARAMETER_LABEL[category] ?? category}</td><td>{itemName(name)}</td>
            <td>{item.unit === 'share of the larger' && Number.isFinite(item.value) ? `${Math.round(item.value * 100)}%` : difference(item.value, item.unit)}</td>
            <td>{pts(sign.score.categories?.[category]?.contributions?.[name])}</td>
            <td>{item.reason ?? ''}</td>
          </tr>))}</tbody>
        </table></div>
        {sign.notes?.length > 0 && <p className="hint">{sign.notes.join(' ')}</p>}
        <h3>Frame-by-frame similarity (stricter: includes how the arm travels)</h3>
      </>}
      <div className="analysis__metrics" style={{ gridTemplateColumns: '1fr' }}><div>
        <span>Suit performance vs video performance</span>
        <strong>{totalText(section)}</strong>
        <small>{section.withheld ? `Total withheld: ${section.withheld}` : section.status === 'partial' ? 'Range: some measures could not be compared (they count 0 in the lower and full points in the upper bound)' : 'All measures compared'}</small>
        {baseline?.baseline && <small>Signer's own repetition (video vs video): {totalText(baseline.baseline)}</small>}
      </div></div>
      <div className="analysis__metrics">{Object.entries(section.categories ?? {}).map(([key, category]) => <div key={key}>
        <span>{CATEGORY_LABEL[key] ?? key}</span>
        <strong>{category.missing > 0 ? ptsRange(category.range) : pts(category.earned)} / {category.points}</strong>
        <small>{category.missing > 0 ? `${pts(category.missing)} points not measured` : 'complete'}</small>
      </div>)}</div>
      <div className="analysis__table-wrap"><table>
        <thead><tr><th>Category</th><th>Measure</th><th>Difference</th><th>Coverage</th><th>Points</th><th>Note</th></tr></thead>
        <tbody>{Object.entries(items).flatMap(([category, entries]) => Object.entries(entries).map(([name, item]) => <tr key={`${category}-${name}`}>
          <td>{CATEGORY_LABEL[category] ?? category}</td><td>{itemName(name)}</td>
          <td>{difference(item.rms, item.unit)}</td>
          <td>{Number.isFinite(item.coverage) ? `${Math.round(item.coverage * 100)}%` : '—'}</td>
          <td>{pts(section.categories?.[category]?.contributions?.[name])}</td>
          <td>{item.reason ?? (item.noise_rms > 0 ? `video noise removed: ${difference(item.noise_rms, item.unit)}` : item.method ?? '')}</td>
        </tr>))}</tbody>
      </table></div>
      <h3>Timing (not in the score)</h3>
      <div className="analysis__table-wrap"><table>
        <thead><tr><th>Performance</th><th>Duration</th><th>Movements</th><th>Holds</th></tr></thead>
        <tbody>{Object.entries(summary.windows ?? {}).map(([label, entry]) => <tr key={label}><td>{label}</td><td>{Number.isFinite(entry.duration_s) ? `${entry.duration_s.toFixed(2)} s` : '—'}</td><td>{entry.movements ?? '—'}</td><td>{entry.holds ?? '—'}</td></tr>)}</tbody>
      </table></div>
      <h3>Sensitivity to the references</h3>
      <div className="analysis__table-wrap"><table>
        <thead><tr><th>References</th><th>Paths</th><th>Posture</th><th>Palm</th><th>Handshape</th><th>Score</th></tr></thead>
        <tbody>{(summary.profiles ?? []).map((profile) => <tr key={profile.multiplier}>
          <td>×{profile.multiplier}</td><td>{difference(profile.reference?.paths, summary.configuration?.units?.paths ?? 'arm lengths')}</td><td>{difference(profile.reference?.posture, 'deg')}</td><td>{difference(profile.reference?.palm, 'deg')}</td><td>{difference(profile.reference?.handshape, 'deg')}</td>
          <td>{totalText(profile)}</td>
        </tr>)}</tbody>
      </table></div>
      {summary.warnings?.length > 0 && <details className="analysis__advanced"><summary>Corrections and warnings</summary><ul>{summary.warnings.map((warning, index) => <li key={index}>{warning}</li>)}</ul></details>}
      {artifacts.figure && <figure className="analysis__figure"><img src={api.analysisFile(job.jobId, artifacts.figure)} alt="Posture angles of the video and suit performances at matched movement progress" style={{ width: '100%', height: 'auto' }} /></figure>}
      <p className="hint">{summary.label ?? 'Exploratory movement similarity of two separate performances.'} It is not suit accuracy and not sign comprehension. References are provisional ({summary.configuration?.version}).</p>
      <p>{artifacts.summary && <a className="button button--ghost" href={download(artifacts.summary)}>Download summary (JSON)</a>} {artifacts.phases_csv && <a className="button button--ghost" href={download(artifacts.phases_csv)}>Download per-phase CSV</a>}</p>
    </section>
  )
}

export function Result({ job }) {
  const summary = job.summary
  if (summary.comparison_kind === 'separate_take_3d') return <SeparateTakeResult job={job} />
  if (summary.comparison_kind === 'single_take_equivalence' && summary.status === 'refused') {
    return <section className="analysis__results" aria-labelledby="results-heading">
      <p className="analysis__eyebrow">{summary.performance_id}</p>
      <h2 id="results-heading">Could not analyse this take</h2>
      <ProblemList problems={summary.problems?.length ? summary.problems : [summary.reason]} />
      {summary.artifacts?.single_take_report && <a className="button button--ghost" href={api.analysisFile(job.jobId, summary.artifacts.single_take_report, true)}>Download refusal report (JSON)</a>}
    </section>
  }
  if (summary.single_take) return <SingleTakeResult job={job} />
  const primaryMode = summary.primary_analysis ?? (summary.analyses?.synchronized?.status === 'descriptive' ? 'synchronized' : 'phase_normalized')
  const analysis = summary.analyses?.[primaryMode] ?? { status: 'indeterminate', reason: 'No position analysis is available in this report.' }
  const available = analysis.status === 'descriptive'
  const certificates = Object.entries(analysis.comparison?.equivalence ?? {}).filter(([, certificate]) => certificate?.domains)
  const domains = certificates[0]?.[1].domains ?? {}
  const historical = summary.assessment_kind !== 'observed_tolerance'
  const similarity = summary.comparison_kind === 'movement_similarity' || job.recordingRelationshipCorrection === 'separate_repetitions'
  const artifacts = summary.artifacts ?? {}
  const figures = Array.isArray(artifacts.figures) ? artifacts.figures : []

  const trajectoriesPlot = artifacts.trajectories_plot
    ?? figures.find((f) => f.includes('synchronized_trajectories'))
    ?? figures.find((f) => f.includes('phase_normalized_trajectories'))
    ?? figures.find((f) => f.includes('trajectories'))

  const anglesPlot = artifacts.angles_plot
    ?? figures.find((f) => f.includes('synchronized_angles') && !f.includes('errors'))
    ?? figures.find((f) => f.includes('phase_normalized_angles') && !f.includes('errors'))
    ?? figures.find((f) => (f.endsWith('angles.png') || f.endsWith('angles.svg')) && !f.includes('errors'))

  return (
    <section className="analysis__results" aria-labelledby="results-heading">
      <div className="panel__head"><div><p className="analysis__eyebrow">Your comparison</p><h2 id="results-heading">Analysis Results</h2></div><span className="status">Report generated</span></div>
      <p>{summary.performance_id}</p>
      {summary.message ? (
        <div
          className="analysis__notice"
          style={{
            backgroundColor: summary.equivalence_verdict === 'PASS' ? '#e6ffe6' : '#fff4e5',
            borderColor: summary.equivalence_verdict === 'PASS' ? '#4CAF50' : '#ff9800',
            color: summary.equivalence_verdict === 'PASS' ? '#1b5e20' : '#b74700',
            marginBottom: '2rem'
          }}
        >
          <strong style={{ fontSize: '1.05rem', display: 'block', marginBottom: '0.25rem' }}>{summary.message}</strong>
          <p style={{ margin: 0 }}>
            {summary.message_detail ||
              (summary.equivalence_verdict === 'PASS'
                ? 'The continuous 3D biometric curves fell strictly within the mathematical acceptance boundaries.'
                : 'Observed continuous joint curves exceeded the statistical equivalence margin.')}
          </p>
        </div>
      ) : (
        <p className="analysis__notice"><strong>Statistical equivalence not established.</strong> This report measures observable projected movement. Both tolerance profiles are exploratory; measurement uncertainty and acceptance margins have not been independently validated.</p>
      )}

      {/* Visual Graphs: 2D Trajectories and Projected Elbow Angles */}
      {(trajectoriesPlot || anglesPlot) && (
        <div className="analysis__graphs" style={{ margin: '2rem 0' }}>
          <div className="panel__head" style={{ marginBottom: '1.25rem' }}>
            <div>
              <p className="analysis__eyebrow" style={{ marginBottom: '4px' }}>Motion Verification</p>
              <h3 style={{ fontSize: '1.35rem', fontWeight: 600 }}>Biometric Trajectory & Joint Angle Curves</h3>
            </div>
          </div>

          {trajectoriesPlot && (
            <figure className="analysis__figure" style={{ border: '1px solid var(--rule-on-light, #e2e8f0)', marginBottom: '2rem', padding: '1.25rem', background: '#fff', borderRadius: '16px' }}>
              <img
                src={api.analysisFile(job.jobId, trajectoriesPlot)}
                alt="Figure 4.5: Two-dimensional wrist and elbow trajectories from the reference video and MotionCapture FBX"
                style={{ width: '100%', height: 'auto', display: 'block', borderRadius: '8px' }}
              />
              <figcaption style={{ marginTop: '0.85rem', fontWeight: 500, color: 'var(--charcoal, #1e293b)', lineHeight: 1.5 }}>
                <strong>FIGURE 4.5:</strong> Two-dimensional wrist and elbow trajectories from the reference video and MotionCapture FBX.
              </figcaption>
            </figure>
          )}

          {anglesPlot && (
            <figure className="analysis__figure" style={{ border: '1px solid var(--rule-on-light, #e2e8f0)', marginBottom: '2rem', padding: '1.25rem', background: '#fff', borderRadius: '16px' }}>
              <img
                src={api.analysisFile(job.jobId, anglesPlot)}
                alt="Figure 4.6: Projected left and right elbow angles over reference-video time for the video and MotionCapture FBX"
                style={{ width: '100%', height: 'auto', display: 'block', borderRadius: '8px' }}
              />
              <figcaption style={{ marginTop: '0.85rem', fontWeight: 500, color: 'var(--charcoal, #1e293b)', lineHeight: 1.5 }}>
                <strong>FIGURE 4.6:</strong> Projected left and right elbow angles over reference-video time for the video and MotionCapture FBX.
              </figcaption>
            </figure>
          )}

        </div>
      )}
      {!summary.message && historical && <p className="hint">Historical report: earlier scores and coverage rules are retained. Earlier equivalence labels describe observed thresholds only. Run a new comparison for native-clock coverage checks.</p>}
      {!summary.message && <p className="hint">Alignment: {primaryMode === 'synchronized' ? 'Declared or estimated synchronized timing' : 'Phase-normalized movement'}. Camera: {analysis.reference_view === 'front' ? 'Front view — declared reference orientation' : 'Automatic torso fit'}.</p>}
      {!summary.message && analysis.reference_view === 'front' && <p className="analysis__notice">The FBX is projected into an upright front view using its shoulders and world up. Review the overlay to confirm this matches the reference camera.</p>}
      {!summary.message && analysis.calibration_sensitivity?.unresolved && <p className="analysis__notice">Camera orientation remains ambiguous. Review the projected overlay before interpreting the verdict.</p>}

      {summary.artifacts?.comparison_overlay && <details className="analysis__advanced">
        <summary>Review video and projected FBX orientation</summary>
        <p className="hint">Video landmarks and the projected FBX at five sample times. Check shoulder direction, upright posture, and arm placement before interpreting the scores.</p>
        <img src={api.analysisFile(job.jobId, summary.artifacts.comparison_overlay)} alt="Video landmarks and projected FBX skeletons at five sample times" style={{ width: '100%', height: 'auto' }} />
      </details>}

      {available && !summary.message ? <>
        <h3>Observed Movement Assessment</h3>

        {/* Primary Statistical Overview: Functional Equivalence */}
        {certificates.length > 0 && (
          <div className="analysis__notice" style={{ marginTop: '1rem', marginBottom: '2rem', backgroundColor: 'inherit', padding: 0, border: 'none' }}>
            <p style={{ marginBottom: '1rem' }}>
              <strong>Observed tolerance checks:</strong> Each domain requires complete measurements of all required sides and joints over at least 80% of assessed time. Replication uses the maximum assessed deviation; the wider legacy profile uses a time-weighted P95. Passing these checks does not establish statistical equivalence or sign comprehension.
            </p>
            <div className="analysis__table-wrap">
              <table className="jobs" style={{ width: '100%', borderCollapse: 'collapse', textAlign: 'left' }}>
                <thead>
                  <tr style={{ borderBottom: '2px solid #ccc' }}>
                    <th style={{ padding: '0.75rem 0.5rem' }}>Measured domain</th>
                    <th style={{ padding: '0.75rem 0.5rem' }}>Exploratory limit</th>
                    {certificates.map(([label, certificate]) => <th key={label} style={{ padding: '0.75rem 0.5rem', textAlign: 'center' }}>{certificate.label ?? label}</th>)}
                  </tr>
                </thead>
                <tbody>
                  {Object.entries(domains).map(([key, suitDomain]) => {
                    const formatDeviation = format;
                    const renderCell = (label, dom = { status: 'INCONCLUSIVE' }) => (
                      <td key={label} style={{ padding: '0.75rem 0.5rem', textAlign: 'center', backgroundColor: dom.status === 'PASS' ? 'rgba(74, 222, 128, 0.15)' : (dom.status === 'FAIL' ? 'rgba(239, 68, 68, 0.15)' : 'rgba(253, 224, 71, 0.15)') }}>
                        <strong>{dom.status === 'PASS' ? 'Observed threshold satisfied' : dom.status === 'FAIL' ? 'Observed threshold exceeded' : dom.status}</strong><br/>
                        <small>{formatDeviation(dom.tested_deviation ?? dom.max_deviation)}{dom.statistic === 'p95' ? ' (95th pct.)' : ''}</small><br /><small>Coverage: {Number.isFinite(dom.valid_fraction) ? `${(dom.valid_fraction * 100).toFixed(1)}%` : 'unavailable'}</small>
                      </td>
                    );
                    return (
                      <tr key={key} style={{ borderBottom: '1px solid #eee' }}>
                        <td style={{ padding: '0.75rem 0.5rem' }}><strong>{suitDomain.domain}</strong></td>
                        <td style={{ padding: '0.75rem 0.5rem' }}>{suitDomain.margin}</td>
                        {certificates.map(([label, certificate]) => renderCell(label, certificate.domains[key]))}
                      </tr>
                    );
                  })}
                </tbody>
                <tfoot>
                  <tr style={{ backgroundColor: '#f1f5f9', borderTop: '2px solid #ccc' }}>
                    <td colSpan={2} style={{ padding: '1rem 0.5rem', fontWeight: 'bold', textAlign: 'right', color: '#1e293b' }}>Observed assessment:</td>
                    {certificates.map(([label, certificate]) => <td key={label} style={{ padding: '1rem 0.5rem', textAlign: 'center', fontWeight: 'bold', color: certificate.decision === 'OBSERVED TOLERANCE SATISFIED' ? '#16a34a' : '#dc2626' }}>
                      {observedDecision(certificate.decision)}
                    </td>)}
                  </tr>
                </tfoot>
              </table>
            </div>
          </div>
        )}

        {analysis.comparison?.equivalence?.error && analysis.comparison.equivalence.error !== 'statistical_equivalence' && <p className="error" role="status">Domain evaluation unavailable: {analysis.comparison.equivalence.error}</p>}
        {certificates.length === 0 && !analysis.comparison?.equivalence?.error && <p role="status">This report has no domain certificates. Run a new comparison to generate them.</p>}
      </> : !summary.message ? <p className="error" role="status">No shape scores were produced: {analysis.reason}</p> : null}

      {!summary.message && certificates.map(([label, certificate]) => <details className="analysis__advanced" key={label}>
        <summary>{certificate.label ?? label}: profiles, coverage and camera sensitivity</summary>
        {Object.entries(certificate.profile_sensitivity ?? {}).map(([profile, assessment]) => <div key={profile}>
          <h4>{profile === 'replication' ? 'Replication profile — maximum' : 'Wider legacy profile — time-weighted P95'}</h4>
          <p>{observedDecision(assessment.decision)}</p>
          <div className="analysis__table-wrap"><table className="jobs"><thead><tr><th>Domain</th><th>Exploratory limit</th><th>Observed deviation</th><th>Time coverage</th></tr></thead><tbody>
            {Object.entries(assessment.domains ?? {}).map(([key, domain]) => <tr key={key}><td>{domain.domain}</td><td>{format(domain.margin)}</td><td>{format(domain.tested_deviation)}</td><td>{Number.isFinite(domain.valid_fraction) ? `${(domain.valid_fraction * 100).toFixed(1)}%` : 'Unavailable'}</td></tr>)}
          </tbody></table></div>
        </div>)}
        <div className="analysis__table-wrap"><table className="jobs"><caption>Complete sample coverage by joint and hand</caption><thead><tr><th>Measurement</th><th>Coverage</th></tr></thead><tbody>
          {Object.entries(certificate.required_joint_coverage ?? {}).map(([name, fraction]) => <tr key={name}><td>{name.replaceAll('_', ' ')}</td><td>{(fraction * 100).toFixed(1)}%</td></tr>)}
          {Object.entries(certificate.hand_coverage ?? {}).map(([name, fraction]) => <tr key={name}><td>{name} hand — all finger points</td><td>{(fraction * 100).toFixed(1)}%</td></tr>)}
        </tbody></table></div>
        {certificate.camera_sensitivity && <><p>{certificate.camera_sensitivity.interpretation}</p><div className="analysis__table-wrap"><table className="jobs"><caption>Deviation ranges across admitted camera fits</caption><thead><tr><th>Domain</th><th>Range</th></tr></thead><tbody>
          {Object.entries(certificate.camera_sensitivity.domain_ranges ?? {}).map(([key, range]) => <tr key={key}><td>{certificate.domains[key]?.domain ?? key}</td><td>{range ? `${format(range[0])} – ${format(range[1])}` : 'Insufficient coverage'}</td></tr>)}
        </tbody></table></div></>}
      </details>)}
      {!summary.message && summary.alignment_sensitivity && <details className="analysis__advanced"><summary>Timing resolution sensitivity</summary><p>{summary.alignment_sensitivity.interpretation}</p><div className="analysis__table-wrap"><table className="jobs"><thead><tr><th>Event offset</th><th>Observed assessment</th></tr></thead><tbody>
        {(summary.alignment_sensitivity.scenarios ?? []).map((scenario) => <tr key={scenario.video_event_offset_s}><td>{format(scenario.video_event_offset_s * 1000)} ms</td><td>{scenario.reason ?? Object.values(scenario.certificates ?? {}).map((certificate) => `${certificate.label ?? 'Assessment'}: ${observedDecision(certificate.decision ?? 'Unavailable')}`).join('; ')}</td></tr>)}
      </tbody></table></div></details>}
      {summary.artifacts?.full_sequence_overlay && <details className="analysis__advanced"><summary>Review the full sequence of body and finger projections</summary><video controls preload="metadata" style={{ width: '100%' }} src={api.analysisFile(job.jobId, summary.artifacts.full_sequence_overlay)} /><a className="link" href={api.analysisFile(job.jobId, summary.artifacts.full_sequence_overlay, true)}>Download full-sequence overlay</a></details>}
      <div className="analysis__downloads">
        {[
          ['report.html', 'Download complete report'],
          ['summary.json', 'Download results'],
          ['manifest.json', 'Download annotations'],
          ...(trajectoriesPlot ? [[trajectoriesPlot, 'Download trajectories plot']] : []),
          ...(anglesPlot ? [[anglesPlot, 'Download elbow angles plot']] : []),
          ...Object.values(summary.artifacts?.traces ?? {}).map((name) => [name, ({ synchronized_traces: 'Download timing traces', phase_normalized_traces: 'Download position traces', action_shape_traces: 'Download action angles', action_alignment: 'Download time alignment', finger_animation_traces: 'Download finger articulation' })[name.replace('.csv', '')] || 'Download traces']),
        ].map(([name, label]) => <a className="link" key={name} href={api.analysisFile(job.jobId, name, true)}>{label}</a>)}
      </div>
    </section>
  )
}

export default function Analysis() {
  const [searchParams, setSearchParams] = useSearchParams()
  const jobId = searchParams.get('job')
  const [files, setFiles] = useState({})
  const [videoUrl, setVideoUrl] = useState(null)
  const [windows, setWindows] = useState(INITIAL_WINDOWS)
  const [calibration, setCalibration] = useState({ start: '0', end: '15' })
  const [action, setAction] = useState('')
  const [pairing, setPairing] = useState(false)
  const [relationship, setRelationship] = useState('unknown')
  const [referenceView, setReferenceView] = useState('automatic')
  const [toleranceProfile, setToleranceProfile] = useState('replication')
  const [mode, setMode] = useState('equivalence')
  const [confirmed, setConfirmed] = useState(false)
  const [separateWindows, setSeparateWindows] = useState({ video: { start: '', end: '' }, suit: { start: '', end: '' }, baseline: { start: '', end: '' } })
  const [focal35mm, setFocal35mm] = useState('')
  const [verifiedTiming, setVerifiedTiming] = useState(false)
  const [timing, setTiming] = useState(INITIAL_TIMING)
  const [readiness, setReadiness] = useState(null)
  const [job, setJob] = useState(null)
  const [uploading, setUploading] = useState(false)
  const [error, setError] = useState(null)
  const [pollError, setPollError] = useState(null)
  const [retry, setRetry] = useState(0)
  const busy = uploading || (job && !['done', 'failed'].includes(job.status))

  useEffect(() => {
    let active = true
    api.analysisReadiness().then((result) => { if (active) setReadiness(result) }).catch((e) => { if (active) setError(e.message) })
    return () => { active = false }
  }, [])

  useEffect(() => {
    return () => { if (videoUrl) URL.revokeObjectURL(videoUrl) }
  }, [videoUrl])

  useEffect(() => {
    if (!jobId) return undefined
    const controller = new AbortController()
    let timer
    async function poll() {
      try {
        const result = await api.analysisStatus(jobId, controller.signal)
        if (controller.signal.aborted) return
        setJob(result)
        setPollError(null)
        if (!['done', 'failed'].includes(result.status)) timer = setTimeout(poll, 1500)
      } catch (e) {
        if (!controller.signal.aborted) setPollError(e.message)
      }
    }
    poll()
    return () => { controller.abort(); clearTimeout(timer) }
  }, [jobId, retry])

  function updateWindow(key, field, value) {
    setWindows((current) => ({ ...current, [key]: { ...current[key], [field]: value } }))
  }
  function selectFile(key, file) {
    setFiles((current) => ({ ...current, [key]: file }))
    if (key === 'video') {
      setVideoUrl(file ? URL.createObjectURL(file) : null)
    }
    if (key === (mode === 'equivalence' ? 'suit' : 'video')) {
      if (file && (!action || action === 'Action comparison' || action === 'After')) {
        const base = file.name.replace(/\.[^/.]+$/, '').replace(/[_.-]/g, ' ').trim()
        if (base) setAction(base.charAt(0).toUpperCase() + base.slice(1))
      }
    }
    setError(null)
  }
  function updateTiming(key, field, value) {
    setTiming((current) => ({ ...current, [key]: { ...current[key], [field]: value } }))
  }
  async function submit(event) {
    event.preventDefault()
    setError(null)
    try {
      let options, upload
      if (mode === 'separate') {
        options = buildSeparateOptions({ files, action, confirmed, windows: separateWindows, focal35mm })
        upload = Object.fromEntries(['suit', 'video', 'oblique', 'baseline_front', 'baseline_side'].filter((key) => files[key]).map((key) => [key, files[key]]))
      } else if (mode === 'equivalence') {
        options = buildEquivalenceOptions({ files, action, confirmed, focal35mm })
        upload = Object.fromEntries(['suit', 'video', 'oblique', 'noise_front', 'noise_oblique'].filter((key) => files[key]).map((key) => [key, files[key]]))
      } else {
        options = buildAnalysisOptions({ files, action, pairing, relationship, referenceView, toleranceProfile, windows, calibration, verifiedTiming, timing, focal35mm })
        upload = { suit: files.suit, video: files.video }
      }
      setUploading(true)
      const created = await api.createAnalysis(upload, options)
      setJob(created)
      setSearchParams({ job: created.jobId })
    } catch (e) { setError(e.message) } finally { setUploading(false) }
  }

  return (
    <section className="analysis">
      <header className="page-masthead"><p>04 / Analysis</p><h1>Compare the<br />movement.</h1><span>Understand the motion.<br />Check the evidence.</span></header>
      <div className="analysis__body">
        <div className="analysis__intro"><h2>From recording to evidence.</h2><p>Test whether the suit agrees with a two-phone video of the same take, joint by joint, or compare one video with an FBX for movement similarity.</p></div>
        {readiness && !readiness.ready && <p className="error" role="alert">{readiness.message}</p>}
        <div className="analysis__modes" role="radiogroup" aria-label="Analysis type">
          {[['equivalence', 'Statistical equivalence', 'Two videos + one FBX of the same take'], ['separate', '3D movement similarity', 'Two videos + one FBX of a separate performance'], ['comparison', 'Movement comparison', 'One video + one FBX']].map(([value, title, detail]) => <label key={value} className={`analysis__mode${mode === value ? ' analysis__mode--active' : ''}`}>
            <input type="radio" name="analysis-mode" value={value} checked={mode === value} disabled={!!busy} onChange={() => { setMode(value); setConfirmed(false); setError(null) }} />
            <strong>{title}</strong><span>{detail}</span>
          </label>)}
        </div>
        <form onSubmit={submit}>
          {mode === 'separate' ? <fieldset disabled={!!busy} className="analysis__form"><legend className="analysis__eyebrow">01 · Upload two performances</legend>
            <p className="hint">Film performance A with two phones (front and side) and record a separate performance B of the same sign with the suit. Each is analysed on its own; the movements are then matched by progress through the sign. Hold still for about a second before each sign.</p>
            <label className="field">Sign name<input value={action} onChange={(e) => setAction(e.target.value)} maxLength={120} placeholder="For example: Hi" /></label>
            <div className="analysis__uploads">{[...SEPARATE_SOURCES, ...BASELINE_SOURCES].map((source, index) => <div className="analysis__upload" key={source.key}>
              <span className="analysis__number">0{index + 1}</span><h3>{source.title}</h3><p className="hint">{source.hint}</p>
              <label className="field">Select the {source.label}<input type="file" accept={source.accept} onChange={(e) => selectFile(source.key, e.target.files?.[0] ?? null)} /></label>
              {files[source.key] && <p className="analysis__filename">{files[source.key].name} · {(files[source.key].size / 1024 / 1024).toFixed(1)} MB</p>}
            </div>)}</div>
            <details className="analysis__advanced"><summary>Optional: trim each performance and focal length</summary>
              {[['video', 'Video performance (front-video seconds)'], ['suit', 'Suit FBX (seconds)'], ['baseline', 'Repetition (its front-video seconds)']].map(([key, title]) => <div className="analysis__times" key={key}>
                <label className="field">{title} — start<input type="number" min="0" step="0.01" value={separateWindows[key].start} onChange={(e) => setSeparateWindows((current) => ({ ...current, [key]: { ...current[key], start: e.target.value } }))} placeholder="Automatic" /></label>
                <label className="field">end<input type="number" min="0" step="0.01" value={separateWindows[key].end} onChange={(e) => setSeparateWindows((current) => ({ ...current, [key]: { ...current[key], end: e.target.value } }))} placeholder="Automatic" /></label>
              </div>)}
              <label className="field">Phone focal length, 35 mm-equivalent<input type="number" min="8" max="300" step="0.1" value={focal35mm} onChange={(e) => setFocal35mm(e.target.value)} placeholder="Read from the video when available" /></label>
            </details>
            <label className="analysis__check"><input type="checkbox" checked={confirmed} onChange={(e) => setConfirmed(e.target.checked)} /><span>The two videos show the same performance. The FBX shows a separate performance of the same sign.</span></label>
            <p className="hint">Exploratory: this measures how similar two performances are, including the signer's own variation. It is not suit accuracy (use Statistical equivalence for that) and not sign comprehension.</p>
            {error && <p className="error" role="alert">{error}</p>}
            <div className="analysis__submit"><button className="button" type="submit" disabled={readiness && !readiness.ready}>{uploading ? 'Uploading recordings…' : 'Run 3D movement similarity'}</button><p className="hint">New videos take about an hour (keypoints and elbow points); videos analysed before are reused.</p></div>
          </fieldset> : mode === 'equivalence' ? <fieldset disabled={!!busy} className="analysis__form"><legend className="analysis__eyebrow">01 · Upload one take</legend>
            <p className="hint">Upload the suit FBX and the two phone videos of the same performance. The videos and the FBX do not need to start together; they are synchronised automatically. Hold still for about a second before and after the sign: those frames measure the video’s own noise.</p>
            <label className="field">Sign name<input value={action} onChange={(e) => setAction(e.target.value)} maxLength={120} placeholder="For example: After — take 01" /></label>
            <div className="analysis__uploads">{TAKE_SOURCES.map((source, index) => <div className="analysis__upload" key={source.key}>
              <span className="analysis__number">0{index + 1}</span><h3>{source.title}</h3><p className="hint">{source.hint}</p>
              <label className="field">Select the {source.label}<input type="file" accept={source.accept} onChange={(e) => selectFile(source.key, e.target.files?.[0] ?? null)} /></label>
              {files[source.key] && <p className="analysis__filename">{files[source.key].name} · {(files[source.key].size / 1024 / 1024).toFixed(1)} MB</p>}
            </div>)}</div>
            <details className="analysis__advanced"><summary>Optional: focal length and noise recording</summary>
              <label className="field">Phone focal length, 35 mm-equivalent<input type="number" min="8" max="300" step="0.1" value={focal35mm} onChange={(e) => setFocal35mm(e.target.value)} placeholder="Default 28 mm (typical phone video); refined from the videos" /></label>
              <p className="hint">A noise recording uses the same two unmoved phones: hold still about 10 s, then move slowly. Upload both or neither.</p>
              <div className="analysis__uploads">{EQUIVALENCE_SOURCES.filter((source) => !source.required).map((source) => <div className="analysis__upload" key={source.key}>
                <h3>{source.title}</h3><p className="hint">{source.hint}</p>
                <label className="field">Select {source.title.toLowerCase()}<input type="file" accept={source.accept} onChange={(e) => selectFile(source.key, e.target.files?.[0] ?? null)} /></label>
                {files[source.key] && <p className="analysis__filename">{files[source.key].name} · {(files[source.key].size / 1024 / 1024).toFixed(1)} MB</p>}
              </div>)}</div>
            </details>
            <label className="analysis__check"><input type="checkbox" checked={confirmed} onChange={(e) => setConfirmed(e.target.checked)} /><span>Both videos and the FBX are the same performance, recorded at the same time, and the videos show the real person.</span></label>
            <p className="hint">The result applies to this recording only: agreement with the two-phone video for this take, not general suit accuracy.</p>
            {error && <p className="error" role="alert">{error}</p>}
            <div className="analysis__submit"><button className="button" type="submit" disabled={readiness && !readiness.ready}>{uploading ? 'Uploading recordings…' : 'Run equivalence analysis'}</button><p className="hint">Processing takes several minutes: the videos are tracked six times each before testing.</p></div>
          </fieldset> : <fieldset disabled={!!busy} className="analysis__form"><legend className="analysis__eyebrow">01 · Select the sources</legend>
            <label className="field">Comparison name<input value={action} onChange={(e) => setAction(e.target.value)} maxLength={120} placeholder="For example: ACTION — take 01" /></label>
            <label className="field">How were these recordings made?<select value={relationship} onChange={(e) => { setRelationship(e.target.value); setPairing(false); setVerifiedTiming(false) }}><option value="unknown">I’m not sure — movement similarity only</option><option value="separate_repetitions">Separate repetitions of the same action — movement similarity</option><option value="same_performance">One simultaneous performance — agreement comparison</option></select></label>
            <label className="field">Reference video camera view<select value={referenceView} onChange={(e) => setReferenceView(e.target.value)}><option value="automatic">Automatic — estimate camera orientation</option><option value="front">Front view — performer faces the camera</option></select></label>
            <label className="field">Tolerance standard<select value={toleranceProfile} onChange={(e) => setToleranceProfile(e.target.value)}><option value="intelligibility">Wider legacy profile — exploratory P95</option><option value="replication">Replication profile — exploratory maximum</option></select></label>
            <p className="hint">For a front-facing video, choose Front view. The FBX may face any direction in its viewer; comparison uses the anatomical shoulders to align its projection.</p>
            {relationship !== 'same_performance' && <p className="analysis__notice">Separate repetitions can differ in hand paths, speed, and body position even with perfect capture. These uploads cannot establish which capture method is more accurate. For that, each FBX needs a video of its exact performance.</p>}
            <div className="analysis__uploads">{SOURCES.map((source, index) => <div className="analysis__upload" key={source.key}>
              <span className="analysis__number">0{index + 1}</span><h3>{source.title}</h3><p className="hint">{source.hint}</p>
              <label className="field">Select {source.title.toLowerCase()}<input type="file" accept={source.accept} onChange={(e) => selectFile(source.key, e.target.files?.[0] ?? null)} /></label>
              {files[source.key] && <p className="analysis__filename">{files[source.key].name} · {(files[source.key].size / 1024 / 1024).toFixed(1)} MB</p>}
              <div className="analysis__times"><label className="field">Action start (s)<input type="number" min="0" step="0.001" value={windows[source.key].start} onChange={(e) => updateWindow(source.key, 'start', e.target.value)} placeholder="Full clip" /></label><label className="field">Action end (s)<input type="number" min="0" step="0.001" value={windows[source.key].end} onChange={(e) => updateWindow(source.key, 'end', e.target.value)} placeholder="Full clip" /></label></div>
            </div>)}</div>
            <p className="hint">Leave both timestamps blank to compare the full clip, or trim each source to the same action. The video may be at most two minutes long.</p>
            {videoUrl && <div className="analysis__preview"><video controls src={videoUrl} preload="metadata" aria-label="Reference video preview" /><p className="hint">Preview the video to choose its action boundaries and a stable neutral calibration interval.</p></div>}
            <details className="analysis__advanced"><summary>Calibration and verified timing</summary>
              <h3>Neutral calibration interval</h3><p className="hint">A stable torso interval as a percentage of the selected action. The initial 0–15% is a starting point; review it against your recording.</p>
              <div className="analysis__times"><label className="field">Start (%)<input type="number" min="0" max="100" step="0.1" value={calibration.start} onChange={(e) => setCalibration((c) => ({ ...c, start: e.target.value }))} /></label><label className="field">End (%)<input type="number" min="0" max="100" step="0.1" value={calibration.end} onChange={(e) => setCalibration((c) => ({ ...c, end: e.target.value }))} /></label></div>
              <label className="analysis__check"><input type="checkbox" disabled={relationship !== 'same_performance'} checked={verifiedTiming} onChange={(e) => setVerifiedTiming(e.target.checked)} /><span>I have verified the source clocks and matching synchronization events.</span></label>
              <p className="hint">Synchronization requires one simultaneous performance. Leave this unchecked if recording speed is unknown; shape scores remain available.</p>
              {verifiedTiming && ['suit'].map((key) => <div className="analysis__timing" key={key}><h3>MotionCapture FBX synchronization</h3>
                <label className="field">Matching event description<input value={timing[key].description} onChange={(e) => updateTiming(key, 'description', e.target.value)} placeholder="For example: first visible movement" /></label>
                <div className="analysis__times"><label className="field">Event in video (s)<input type="number" min="0" step="0.001" value={timing[key].video} onChange={(e) => updateTiming(key, 'video', e.target.value)} /></label><label className="field">Event in FBX (s)<input type="number" min="0" step="0.001" value={timing[key].fbx} onChange={(e) => updateTiming(key, 'fbx', e.target.value)} /></label></div>
                <label className="field">How were the clocks verified?<input value={timing[key].evidence} onChange={(e) => updateTiming(key, 'evidence', e.target.value)} /></label>
                <label className="field">Video seconds per FBX second<input type="number" min="0.001" step="0.001" value={timing[key].rate} onChange={(e) => updateTiming(key, 'rate', e.target.value)} /></label>
                {Number(timing[key].rate) !== 1 && <label className="field">Evidence for the playback-rate change<input value={timing[key].rateEvidence} onChange={(e) => updateTiming(key, 'rateEvidence', e.target.value)} /></label>}
              </div>)}
            </details>
            <label className="analysis__check"><input type="checkbox" checked={pairing} onChange={(e) => setPairing(e.target.checked)} /><span>I confirm the recording relationship selected above. The video shows the real person performing the action and is not rendered from either FBX.</span></label>
            {error && <p className="error" role="alert">{error}</p>}
            <div className="analysis__submit"><button className="button" type="submit" disabled={readiness && !readiness.ready}>{uploading ? 'Uploading recordings…' : 'Run comparison'}</button><p className="hint">Files and results are stored on this backend. Processing may take a few minutes.</p></div>
          </fieldset>}
        </form>
        {jobId && <div className="analysis__progress" role="status" aria-live="polite">
          {pollError ? <><p className="error">Could not refresh the analysis: {pollError}</p><button className="button button--ghost" onClick={() => setRetry((r) => r + 1)}>Retry status</button></> : !job ? <p>Loading your comparison…</p> : job.status === 'failed' ? <p className="error">{job.error}</p> : job.status !== 'done' ? <><progress aria-label="Analysis in progress" /><p>{STAGES[job.status] ?? 'Processing your comparison…'}</p><p className="hint">You can return to this page using its current URL.</p></> : null}
        </div>}
        {job?.status === 'done' && <Result key={job.jobId} job={job} />}
      </div>
    </section>
  )
}
