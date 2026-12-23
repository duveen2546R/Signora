# Finger (handshape) validation

*2026-12-02. Status: implemented and reported as **exploratory** (provisional 20° margin, not
pre-registered). Never feeds the confirmatory decision.*

## Method (current)

- **Video points:** both hands are cropped from RTMW's hand points and run through rtmlib's RTMPose
  hand model (`rtmpose-m_simcc-hand5`, 256×256, 6 test-time augmentations). This is pose cache v4,
  stored as `fingers.FINGER_JOINTS` after the MCPs.
- **FBX points:** `fbx_motion.finger_points` maps the Mixamo hand bones onto the same 21-point layout.
- **Signing hand:** the wrist that travels further.
- **Measures** (`fingers.py`), all unsigned segment angles:
  - **whole-finger flexion** for each finger (MCP→tip against the metacarpal);
  - **thumb opposition**;
  - **finger spread** (whole index against whole pinky).
- **Held handshape:** tested only where every FBX finger angle moves slower than 20% of its peak speed,
  in runs of 0.2 s or more (`held_frames`, FBX only). It falls back to the whole window, flagged, if
  less than 0.3 s qualifies.
- **Noise-weighted triangulation** (`_hand_on_fbx_clock`): each view is weighted by confidence ÷ its
  measured noise for that point. A point is rejected only if a view misses it by more than 3× that
  view's noise.
- **No finger offset:** the rest-pose hand hangs edge-on or half hidden, so the hold misreads finger
  angles. The hold offset is still reported, descriptively. This was chosen after sign 2 was seen,
  so it is exploratory.
- **Noise-dominated guard:** a measure is INCONCLUSIVE when keypoint noise shifts it by more than half
  the margin in the Monte Carlo, or when its interval is inverted. The bias correction is unreliable
  there, and the guard can only withhold a verdict.
- **Inference:** finger points have their own noise model and random stream, with `conditional_tost`
  and FLoA per measure. `handshape` is the intersection–union of all seven. Tests show finger
  columns never change the confirmatory, timing or orientation results.

## Simulation (`action.fbx`, RMS / upper bound, margin 20°)

| finger-point precision | old summed curls | whole-finger flexion | opposition / spread |
|---|---|---|---|
| ~4 mm (2 px at 3 m) | 38–53° / 49–68° | — | 20 / 16° (old) |
| ~2 mm (1 px at 3 m) | 16–22° / 26–37° | 3–9° / 6–13° | 9 / 3° → upper 13 / 7° |
| ~1 mm | 10–14° / 20–31° | 2–5° / 5–9° | upper 8 / 6° |

At about 2 mm with the new measures:

| injected index error | result |
|---|---|
| 0° | EQUIVALENT (handshape EQUIVALENT) |
| 20° (= margin) | INCONCLUSIVE, RMS 21° (13.5–26°) |
| 30° | NOT EQUIVALENT, RMS 31° (24–36°) |

The noise-dominated guard never triggers here: noise bias is 4°.

## Sign 2 (real footage)

The handshape is tested over the 2.7 s held handshape, with 0% of finger points masked (43–100%
before the weighted triangulation).

| measure | raw RMS over the held handshape | noise bias | decision |
|---|---|---|---|
| thumb flexion | 16° | 35° | INCONCLUSIVE |
| thumb opposition | 16° | 27° | INCONCLUSIVE |
| index flexion | 15° | 24° | INCONCLUSIVE |
| middle flexion | 10° | 17° | INCONCLUSIVE |
| ring flexion | 8° | 26° | INCONCLUSIVE |
| pinky flexion | 18° | 29° | INCONCLUSIVE |
| finger spread | 20° | 17° | INCONCLUSIVE |

The suit and video fingers agree in raw terms (8–20°, all within the 20° margin, and the curves move
together). But the 90° side view's finger noise (55–71 px) shifts these angles by 17–35° on its
own, so the agreement cannot be certified. Before the guard, the bias correction turned that noise
into false NOT EQUIVALENT results.

## To make fingers pass with two phones

1. **Put the side phone at about 45° in front of the signer**, so both views see the palm, not its
   edge. This is the limiting factor.
2. **Make the fingers visible:** bare or light gloves, a light background behind the hands, bright
   light, a fast shutter, and the hands large in frame (1.2–1.5 m, 4K). Aim for finger-point noise
   of about 2 mm or better, which the simulation shows is enough.
3. **Pre-register before the next take:** the finger margin (with a rationale), the held-handshape
   rule, the no-offset rule and the noise guard.

## Front view only (`fingers_front.py`, exploratory)

Chosen because the side view's finger points were unusable (55–71 px) and the front view's were good
(2–4° per angle). That reasoning uses video quality only, but it was decided after sign 2 was seen.
- **Placing the suit's hand:** the suit skeleton goes into the reconstruction by one similarity
  transform over the sign, fitted to the shoulders, elbows, wrists and knuckle centres.
- **Palm pose:** the suit's hand is then posed rigidly so that its palm (wrist and four MCPs) projects
  onto the palm the front camera sees.
- **Comparison:** the seven angles are compared in the image plane, with the front view's own noise in
  the Monte Carlo, the held handshape, no offset, and the noise guard.

Simulation (about 2 mm, `action.fbx`):
- with no error, all seven pass (RMS 4.5–11°, upper bounds 7–15°);
- an index finger bent 30° more is NOT EQUIVALENT (26.8°; foreshortening hides a little).

**Sign 2** (held handshape, 2.7 s; noise bias 0.3–7°, so no longer noise-dominated):

| measure | RMS (upper) | decision |
|---|---|---|
| index flexion | 5.3° (6.7°) | EQUIVALENT |
| middle flexion | 5.9° (7.8°) | EQUIVALENT |
| thumb opposition | 16.6° (19.7°) | EQUIVALENT |
| pinky flexion | 32° (37°) | INCONCLUSIVE |
| finger spread | 32° (38°) | INCONCLUSIVE |
| ring flexion | 48° (52°) | NOT EQUIVALENT |
| thumb flexion | 63° (70°) | NOT EQUIVALENT |

The index and middle fingers track the suit to about 5°, including their 150–180° bend at 83–90% of
the sign. The disagreements are systematic, not noise:
- **Thumb:** the video reads about 60° less bend than the suit during the held handshape, though both
  agree before and after it.
- **Ring and pinky:** the video reads them about 45° more curled than the suit.

Those are exactly the fingers that are folded, tucked or hidden behind the index and middle fingers
as seen from the front, where a single 2D view has to guess. They are also where data gloves are
weakest. This take cannot tell which instrument is wrong.

## Blind manual annotation (`finger_annotation.py`, `tools/finger_annotation.py`)

The front-view detector misreads folded fingers in a black glove: on sign 2 at 7.9 s the real hand
shows a V, the suit's projected hand shows the same V, and the detector lost one extended finger.
Where the detector is the weak link, the reference is a person marking the joints.

1. **Export** (`tools/finger_annotation.py export --take RESULTS --video FRONT.mp4 --out DIR`): writes
   frames spread over the held handshape (at least 0.15 s apart) as crops of the signing hand.
   - Names are random and the order is shuffled; about 30% of the frames appear twice.
   - `annotate.html` is self-contained: click the 21 points, mark hidden ones as *Not visible*, then
     download `annotations.json`.
   - Neither the suit nor the detector is shown, so the annotator is blind to both.
2. **Score** (`... score --fbx X.fbx --annotations DIR/annotations.json`):
   - the suit's hand is placed by the pipeline's whole-arm fit (`fingers_front.suit_placement` in the
     report), refined rigidly onto the annotated palm, and projected;
   - the seven image-plane angles are compared with the annotation, giving per-measure RMS with a
     bootstrap-over-frames interval widened by the annotator's own repeatability (from the repeats);
   - EQUIVALENT if the upper bound is below the margin; the handshape is the intersection–union.
   - The detector's error against the same annotation is reported for context.
   - Posing from the palm alone was rejected: a near-flat palm makes that fit flip, which put 6–34°
     into the angles in testing.
3. **Validation (synthetic, 12 frames, 1.5 px clicks):**

   | true index error | measured index RMS | result |
   |---|---|---|
   | none | 1.5° | handshape EQUIVALENT |
   | 40° | 38° | INCONCLUSIVE (12 frames is too few to declare it) |
   | 60° | — | NOT EQUIVALENT |

Sign 2's frames are exported to `validation/validationDataset/Two/finger-annotation/` (19 crops: 15 frames,
4 repeated). Results are exploratory until the margin (provisional 20°), the frame count and the
procedure are pre-registered.

## HaMeR as the reference (automatic, `tools/finger_annotation.py hamer`)

Instead of manual marks: HaMeR (3D hand reconstruction with a MANO hand model; ViT-H backbone,
official weights) runs on the same 19 crops (15 frames, 4 repeated with a different box jitter for
its repeatability).
- **Install:** `third_party/hamer/` and `.venv-hamer/`, git-ignored. Renderer modules are stubbed.
- **MANO:** a chumpy-free copy of `MANO_RIGHT.pkl`.
- **Speed:** about 24 s on the M2 GPU (MPS).

**Check frame** (7.9 s, a "V" handshape): HaMeR reads it correctly (index and middle extended, ring
and pinky folded, thumb across), where the RTMPose hand detector lost a finger.

**Sign 2, suit vs HaMeR** (margin 20°, exploratory):

| measure | suit vs HaMeR, RMS (CI) | decision | old detector vs HaMeR |
|---|---|---|---|
| index flexion | 3.9° (3.1–4.6) | EQUIVALENT | 9.6° |
| thumb opposition | 11.8° (10.0–13.2) | EQUIVALENT | 7.9° |
| middle flexion | 12.6° (10.6–14.4) | EQUIVALENT | 14.5° |
| ring flexion | 23.0° (19.7–27.1) | INCONCLUSIVE | 53.9° |
| pinky flexion | 41.5° (17.2–60.0) | INCONCLUSIVE | 40.3° |
| thumb flexion | 35.1° (33.3–36.8) | NOT EQUIVALENT | 10.2° |
| finger spread | 39.3° (28.1–49.5) | NOT EQUIVALENT | 46.7° |

Reading:
- **Index, middle and thumb opposition:** the suit agrees with HaMeR.
- **Ring:** HaMeR sides with the suit far more than with the old detector (23° vs 54°).
- **Thumb flexion:** both video models agree with each other (about 10°) and both differ from the
  suit by about 35°. Two independent video methods agreeing makes a suit (glove) thumb error the
  likelier explanation.
- **Pinky:** unresolved; its interval is very wide.
- **Spread** depends on the pinky.
