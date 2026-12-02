# Current SignSure text-to-sign pipeline and sample SRT analysis

Scope: read-only inspection of the working tree at `/Users/duveen/Projects/SignSure` (branch `main`, uncommitted validation work present) on 2026-12-01, plus analysis of the SRT files in `/Users/duveen/Downloads/SRT Files 2/`. Sources are local files, cited as `path:line`. Servers were not run. The subtitle parser was run directly on the sample file to see how it behaves.

## Q1. How does the backend turn English text into a sequence of signs (tokenise, stop words, lemmatise, map, OOV, timing)? Is there SRT/YouTube support or any LLM use?

### Takeaway
The backend has no NLP. It does not lemmatise, tag parts of speech, reorder words or use an LLM. Text is lowercased and stripped of punctuation. The entry points then differ:
- **`POST /translate` (Studio sentence box) is registry-only.** It calls only `interpret()` (`translate.py:28`), which matches the whole sentence against a hand-written regex registry of 12 candidate patterns. Any other sentence is `unsupported`.
- **Captions (`resolve_caption`) and live speech (`interpret_live`) fall back to literal word-by-word signing.** They try the registry first, then map word by word against glosses in English order. Only the caption path drops articles and, in some cases, copulas. Unknown words are fingerspelled only if every letter has a recording. Otherwise the whole unit is skipped (captions) or reported as missing signs (live). SRT/VTT parsing and YouTube playback already exist: the Watch page sends a YouTube URL plus an SRT to a background "video plan" job.

### Cited findings

**Entry points (all mounted under `/api/v1`, `backend/app/main.py:35`)**
- `POST /translate` (Studio sentence box): `backend/app/api/v1/translate.py:26-69`. It calls `interpret()`, checks that every clip has reviewed phases (`:43-46`), composes one track with `compose_clips()` (`:47`), and rejects anything whose `blend_quality.status != "direct"` (`:49-50`). It returns `items[]` (gloss, clipId, durationMs, fingerspelled, sourceWord, occurrenceIndex), `track` and `totalMs`. The request limit is 500 chars (`:17`).
- `GET /translate/patterns` returns the registry (`translate.py:20-23`).
- `POST /video-plans` (YouTube + subtitle): `backend/app/api/v1/video.py:51-70`. It extracts the YouTube ID (`youtube_video_id`, `video.py:22-40`), runs `parse_subtitles` → `build_translation_units` → `create_plan`, and starts `prepare_plan` in a FastAPI `BackgroundTasks` (`:67`). Other routes: `GET /video-plans/{id}` (`:73`), `GET /video-plans/{id}/units/{unit_id}/motion` serves a gzipped JSON motion per unit (`:78-96`), and `DELETE` (`:99`).
- `POST /live/translate` and `POST /live/close` (microphone/live): `backend/app/api/v1/live.py:71-111`, `:114-130`. `GET /live/readiness` is at `live.py:64-68`.
- WebSocket `/live/session` (local ASR): `backend/app/api/v1/speech.py:75-159`. `POST /live/warm` is at `speech.py:32-43`.
- `POST /signs/preview-sequence` (2–3 clip motion review, "never an ISL translation"): `backend/app/api/v1/signs.py:56-72`.

**Normalisation / "tokenisation"**
- `normalise()` (`backend/app/services/translate_service.py:20-25`): NFKC, lowercase, curly apostrophe → `'`, removes `, ; . !` only, collapses whitespace. It deliberately keeps apostrophes, `?` and numbers.
- Subtitle units also get `normalized_text` (`backend/app/services/subtitle_service.py:171-172`): lowercase, every char outside `[a-z0-9' ]` becomes a space. Curly `’` is not in that set, so `we’re` becomes `we re`.
- Resolution does not use `normalized_text`. `prepare_plan` passes `unit.source_text` to `resolve_caption` (`video_plan_service.py:155`), which runs `normalise()` and so turns `’` into `'`. The English line therefore tokenises as `i'm` / `we're`, which would be fingerspelled I-M / W-E-R-E. The joined second-line fragments (`i m`, `he s`, `we re`) arrive as separate tokens `m`, `s`, `re`, which would be fingerspelled M, S, R-E once an A–Z set exists.
- Caption tokenisation in `resolve_caption`: `re.findall(r"[a-z]+(?:'[a-z]+)?", normalized)` (`backend/app/services/video_plan_service.py:40`). Live mode splits on whitespace (`live_translate_service.py:74`).

**Stop words / function words (caption path only)**
- `ARTICLES = {"a","an","the"}`, `REMOVABLE_COPULAS = {"am","is","are"}`, `QUESTION_WORDS`, `NEGATIONS = {"not","no","never","neither","nor"}` (`video_plan_service.py:25-28`).
- Articles are always dropped (`:49`). Copulas are dropped only when there is no question, no negation (including `n't`) and ≥3 retained words (`:50-54`). A unit with nothing left becomes `function-only` (`:55-58`).
- There is no other stop-word list. The live path (`live_translate_service.py`) removes no words at all.

**Lemmatisation / reordering**
- None. No spaCy, NLTK, stanza or other NLP library is imported. Grep over `backend/app`, the requirements files and `frontend/src` found no such import. Requirements: `backend/requirements.txt` (fastapi, sqlalchemy, numpy, pandas, scipy, ufbx…). `sherpa-onnx` is only in `requirements-live.txt`.
- Word order is always English order. The README admits that tense, negation and questions are "not silently simplified" (`README.md:89-92`).

**Mapping to the sign library**
1. Registry first: `interpret()` (`translate_service.py:115-188`) regex-full-matches the whole normalised sentence against `Pattern.forms` (`_match`, `:104-112`). Patterns live in `backend/app/services/isl_patterns.json` (version 1). There are 12 patterns, all `reviewStatus: "candidate"`: hello, father, thank you, good morning, namaste, and 7 two-sign combinations. An approved pattern needs a reviewer, a date, evidence and pinned clip hashes (`translate_service.py:41-62`). A single matching candidate plays as `preview`. Several matches give `ambiguous-pattern` (`:125-144`).
2. Literal fallback (captions: `resolve_caption`, `video_plan_service.py:31-96`; live: `interpret_live`, `backend/app/services/live_translate_service.py:43-129`). This is a greedy longest-match over an alias table built by `_aliases()` (`live_translate_service.py:20-40`). The alias table combines single-gloss registry forms with each canonical clip's `Gloss.english` text, sorted longest first.
- Canonical clips are chosen per gloss name as the newest `is_canonical` row (`translate_service.py:153-159`; `video_plan_service.py:41-47`).

**OOV handling / fingerspelling**
- Captions: an unknown word is spelled letter by letter with A–Z glosses only if every letter has a canonical recording (`video_plan_service.py:72-78`). If any word cannot be resolved, the whole unit is skipped (`unsupported-unit`, `:79-84`). Units never play partially.
- Live: the same idea, but the result is `missing-signs` with the missing letters listed (`live_translate_service.py:93-113`). The literal mode rejects number words and symbols (`:55-63`).
- Registry slots: a pattern may declare `fingerspellSlots`, for example `{name}`, that expand to letters (`translate_service.py:38-39, 160-184`). None of the bundled patterns uses one.

**Timing and sequencing**
- Subtitle grouping: `build_translation_units()` (`subtitle_service.py:131-177`). It first splits a cue at >120 chars or ≥8 s, giving each word a linear time share (`:140-148`). It then merges consecutive cues when the gap is <700 ms, the total is ≤8 s and ≤120 chars, the speaker is the same, and the previous cue does not end in `.!?` (`:158-164`).
- `PlaylistItem.duration_ms = clip.duration*1000` (`translate_service.py:83-91`). This is only informational. Real timing comes from composition: `compose_clips()` (`backend/app/services/compose_service.py:170-223`) → `app/ingest/compose.py: compose()` (`:235`). Composition extracts each sign's phases (`find_phases`, `app/ingest/segment.py:379`) and generates transitions (`app/ingest/blend.py`: duration 0.10 s + 0.52 s/m, clamped 0.12–0.60 s, `:33-36`; wrist-speed limit 250 cm/s, `:41`). It also adds holds: `HOLD_SECONDS = 0.10`, `FINAL_HOLD_SECONDS = 0.35` (`compose.py:30-31`). Output is one 60 fps track (`TARGET_FPS`, `compose.py:26`) with `segments[]` (`Segment.as_dict`, `compose.py:57-78`).
- If a seam is rejected, the composer retries the whole sentence once at 80% speed (`_pace_reviewed`, `compose_service.py:74-90, 143-164`). If that also fails, the unit is rejected (`motion-rejected`).
- Video plan: `prepare_plan()` (`video_plan_service.py:145-200`). For each unit it runs resolve → compose → saves a gzipped payload under `backend/data/video-plans/` (`_artifact_path`, `:132-142`) and records `motion_duration_ms`. Subtitle timing and motion length are not reconciled at plan time. The browser handles that (see Q3).
- Live streaming: `streaming_library.select_rate()` picks a 1.0× or 0.8× precompiled variant to fit `targetDurationMs` (`backend/app/services/streaming_library.py:193-209`).

**Speech**
- Local Sherpa-ONNX streaming zipformer `sherpa-onnx-streaming-zipformer-en-20M-2023-02-17` (`backend/app/services/streaming_speech.py:15-21`). Word timings are estimated from BPE tokens (`word_timings`, `:76-92`). `LexicalCommitter` (`:95-135`) commits a stable prefix of words, waiting ≤300 ms for multi-word alias forms.

**LLM / API keys**
- No `anthropic`, `openai`, `gemini` or `llm` imports, and no API-key settings. `Settings` (`backend/app/core/config.py:10-27`) holds only paths, CORS and speech threads (env prefix `SIGNSURE_`). The only `youtube` hits are the video router, model and frontend.

### Inferences
- A new SRT → ISL-gloss stage (for example an LLM) could plug in at two points: (1) in place of `resolve_caption()` (`video_plan_service.py:31`), returning an `Interpretation` with `PlaylistItem`s; or (2) as a pre-processing step that writes gloss sequences into `VideoPlanUnit.glosses` before composition. The compose/motion layer is already independent of the source language and needs only `(gloss, SignClip)` pairs (`compose_service.py:170`).
- `POLICY_VERSION` (`video_plan_service.py:24`) is part of the plan cache key (`:103-111`) and of the staleness check (`:203-209`). A new translation policy should bump it.

### Gaps
- I did not trace `streaming_library.assemble()` or `live_motion_service.assemble_live_motion()` (`live_motion_service.py:225`) line by line. The live path is not needed for SRT.

## Q2. How is the sign library stored?

### Takeaway
SQLite at `backend/data/signsure.db` (SQLAlchemy) holds `glosses` and `sign_clips` rows. Motion is stored as JSON files under `backend/data/clips/`. The gloss name comes from the FBX filename. There is no separate English/synonym table apart from `Gloss.english`. The local library currently has only 5 clips, and their names carry a `_MIXAMO` suffix that does not match the registry names.

### Cited findings
- DB URL: `backend/app/core/config.py:14`. Models are in `backend/app/models/__init__.py`:
  - `Gloss` (`:26-37`): `name` (unique, ≤64 chars), `english` (≤256 chars), `notes`.
  - `SignClip` (`:40-69`): `gloss_id`, `rig_digest`, `take`, `is_canonical`, `source_csv` (actually the source FBX path), `clip_path` (motion JSON), `content_hash`, `fps`, `frame_count`, `duration`, `byte_size`, and `qc` JSON. Trimming data lives in `qc.phases` (`signStartSeconds`/`signEndSeconds`, `reviewed`, and start/sign/end ranges) and `qc.stroke`. It is written by `phase_service.edit_phases()` (`backend/app/services/phase_service.py:38-92`) and at ingest.
  - `VideoPlan` (`:103-129`) and `VideoPlanUnit` (`:132-151`): per-unit `source_text`, `normalized_text`, `status`, `glosses`, `fingerspelled_words`, `issues`, `source_cue_ids`, `motion_path`, `motion_duration_ms`.
  - `LiveMotionArtifact` (`:86-100`) caches precompiled pair transitions.
- Gloss naming: `gloss_and_take_from_filename()` (`backend/app/services/ingest_service.py:35-43`). It uppercases the stem and turns non-alphanumerics into `_`. Only a trailing `_NN` is read as the take number.
- Phase trimming at composition: a first word plays start+sign, middle words play sign only, and the last word plays sign+end (`README.md:171-175`). Unreviewed clips use the full active envelope (`compose.py` around `:262-272`).
- Current local library: 5 glosses and 5 clips, all phase-reviewed: `1_MIXAMO` ("1 mixamo"), `2_MIXAMO`, `3_MIXAMO`, `APPLY_MIXAMO`, `AGE_MIXAMO` (sqlite query on `backend/data/signsure.db`). There are no video plans.
- Source captures in `MotionCaptureFbx/`: 51 files named like `Hello_mixamo.fbx`, `Good_Morning_mixamo.fbx`, `ThankYou_4_mixamo.fbx`. Vocabulary: about 20 words (Able, Add, Addition, Adjective, Advise, After, Again, Age, Agree, All, Always, Answer, App, Apply, Appointment, Assume, Away, Father, Good_Morning, Hello, Namaste, ThankYou) plus letters B C E F G H I J K L M N O P Q R S T U V W X Y Z. **A and D are missing**. Ingesting these files unchanged would produce names like `HELLO_MIXAMO` and `THANKYOU_4_MIXAMO`, because `_mixamo` is not stripped and `_4` is not trailing. Those names would not match the registry's `HELLO`/`THANKYOU` or the alphabet glosses `A`–`Z`.
- Target publication set: `CORE_GLOSSES` (25 words) plus A–Z (`backend/app/services/live_motion_service.py:24-30`).

### Inferences
- With the current library, every subtitle unit of the sample SRT would come out `unsupported`: there is no alphabet and no matching vocabulary. Coverage would be 0% until the library is re-imported with clean names (the gloss names or files need renaming).
- A new pipeline needs a gloss-to-English/synonym lexicon. Today the only lexical hook is `Gloss.english` plus the registry forms.

### Gaps
- I did not inspect the clip JSON format beyond `LandmarkTake.to_payload` / `Composition.to_payload` (`compose.py:81-100`).

## Q3. How does the frontend send sequences to the Unity avatar, and is there blending on the Unity side?

### Takeaway
The browser never sends a list of glosses to Unity. The backend sends one pre-composed landmark track per unit (transitions already generated), and the browser streams it frame by frame through `sendMessage('SignoraTrackingRuntime','ReceiveFrame', json)`. Unity has no clip-level crossfade. It only filters frames (One-Euro), retargets them, and returns channels to the bind pose when frames are stale (0.2 s hold, then a 0.5 s blend).

### Cited findings
- API client: `frontend/src/api/client.js`. Relevant calls: `translate` (`:63-68`), `createVideoPlan` (multipart `youtube_url` + `subtitle`, `:106-111`), `videoPlan` (`:112`), `videoUnitMotion` (`:114`), `liveTranslate`/`liveClose` (`:73-85`), `previewSequence` (`:47-49`), `signTrack` (`:45`).
- Watch page: `frontend/src/pages/Watch.jsx`. It submits the plan (`:27-43`), polls every 700 ms (`:45-68`), and creates a `YouTubeSignScheduler` once the plan is ready, the player is ready and the avatar is calibrated (`:70-88`). It rejects the run if the last subtitle `endMs` is more than 5 s past the video duration (`:91-99`) and shows coverage stats (`:134-141`). The route is gated by `VITE_YOUTUBE_SIGNING` (`frontend/src/App.jsx:11,20`).
- Scheduler: `frontend/src/video/YouTubeSignScheduler.js`. It ticks every 100 ms (`:23-26`). It starts a unit only while `mediaMs ∈ [startMs, endMs)` and only when no unit is active (`:119-126`). Units that have already ended are skipped (`:119-121`). It prefetches the next 2 units (`:47-53`). **If a sign runs past `endMs`, it pauses YouTube and resumes when the avatar finishes** (`:111-117`, `:99-109`). A seek of more than 750 ms resets the avatar to idle and jumps to the next unit (`:74-82`, `:90-95`). Units without motion are skipped (`:125`).
- Stage: `frontend/src/components/SignoraStage.jsx`. It uses `react-unity-webgl` `useUnityContext` with build `/unity/Build/WebBuild` (`:7, :17-22`). Unity calls back through globals `SignoraUnityReady`, `SignoraCalibrationState` and `SignoraSignApplied` (`:38-50`). It exposes `window.signsure` with `play/enqueue/pause/resume/resetToIdle/isPlaying` (`:62-77`).
- Player: `frontend/src/unity/SignoraPlayer.js`. `play()` clears the queue and enqueues (`:145-148`). `enqueue()` refuses payloads whose `blendQuality.status !== 'direct'` (`:151-169`). Live chunks may play at up to 1.5× based on `liveTiming.targetDurationMs` and `maxPlaybackRate`; other chunks play at 1× (`:176-182`). Each animation frame it linearly interpolates between bracketing frames (`~:310`) and sends `this.send(RUNTIME_OBJECT,'ReceiveFrame', buildFrame({...}))` (`:294-298`). When idle it keeps resending the last pose so Unity does not decay to bind (`:5-7`).
- Unity: receiver `SignoraAvatarTracking/Assets/Signora/Runtime/WebGL/WebGLTrackingReceiver.cs:21` (`ReceiveFrame(string json)`). One-Euro filters for pose and hands are in `Tracking/TrackingFrameFilter.cs:8-10`. The driver `Retargeting/SignoraAvatarDriver.cs` sets `HoldDurationSeconds = 0.2f` and `NeutralBlendDurationSeconds = 0.5f` (`:15-16`) and calls `BlendToBind` per channel when frames are stale (`:80-92`).
- All sign-to-sign blending happens on the server, in `app/ingest/compose.py` and `app/ingest/blend.py` (spherical Bézier transitions with speed and contact checks). The design rationale is in `compose.py:1-13` and `compose_service.py:1-7`.
- Studio sentence page: `frontend/src/pages/SignPage.jsx` hosts `SignComposer` (calls `api.translate`, `frontend/src/components/SignComposer.jsx:36`) and `LiveSignComposer` (`frontend/src/components/LiveSignComposer.jsx:90,151`).

### Inferences
- Each subtitle unit is composed separately, starting and ending at neutral. Consecutive units do not flow into each other on the Watch page. That gives a neutral pose between units and a 0.35 s final hold per unit.
- Because the scheduler only starts a unit while its caption window is open, and pauses the video on overrun, a slow gloss sequence stretches the viewing time rather than being dropped.

### Gaps
- I did not read `canonicalFrame.js` or the C# retargeters in detail; they are not needed for gloss planning.

## Q4. What do `docs/architecture.md` and `README.md` say about the design?

### Takeaway
`docs/architecture.md` covers only ingestion → composition → player → Unity, plus the statistics pipeline. It does not describe translation. The README describes the registry, the caption policy and the Watch flow, matching the code.

### Cited findings
- The architecture diagram goes Capture → Ingest → SQLite/clip files → "Motion composition / Transition quality checks" → SignoraPlayer → Unity receiver → retargeting (`docs/architecture.md:5-52`). The source map is at `:83-96`. The document is dated 8 Oct 2026 and describes the statistics worker as a placeholder. That is now outdated because of the new validation work in CLAUDE.md.
- README: the registry of reviewed ISL patterns is described as candidates awaiting fluent review that never play partially (`README.md:20-25`). The YouTube subtitle signing policy (articles omitted, copulas removed only in simple affirmative present statements, fingerspelling only with a complete A–Z set, the YouTube player as timing master, subtitle bytes not retained) is at `README.md:85-98`. Live microphone signing is described as a literal preview (`:100-103`), and the core publication target is 25 core glosses plus A–Z (`:150-154`).

### Inferences
- The project's stated stance is conservative: it would rather skip a unit than play an unreviewed or partial translation. Any LLM-generated gloss should probably enter as a new status (for example `machine-gloss-preview`) rather than `ready`.

### Gaps
- None.

## Q5. What does the sample SRT ("06 - Learn Subject Pronouns + Not") contain, and what problems are in its second lines?

### Takeaway
The file has 109 cues, each with an English line and a hand-made lowercase "simplified" line. Cues are short (mean 2.69 s) and slow (about 1.7 words/s). The second lines are English with function words removed, not ISL gloss. They keep English word order, keep "a", split contractions into fragments, translate some words inconsistently, and include teacher-talk about English spelling. The **current parser mishandles this file in three ways**: it signs both lines, it merges cue 7 into cue 6 (missing blank line), and it drops 22 repeated drill cues as "rolling duplicates".

### Cited findings (computed with a Python script over the file; cue numbers refer to the SRT)
- **Counts:** 109 cues, every cue with exactly 2 text lines. Total span 293.1 s. Cue duration mean 2.69 s, median 2.67 s, min 0.70 s (cue 22 "Okay."), max 6.46 s (cue 15). 5 cues are shorter than 1 s. The gaps between cues are 0 except one 82 ms gap (cues 5→6). There are no overlaps.
- **Rate:** English line 491 words, mean 1.66 words/s per cue (median 1.42, max 4.10), 1.68 words/s overall. Second line 492 tokens (contraction fragments count separately), mean 1.68 tokens/s (median 1.59, max 3.67).
- **Format defect:** there is no blank line between cue 6 and cue 7 (lines 25–28 of the file).
- **Behaviour of the existing parser on this file** (`parse_subtitles`/`build_translation_units` run via `.venv`):
  - `_clean_text` joins all text lines (`subtitle_service.py:49-59`), so each cue's text becomes both lines, for example `'Hi, everybody. hi everybody'`. Each unit would therefore be signed twice in two wordings.
  - The missing blank line makes cue 6's text include `7 00:00:18,983 --> 00:00:21,377 ‘Not’ means…`. The 8-second/120-char split then produces units with tokens like `'7 00 00 18 983'`.
  - `_dedupe_rolling` (`subtitle_service.py:111-128`) removes every word that overlaps the previous cue when cues are less than 250 ms apart. Identical back-to-back drill lines are therefore emptied and dropped: cues 30, 32, 38, 48, 52, 58, 60, 63, 65, 68, 70, 73, 75, 80, 83, 85, 88, 90, 98, 100, 102, 105 (22 cues). Cue 7 is lost to the merge. **Result: 86 cues → 50 translation units** (23 single-cue, 19 two-cue, 5 three-cue, 3 four-cue).
- **Problems in the second lines:**
  - English word order is kept everywhere. Negation stays in English position: "i m not a student" (6, 12, 21, 25, 27), "he s not a man" (62–63), "we re not student" (47–48). The pronoun → copula → NOT → noun order is unchanged.
  - Contractions are split into fragments: `i m`, `he s`, `she s`, `it s`, `you re`, `we re`, `they re` in 66 of the 109 second lines. Cues 40–41 "we have we are" / "we re" keep the bare `re` fragment.
  - The article "a" is kept in almost every drill ("i m not a boy", 57–60; "not a" in 24, 26, 95). "the" is kept in cue 15 ("and the be verb") but dropped elsewhere (cue 4 "with word not").
  - Meta-linguistic content that cannot be signed as meaning: cue 46 "We put an ‘s’ and we don’t put an ‘a’ in front" → "we put s and we not put a front". Also cue 24 "not a sound like one word" (a pronunciation tip), cue 26 "not a", cues 3/92 "be verbs" / "be verb", and cue 2/91 "subjective pronouns".
  - Word substitutions: cue 101–102 "Canadian" → "Canada" (adjective/nationality to country); cue 104–105 "loser" → "failure"; cue 15 "notice" → "see"; cues 42/50 "more than one" → "many"; cue 1 "Hi" kept, cue 109 "bye".
  - Lemmatisation is inconsistent. "students" becomes "student" (45, 47–48, 51–52), but "sisters" (82–83), "brothers" (84–85), "cars" (89–90), "sentences" (94) and "verbs" (3) keep the plural. Verbs are mostly reduced to base form: says→say (6), means→mean (7, 9, 12, 50), comes→come (18), learned→learn (91), wrote→write (94), using→use (94), watching→watch (108), thanks→thank (108).
  - Tense is lost: cue 2 "we’re going to talk" → "we talk"; cue 108 "I’ll see you" → "i see you"; cue 34 "it is used for" → "it use".
  - Sentences are split across cues: 91 "okay this video we learn how use subjective pronoun" / 92 "be verb" / 93 "how use word not okay", which together make one sentence. Also 2–4 ("this video we talk about subjective pronouns" / "be verbs" / "and how use them with word not") and 94–95. In cue 93 the second line drops "them" and "with the" that the English keeps.
  - There are many repeated drill lines. Each example is said twice (29/30, 31/32, 37/38, 47/48, 51/52, 57/58 … 89/90, 97/98, 99/100, 101/102, 104/105). There are also many filler "Okay." cues (14, 17, 20, 22, 36, 44, 96, 106), most of them ≤1 s long.
  - Minor formatting: second lines with trailing periods ("you re not a student." in 37–38) and trailing spaces (40, 56, 71, 76, 95). Two second lines are not fully lowercase: cues 101–102, because of "Canada".
- **Other files in `/Users/duveen/Downloads/SRT Files 2/`** (24 files, names only):
  - 01 Learn English Consonants and Vowels
  - 02 Learn Singular Nouns a an + noun
  - 03 Learn Singular and Plural Nouns +s +es
  - 04 Learn Subject Pronouns
  - 05 Learn Subject Pronouns + _be_ verb (am, is, are)
  - 06 Learn Subject Pronouns + Not
  - 07 Learn Subject Pronoun Question Forms
  - 08 Subject Pronouns Extra Grammar Review
  - 09 Grammar Checkup #1 Subject Pronouns _be_ Verbs
  - 10 What + _be_ Verb English Questions
  - 11 Learn THIS THAT
  - 12 Learn THESE THOSE
  - 13 Practice THIS THAT THESE THOSE
  - 14 Learn Possessive Adjectives
  - 15 Learn Possessive Pronouns
  - 16 Grammar Checkup #2 This, That, These, Those, Possessive Adjectives + Pronouns
  - 17 Learn Articles a an the
  - 18 Learn Prepositions IN ON UNDER
  - 19 Learn Adjectives
  - 20 Grammar Checkup #3 Articles Prepositions Adjectives
  - 21 Learn HAVE and HAS
  - 22 Learn DON_T HAVE and DOESN_T HAVE
  - 23 Learn to ask English questions using HAVE
  - 24 Grammar Checkup #4 HAVE HAS DON_T HAVE DOESN_T HAVE

  All are "… Basic English Grammar Course". Cue counts run from 37 (file 13) to 242 (file 07), and the files span about 104–670 s.
- **Do the other files use the same format?** Mostly yes: an English line followed by a simplified second line, nearly all lowercase. Exceptions:
  - File 01 uses capitalised second lines with punctuation and word substitutions (my reading: Indian-English usage), for example "And the rest are consonants." → "And balance consonants.".
  - File 04 has 3 cues with two English lines and only one simplified line, for example cue 5 drops "Please take a careful look.".
  - File 08 cue 67 adds a `question` marker token ("are we friend question").
  - Single-line cues are just "Well…", "Hmm." and similar interjections (files 03, 16, 20, 24).
  - Contraction fragments appear in most files: 66 in file 06, 62 in 07, 59 in 05, 39 in 10, 33 in 22 ("i don t have", "doesn t have"). They are absent in 01–04, 15 and 21.
  - Missing blank separators occur in files 03 (2), 05 (3), 06 (1), 07 (3) and 14 (1). One cue in file 14 also lacks its cue number.
  - **File 17's last cue (118) is `00:00:00,000 --> 00:00:00,000`**. The current `parse_subtitles` raises `SubtitleError("…ends before it starts")` (`subtitle_service.py:96-97`), so the whole upload is rejected.

### Inferences
- The second line is a useful hint for content words but is not a reliable gloss. A new pipeline should parse the two lines separately: line 1 is the English source and line 2 is an optional hint. It should also tolerate missing blank lines and zero-length cues, and not apply rolling-caption dedupe to repeated lines in teaching videos.
- At about 1.7 words/s and 2.7 s per cue, the content-word load is small. Even so, 2–4 signs plus transitions plus a 0.35 s final hold will often exceed short cues such as "Okay." (0.7–1.0 s). Combined with per-unit neutral returns, the scheduler would pause the video often unless consecutive cues are batched or filler cues are skipped.
- The lesson content is about English grammar itself (articles, "be" verbs, "put an s"). Much of it has no ISL equivalent and needs a policy decision: fingerspell, skip, or caption only.

### Gaps
- I did not verify ISL grammar claims (for example NOT placed at the end of the clause, or pronouns pointed rather than signed). That is outside this local-codebase scope and should come from the linguistic-research notes.
- I did not run `resolve_caption` on the sample file. With the current 5-clip, alphabet-less library, the code path at `video_plan_service.py:72-84` makes every non-function-only unit `unsupported`.
