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

test('single-take results show the problems, the overall similarity score and each measure', async () => {
  const server = await createServer({ server: { middlewareMode: true, watch: null, hmr: false, ws: false }, appType: 'custom' })
  try {
    const { Result } = await server.ssrLoadModule('/src/pages/Analysis.jsx')
    const item = (score, decision, extra = {}) => ({ score, range: [score - 5, Math.min(100, score + 5)], decision, ...extra })
    const summary = {
      performance_id: 'Two', comparison_kind: 'single_take_equivalence', status: 'partial',
      problems: ['right wrist deviation: not measurable (90% reconstructed, 95% needed)'],
      single_take: { decision: 'PARTIALLY EQUIVALENT' },
      similarity: {
        overall: { score: 80.4, range: [77, 84], partial: true, missing: ['right_wrist_deviation'],
          parts: { arms_trunk: { score: 84.7, range: [82, 90] }, handshape: { score: 76.1, range: [72, 79] } } },
        groups: {
          arms_trunk: { items: { trunk_twist: item(95, 'EQUIVALENT', { pck: 100 }), right_elbow_flexion: item(87, 'EQUIVALENT', { pck: 94.6 }), right_wrist_deviation: { score: null, decision: 'NOT MEASURABLE', reason: 'not measurable' } } },
          handshape: { items: { thumb_flexion: item(36, 'NOT EQUIVALENT') } },
          timing: { score: 84.2, range: [70, 99] },
        },
        pck: { mean: 88.8, measured: 8, total: 9 },
      },
      artifacts: { single_take_report: 'single_take_report.json' },
    }
    const html = renderToStaticMarkup(createElement(Result, { job: { jobId: 'job', summary } }))
    assert.match(html, /Similarity score/)
    assert.match(html, /<strong>80%<\/strong>/)
    assert.match(html, /Upper body.*<strong>85%<\/strong>/s)
    assert.match(html, /Fingers.*<strong>76%<\/strong>/s)
    assert.match(html, /Timing.*<strong>84%<\/strong>/s)
    assert.match(html, /not measured: right wrist deviation/)
    assert.match(html, /right wrist deviation: not measurable \(90% reconstructed/)
    assert.match(html, /thumb flexion/)
    assert.match(html, /Within margin/)
    assert.match(html, /89% of the sign within margin \(PCK\)/)
    assert.match(html, /right elbow flexion.*?<td>95%<\/td>/s)  // PCK cell
    assert.doesNotMatch(html, /PARTIALLY EQUIVALENT/)  // no decision badge
    assert.match(html, /single_take_report\.json/)

    const refused = renderToStaticMarkup(createElement(Result, { job: { jobId: 'job', summary: {
      performance_id: 'Hello', comparison_kind: 'single_take_equivalence', status: 'refused', reason: 'No still hold',
      problems: ['No still hold of at least 0.4 s before the sign in the FBX.', 'HiFront.mp4: 30 fps; the protocol asks for 60 fps.'], artifacts: {},
    } } }))
    assert.match(refused, /Could not analyse this take/)
    assert.match(refused, /No still hold of at least 0.4 s/)
    assert.match(refused, /30 fps/)
    assert.doesNotMatch(refused, /Similarity score/)
  } finally {
    await server.close()
  }
})

test('separate-performance results show the score or range, categories, sensitivity and a review state', async () => {
  const server = await createServer({ server: { middlewareMode: true, watch: null, hmr: false, ws: false }, appType: 'custom' })
  try {
    const { Result } = await server.ssrLoadModule('/src/pages/Analysis.jsx')
    const category = (earned, missing = 0) => ({ earned, missing, range: [earned, earned + missing], points: 25, contributions: { right_wrist: earned } })
    const partial = { total: null, range: [63, 83], status: 'partial', multiplier: 1, reference: { paths: 0.25, posture: 15, palm: 15, handshape: 20 },
      categories: { paths: category(20), posture: category(22), palm: category(21), handshape: category(0, 20) } }
    const summary = {
      performance_id: 'A very long sign name that still has to fit on a small screen', comparison_kind: 'separate_take_3d', status: 'ok',
      score: partial, profiles: [{ ...partial, multiplier: 0.75 }, partial, { ...partial, multiplier: 1.25, range: [70, 88] }],
      items: { paths: { right_wrist: { rms: 0.12, unit: 'shoulder widths', coverage: 0.97, noise_rms: 0.02 } }, handshape: { right_thumb_flexion: { rms: null, unit: 'deg', coverage: 0, reason: 'HaMeR is not installed here' } } },
      windows: { video: { duration_s: 3.2, movements: 2, holds: 1 }, suit: { duration_s: 2.9, movements: 2, holds: 1 } },
      baseline: { baseline: { total: 81.2 } }, warnings: ['top of shoulder'], label: 'Exploratory 3D movement similarity.',
      sign_parameters: { score: { total: 84.4, range: [84.4, 84.4], status: 'complete', categories: { handshape: category(20), location: category(23), orientation: category(19), movement: { applicable: false, points: 25 } } },
        items: { location: { right_hand: { value: 0.08, unit: 'arm lengths' } }, movement: { right_size: { value: 0.12, unit: 'share of the larger' } } }, notes: [], movement_applicable: false },
      artifacts: { summary: 'summary.json', phases_csv: 'separate_take_phases.csv', figure: 'separate_take_movement.png' },
    }
    const html = renderToStaticMarkup(createElement(Result, { job: { jobId: 'job', summary } }))
    assert.match(html, /3D movement similarity/)
    assert.match(html, /63\.0–83\.0 \/ 100/)
    assert.match(html, /81\.2 \/ 100/)  // repetition baseline
    assert.match(html, /Palm orientation/)
    assert.match(html, /HaMeR is not installed here/)
    assert.match(html, /Same sign\?/)
    assert.match(html, /84\.4 \/ 100/)
    assert.match(html, /Orientation/)
    assert.match(html, /12%/)  // movement size as a share
    assert.match(html, /Not applicable/)
    assert.match(html, /holds still in its main part/)
    assert.match(html, /Frame-by-frame similarity/)
    assert.match(html, /×1\.25/)
    assert.match(html, /separate_take_phases\.csv/)
    assert.doesNotMatch(html, /EQUIVALENT/)  // no pass/fail badges

    const review = renderToStaticMarkup(createElement(Result, { job: { jobId: 'job', summary: {
      performance_id: 'Hi', comparison_kind: 'separate_take_3d', status: 'review', score: null, reason: 'Fewer than 50 confident keypoints', artifacts: {},
    } } }))
    assert.match(review, /Review the inputs/)
    assert.match(review, /Fewer than 50 confident keypoints/)
  } finally {
    await server.close()
  }
})
