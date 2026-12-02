import assert from 'node:assert/strict'
import test from 'node:test'
import { createElement } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { createServer } from 'vite'

test('analysis results render single, dual, missing-data, and historical certificates', async () => {
  const server = await createServer({ server: { middlewareMode: true, watch: null, hmr: false, ws: false }, appType: 'custom' })
  try {
    const { Result } = await server.ssrLoadModule('/src/pages/Analysis.jsx')
    const domain = { domain: 'Handshape', status: 'INCONCLUSIVE', margin: .1, max_deviation: null }
    const certificate = { label: 'MotionCaptureFBX', decision: 'INCONCLUSIVE', domains: { handshape: domain } }
    const render = (equivalence, overrides = {}) => renderToStaticMarkup(createElement(Result, { job: {
      jobId: 'test', summary: { performance_id: 'Test', comparison_kind: 'movement_similarity', qc: { issues: [] }, artifacts: { traces: {} },
        analyses: { phase_normalized: { status: 'descriptive', comparison: { equivalence } } }, ...overrides,
      },
    } }))
    assert.match(render({ suit: certificate }), /INCONCLUSIVE/)
    const historical = render({ suit: { ...certificate, decision: 'EQUIVALENT' } })
    assert.match(historical, /Historical report/)
    assert.match(historical, /Observed tolerance satisfied/)
    assert.match(historical, /Statistical equivalence not established/)
    const current = render({ suit: { ...certificate, profile_sensitivity: { replication: certificate, intelligibility: certificate }, required_joint_coverage: { left_index: 0 }, hand_coverage: { left: 0, right: 1 }, camera_sensitivity: { interpretation: 'Not confidence intervals', domain_ranges: { handshape: null } } } }, { assessment_kind: 'observed_tolerance', alignment_sensitivity: { interpretation: 'Resolution only', scenarios: [] }, artifacts: { traces: {}, full_sequence_overlay: 'full_sequence_overlay.mp4' } })
    assert.doesNotMatch(current, /Historical report/)
    assert.match(current, /Timing resolution sensitivity/)
    assert.match(current, /Wider legacy profile/)
    assert.match(current, /Complete sample coverage/)
    assert.match(current, /Insufficient coverage/)
    assert.match(current, /full_sequence_overlay.mp4/)

    assert.match(render({ suit: certificate, non_suit: { ...certificate, label: 'oldFBX' } }), /oldFBX/)
    const synchronized = render(undefined, { primary_analysis: 'synchronized', analyses: {
      phase_normalized: { status: 'indeterminate' },
      synchronized: { status: 'descriptive', reference_view: 'front', comparison: { equivalence: { suit: certificate } } },
    } })
    assert.match(synchronized, /Declared or estimated synchronized timing/)
    assert.match(synchronized, /Front view/)
    assert.match(synchronized, /INCONCLUSIVE/)
    assert.match(render(undefined), /no domain certificates/)
    assert.match(render({ error: 'Missing landmarks' }), /Domain evaluation unavailable: Missing landmarks/)
    assert.match(render({ suit: { ...certificate, domains: { handshape: { ...domain, max_deviation: undefined } } } }), /INCONCLUSIVE/)

    // Trajectory and elbow angles graphs rendering
    const withGraphs = render(undefined, {
      artifacts: {
        trajectories_plot: 'synchronized_trajectories.png',
        angles_plot: 'synchronized_angles.png',
      },
    })
    assert.match(withGraphs, /FIGURE 4\.5/)
    assert.match(withGraphs, /FIGURE 4\.6/)
    assert.match(withGraphs, /synchronized_trajectories\.png/)
    assert.match(withGraphs, /synchronized_angles\.png/)
  } finally {
    await server.close()
  }
})

test('single-take equivalence results show every verdict, the claim and its scope', async () => {
  const server = await createServer({ server: { middlewareMode: true, watch: null, hmr: false, ws: false }, appType: 'custom' })
  try {
    const { Result } = await server.ssrLoadModule('/src/pages/Analysis.jsx')
    const angle = (decision) => ({ decision, margin_deg: 5, mean_difference_deg: 0.4, mean_ci_deg: [-1.2, 2.0], mean_decision: 'EQUIVALENT', rms_deg: 2.1, rms_ci_deg: [1.0, 3.6], rms_decision: decision, curve_decision: 'INCONCLUSIVE', max_band_abs_deg: 18.2, replicate_check: { pass: true } })
    const render = (decision) => renderToStaticMarkup(createElement(Result, { job: { jobId: 'job', summary: {
      performance_id: 'Father', equivalence_verdict: decision, message: 'Verdict message', message_detail: 'Detail',
      single_take: { decision, primary_claim: 'rms', scope: 'Conditional on this performance only.', angles: { left_elbow_flexion: angle(decision), right_elbow_flexion: angle(decision) }, noise_model: { source: 'max(still frames, replicate spread)' }, diagnostics: { baseline_angle_deg: 36.1, reprojection_rms_px: 2.3 } },
      artifacts: { single_take_plot: 'single_take_equivalence.png', single_take_report: 'single_take_report.json', figures: ['single_take_equivalence.png'] },
    } } }))
    for (const decision of ['EQUIVALENT', 'NOT EQUIVALENT', 'INCONCLUSIVE']) assert.match(render(decision), new RegExp(decision))
    const html = render('INCONCLUSIVE')
    assert.match(html, /RMS difference/)
    assert.match(html, /Conditional on this performance only/)
    assert.match(html, /single_take_equivalence\.png/)
    assert.match(html, /single_take_report\.json/)
    assert.match(html, /left elbow flexion/)
    assert.doesNotMatch(html, /fTOST|PROVEN/)
  } finally {
    await server.close()
  }
})

test('the exploratory secondary analysis is labelled as such and never replaces the verdict', async () => {
  const server = await createServer({ server: { middlewareMode: true, watch: null, hmr: false, ws: false }, appType: 'custom' })
  try {
    const { Result } = await server.ssrLoadModule('/src/pages/Analysis.jsx')
    const angle = { decision: 'INCONCLUSIVE', margin_deg: 15, mean_difference_deg: 0.4, mean_ci_deg: [-1, 2], mean_decision: 'EQUIVALENT', rms_deg: 9, rms_ci_deg: [4, 16], rms_decision: 'INCONCLUSIVE', curve_decision: 'INCONCLUSIVE', max_band_abs_deg: 18, replicate_check: { pass: true } }
    const secondary = (orientation) => ({
      exploratory: true, label: 'Exploratory: provisional margins.', decision: 'EQUIVALENT', confirmed: ['timing'], stopped_at: null,
      claim_margins: { elastic_shape_deg: 15, timing_ms: 100, orientation_deg: 15 },
      timing: { status: 'ok', decision: 'EQUIVALENT', value: 31.7, ci: [4, 41.4], margin: 100, max_shift_ms: 83 },
      angles: { right_elbow_flexion: { elastic_shape: { decision: 'EQUIVALENT', rms_deg: 4.05, rms_ci_deg: [0, 5.8] }, functional_limits: { max_abs_loa_deg: 12.8, fraction_within_margin: 1, simultaneous_within_margin: true } } },
      orientation,
    })
    const render = (extra) => renderToStaticMarkup(createElement(Result, { job: { jobId: 'job', summary: {
      performance_id: 'After', equivalence_verdict: 'INCONCLUSIVE', message: 'INCONCLUSIVE: verdict', message_detail: 'Detail',
      single_take: { decision: 'INCONCLUSIVE', primary_claim: 'rms', scope: 'Conditional.', angles: { right_elbow_flexion: angle }, noise_model: {}, diagnostics: {} },
      artifacts: { single_take_plot: 'single_take_equivalence.png', single_take_report: 'single_take_report.json', secondary_plot: 'single_take_secondary.png' },
      ...extra,
    } } }))
    const html = render({ secondary: secondary({ status: 'ok', measures: {
      left_upper_arm_in_trunk: { decision: 'INCONCLUSIVE', reason: '11% of the sign has no defined frame', masked_fraction: 0.11, offset_estimated: false },
      right_hand_in_trunk: { decision: 'EQUIVALENT', rms_deg: 9.1, rms_ci_deg: [0, 13], margin_deg: 15, offset_deg: 5.1, offset_estimated: true, masked_fraction: 0 },
    } }) })
    assert.match(html, /Exploratory — provisional margins, not pre-registered/)
    assert.match(html, /Secondary decision \(exploratory\): EQUIVALENT/)
    assert.match(html, /never changes the verdict above/)
    assert.match(html, /INCONCLUSIVE — INCONCLUSIVE: verdict/)  // the confirmatory verdict is untouched
    assert.match(html, /weighted RMS shift 31\.700 ms/)
    assert.match(html, /right hand in trunk/)
    assert.match(html, /not estimable \(straight arm at rest\)/)
    assert.match(html, /single_take_secondary\.png/)
    assert.match(render({ secondary: secondary({ status: 'unavailable', reason: 'no MCPs' }) }), /SO\(3\) orientation unavailable: no MCPs/)
    const withFingers = render({ secondary: { ...secondary({ status: 'unavailable', reason: 'no MCPs' }), fingers: {
      status: 'ok', hand: 'right', handshape_decision: 'INCONCLUSIVE',
      tested_on: 'held handshape', held_s: 1.2, measures: { index_flexion: { decision: 'INCONCLUSIVE', rms_deg: 21, rms_ci_deg: [5, 33], margin_deg: 20, offset_deg: 4, offset_estimated: true, masked_fraction: 0.02 } },
    } }, artifacts: { single_take_plot: 'a.png', single_take_report: 'r.json', fingers_plot: 'single_take_fingers.png' } })
    assert.match(withFingers, /Handshape, right \(signing\) hand — exploratory/)
    assert.match(withFingers, /index flexion/)
    assert.match(withFingers, /held handshape \(1\.20 s\)/)
    const withFront = render({ secondary: { ...secondary({ status: 'unavailable', reason: 'x' }), fingers_front: {
      status: 'ok', hand: 'right', handshape_decision: 'EQUIVALENT', tested_on: 'held handshape', held_s: 2.7, scope: 'Front camera only; exploratory.',
      measures: { thumb_opposition: { decision: 'EQUIVALENT', rms_deg: 6, rms_ci_deg: [2, 9], margin_deg: 20, offset_deg: 0, offset_rule: 'none', hold_offset_deg: -1, masked_fraction: 0 } },
    } }, artifacts: { single_take_plot: 'a.png', single_take_report: 'r.json', fingers_front_plot: 'single_take_fingers_front.png' } })
    assert.match(withFront, /Handshape as seen from the front camera, right \(signing\) hand — exploratory/)
    assert.match(withFront, /single_take_fingers_front\.png/)
    const withHamer = render({ secondary: { ...secondary({ status: 'unavailable', reason: 'x' }), fingers_hamer: {
      status: 'ok', hand: 'right', handshape_decision: 'NOT EQUIVALENT', excluded_measures: ['finger_spread'], exclusion_reason: 'not relevant',
      measures: { index_flexion: { decision: 'EQUIVALENT', rms_deg: 3.9, rms_ci_deg: [3.1, 4.6], margin_deg: 20 }, finger_spread: { decision: 'NOT EQUIVALENT', rms_deg: 39, rms_ci_deg: [28, 50], margin_deg: 20, excluded: true } },
    } } })
    assert.match(withHamer, /Handshape against HaMeR \(3D hand model\), right \(signing\) hand: <strong>NOT EQUIVALENT/)
    assert.match(withHamer, /Excluded from the handshape decision: finger spread \(not relevant\)/)
    assert.match(withHamer, /\(excluded\)/)
    assert.match(withFingers, /single_take_fingers\.png/)
    assert.match(render({ secondary: { ...secondary({ status: 'unavailable', reason: 'x' }), fingers: { status: 'unavailable', reason: 'no hand crops' } } }), /Handshape unavailable: no hand crops/)
    assert.doesNotMatch(render({}), /Exploratory secondary analysis/)  // reports from before these methods
    const depth = render({ depth: { descriptive: true, status: 'ok', scope: 'Descriptive: depth.', shoulder_width_cm: 38.2, points: {
      right_wrist: { status: 'ok', rms_cm: 6.42, rms_offset_corrected_cm: 3.11, hold_offset_cm: 5.2, max_abs_cm: 11, measurement_sd_cm: 1.4 },
      left_index_mcp: { status: 'unavailable', reason: 'The point is not triangulated over enough of the sign.' },
    } }, artifacts: { single_take_plot: 'single_take_equivalence.png', single_take_report: 'single_take_report.json', depth_plot: 'single_take_depth.png' } })
    assert.match(depth, /Descriptive — not part of the verdict/)
    assert.match(depth, /right wrist<\/td><td>6\.4<\/td><td>3\.1/)
    assert.match(depth, /left index knuckle/)
    assert.match(depth, /single_take_depth\.png/)
    assert.match(depth, /INCONCLUSIVE — INCONCLUSIVE: verdict/)
    assert.match(render({ depth: { status: 'unavailable', reason: 'no front' } }), /Depth unavailable: no front/)
    assert.doesNotMatch(render({}), /Depth in front of the chest/)  // reports from before depth existed
  } finally {
    await server.close()
  }
})
