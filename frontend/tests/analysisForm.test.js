import test from 'node:test'
import assert from 'node:assert/strict'
import { buildAnalysisOptions, buildEquivalenceOptions, buildSeparateOptions } from '../src/analysisForm.js'

function input() {
  return {
    files: { suit: { name: 'capture.fbx', size: 200 }, non_suit: { name: 'old.FBX', size: 200 }, video: { name: 'action.mp4', size: 300 } },
    action: ' Wave ', pairing: true, relationship: 'same_performance',
    windows: Object.fromEntries(['suit', 'non_suit', 'video'].map((key) => [key, { start: '', end: '' }])),
    calibration: { start: '0', end: '15' }, verifiedTiming: false, timing: {},
  }
}

test('full clip comparison leaves source clocks unverified and calibration provisional', () => {
  const result = buildAnalysisOptions(input())
  assert.deepEqual(result, { action: 'Wave', pairing_confirmed: true, recording_relationship: 'same_performance', reference_view: 'automatic', tolerance_profile: 'replication', windows: {}, calibration_phase: [0, 0.15], synchronization: {} })
})

test('separate repetitions preserve their relationship and cannot claim synchronized accuracy', () => {
  const values = input()
  values.relationship = 'separate_repetitions'
  assert.equal(buildAnalysisOptions(values).recording_relationship, 'separate_repetitions')
  values.verifiedTiming = true
  assert.throws(() => buildAnalysisOptions(values), /exact same performance/)
  delete values.relationship
  values.verifiedTiming = false
  assert.equal(buildAnalysisOptions(values).recording_relationship, 'unknown')
})

test('uploads, pairing, partial windows and invalid calibration are rejected', () => {
  for (const change of [
    (i) => { i.files.suit = null },
    (i) => { i.files.video.name = 'data.csv' },
    (i) => { i.files.video.size = 251 * 1024 * 1024 },
    (i) => { i.pairing = false },
    (i) => { i.windows.video.start = '2' },
    (i) => { i.windows.suit = { start: '3', end: '2' } },
    (i) => { i.calibration.end = '101' },
  ]) {
    const values = input(); change(values)
    assert.throws(() => buildAnalysisOptions(values))
  }
})

test('documented event offsets and playback rate reach the analysis unchanged', () => {
  const values = input()
  values.windows.video = { start: '0.63', end: '5.38' }
  values.verifiedTiming = true
  values.timing = Object.fromEntries(['suit', 'non_suit'].map((key) => [key, {
    video: '1', fbx: '0.5', rate: '2', description: 'First movement', evidence: 'Capture metadata', rateEvidence: 'Video exported at half speed',
  }]))
  const result = buildAnalysisOptions(values)
  assert.deepEqual(result.windows.video, [0.63, 5.38])
  assert.equal(result.synchronization.suit.event.fbx_seconds, 0.5)
  assert.equal(result.synchronization.suit.video_seconds_per_fbx_second, 2)
  values.timing.suit.rateEvidence = ''
  assert.throws(() => buildAnalysisOptions(values), /documented/)
})

test('declared frontal reference is passed to backend and invalid views are rejected', () => {
  const values = input()
  values.referenceView = 'front'
  assert.equal(buildAnalysisOptions(values).reference_view, 'front')
  values.referenceView = 'sideways'
  assert.throws(() => buildAnalysisOptions(values), /camera view/)
})

test('tolerance standard is passed to backend and invalid standards are rejected', () => {
  const values = input()
  values.toleranceProfile = 'replication'
  assert.equal(buildAnalysisOptions(values).tolerance_profile, 'replication')
  values.toleranceProfile = 'loose'
  assert.throws(() => buildAnalysisOptions(values), /tolerance standard/)
})

test('statistical equivalence needs the oblique view, same performance and paired noise videos', () => {
  const values = { ...input(), toleranceProfile: 'statistical_equivalence' }
  assert.throws(() => buildAnalysisOptions(values), /side video/)
  values.files = { ...values.files, oblique: { name: 'side.MOV', size: 300 } }
  assert.equal(buildAnalysisOptions(values).tolerance_profile, 'statistical_equivalence')
  assert.equal('focal_35mm' in buildAnalysisOptions(values), false)
  assert.equal(buildAnalysisOptions({ ...values, focal35mm: '26' }).focal_35mm, 26)
  assert.throws(() => buildAnalysisOptions({ ...values, focal35mm: '4' }), /focal length/)
  assert.throws(() => buildAnalysisOptions({ ...values, files: { ...values.files, noise_front: { name: 'n.mp4', size: 5 } } }), /both the front and the oblique/)
  assert.throws(() => buildAnalysisOptions({ ...values, relationship: 'separate_repetitions' }), /exact same performance/)
})

function take() {
  return {
    files: { suit: { name: 'After_mixamo.fbx', size: 200 }, video: { name: 'After-Front.mp4', size: 300 }, oblique: { name: 'After-Side.MOV', size: 300 } },
    action: ' After ', confirmed: true,
  }
}

test('two videos and one FBX build a same-performance statistical equivalence request', () => {
  assert.deepEqual(buildEquivalenceOptions(take()), {
    action: 'After', pairing_confirmed: true, recording_relationship: 'same_performance', reference_view: 'front',
    tolerance_profile: 'statistical_equivalence', windows: {}, calibration_phase: [0, 0.15], synchronization: {},
  })
  assert.equal(buildEquivalenceOptions({ ...take(), focal35mm: '26' }).focal_35mm, 26)
})

test('the equivalence upload needs all three files, the confirmation and paired noise videos', () => {
  for (const [change, message] of [
    [(t) => { delete t.files.suit }, /suit FBX/],
    [(t) => { delete t.files.video }, /front video/],
    [(t) => { delete t.files.oblique }, /side video/],
    [(t) => { t.files.oblique = { name: 'side.csv', size: 3 } }, /Side video/],
    [(t) => { t.files.video.size = 251 * 1024 * 1024 }, /Front video/],
    [(t) => { t.confirmed = false }, /same performance/],
    [(t) => { t.files.noise_front = { name: 'n.mp4', size: 5 } }, /both the front and the side/],
    [(t) => { t.focal35mm = '4' }, /focal length/],
  ]) {
    const values = take(); change(values)
    assert.throws(() => buildEquivalenceOptions(values), message)
  }
})

function separateInput() {
  return {
    files: { video: { name: 'front.mp4', size: 300 }, oblique: { name: 'side.mov', size: 300 }, suit: { name: 'hi.fbx', size: 200 } },
    action: ' Hi ', confirmed: true,
    windows: { video: { start: '', end: '' }, suit: { start: '1', end: '4.5' }, baseline: { start: '', end: '' } },
  }
}

test('3D movement similarity builds a separate-performance request with independent windows', () => {
  assert.deepEqual(buildSeparateOptions(separateInput()), {
    action: 'Hi', pairing_confirmed: true, recording_relationship: 'separate_repetitions', analysis_mode: 'separate_take_3d',
    reference_view: 'front', tolerance_profile: 'replication', windows: { suit: [1, 4.5] }, calibration_phase: [0, 0.15], synchronization: {},
  })
})

test('3D movement similarity needs both videos, the FBX, the confirmation and a complete repetition pair', () => {
  const missing = separateInput(); delete missing.files.oblique
  assert.throws(() => buildSeparateOptions(missing), /side video/)
  assert.throws(() => buildSeparateOptions({ ...separateInput(), confirmed: false }), /separate performance/)
  const half = separateInput(); half.files.baseline_front = { name: 'again.mp4', size: 10 }
  assert.throws(() => buildSeparateOptions(half), /both its front and its side/)
  const window = separateInput(); window.windows.video = { start: '3', end: '' }
  assert.throws(() => buildSeparateOptions(window), /Video window/)
  const orphan = separateInput(); orphan.windows.baseline = { start: '1', end: '2' }
  assert.throws(() => buildSeparateOptions(orphan), /Repetition window/)
  const full = separateInput(); full.files.baseline_front = { name: 'a.mp4', size: 10 }; full.files.baseline_side = { name: 'b.mp4', size: 10 }
  assert.equal(buildSeparateOptions(full).analysis_mode, 'separate_take_3d')
})
