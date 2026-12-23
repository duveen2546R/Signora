/**
 * Orchestrator. Runs in the isolated content-script world on a YouTube watch page.
 *
 * Sequence: find the <video> -> check the backend -> get English captions (a manually picked file,
 * else the bundled lesson SRT for a known playlist video, else YouTube's own) -> convert to VTT ->
 * POST to the existing /api/v1/video-plans -> poll until ready -> hand the returned timed units
 * to the unmodified YouTubeSignScheduler, with the page's <video> adapted to its media contract
 * and an AvatarAdapter standing in for playback.
 *
 * Deliberately absent: any word/phrase matching. Resolving captions to glosses, multi-word
 * phrases, repeated occurrences, fingerspelling and unsupported-word reporting all already live
 * in backend/app/services/video_plan_service.py, and duplicating that here is exactly the
 * competing planner the task rules out.
 */

import {
  PLAYBACK_MODES, avatarRateFor, config, loadConfig, log, overrunPolicyFor, saveConfig, warn,
} from './config.js'
import { CaptionsUnavailableError, PageBridge, discoverCaptions } from './captions/discover.js'
import { timedTextToVtt } from './captions/convert.js'
import { startSubtitleSource } from './captions/bundled.js'
import { WATCHED_EVENTS, createYouTubeMedia, isYouTubeAdvertisement, videoEventToPlayerState } from './media/youtube-media.js'
import { MockAvatarAdapter } from './avatar/adapter.js'
import { UnityIframeAvatarAdapter } from './avatar/unity-iframe.js'
import { Overlay, playbackStatus } from './overlay/overlay.js'
import {
  describeReadiness, diffNewlyReady, isPlanTerminal, progressSummary, summarizeIssues, toScheduleUnits,
} from './plan/progressive.js'
import { CsvSequencePlayer, describeCsv, isCsvPlan } from './plan/csv-sequence.js'
import YouTubeSignScheduler, { YT_STATE } from '../vendor/YouTubeSignScheduler.js'
import { decodePackedMotion } from '../vendor/packedMotion.js'
import { spelledWordAt } from '../vendor/spelledWord.js'

/** Promise-wrapped chrome.runtime.sendMessage; rejects with the worker's error text. */
function callBackground(type, payload) {
  return new Promise((resolve, reject) => {
    chrome.runtime.sendMessage({ type, payload }, (reply) => {
      const lastError = chrome.runtime.lastError
      if (lastError) { reject(new Error(lastError.message)); return }
      if (!reply) { reject(new Error('No reply from the extension service worker.')); return }
      if (!reply.ok) {
        const error = new Error(reply.error)
        error.offline = reply.offline
        reject(error)
        return
      }
      resolve(reply.value)
    })
  })
}

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms))

function videoId() {
  try { return new URL(location.href).searchParams.get('v') || '' } catch { return '' }
}

async function waitForVideo(timeoutMs = 20000) {
  const started = Date.now()
  while (Date.now() - started < timeoutMs) {
    const video = document.querySelector('#movie_player video, video.html5-main-video, video')
    if (video && Number.isFinite(video.duration)) return video
    if (video && video.readyState > 0) return video
    await sleep(250)
  }
  return document.querySelector('video')
}

export class SignoraSession {
  constructor() {
    this.overlay = null
    this.bridge = null
    this.scheduler = null
    // Plays a CSV play-order plan in exact step order instead of the caption scheduler.
    this.csvPlayer = null
    this.adapter = null
    // An adapter still loading (Unity can take up to a minute), so teardown can discard it.
    this.pendingAdapter = null
    this.media = null
    this.video = null
    this.planId = null
    this.listeners = []
    this.uiTimer = null
    this.videoId = videoId()
    this.unsupported = []
    this.adShowing = false
    // When 'sync-pause' last handed the video back, so the overlay can say "Video resumed".
    this.resumedAt = 0
    this.destroyed = false
    // A subtitle file the viewer picked, kept for this tab: it overrides bundled lesson SRTs and
    // YouTube captions for the video it was picked on, including after Retry or navigating back.
    this.manualSubtitle = null
    // Bumped whenever a newer caption choice supersedes an in-flight one.
    this.sourceGeneration = 0
  }

  // --- lifecycle ---------------------------------------------------------------------------

  async start() {
    await loadConfig()
    const settings = config()

    this.overlay = new Overlay({
      onRetry: () => this.restart(),
      onPickSubtitle: () => this.pickSubtitleFile(),
      onDownloadCaptions: () => this.downloadCaptions(),
      onChangeMode: (mode) => this.setPlaybackMode(mode),
      onAvatarSpeed: (speed) => this.setAvatarSpeed(speed),
      onCsvToggle: () => { this.csvPlayer?.toggleByUser(); this.paintStatus() },
      onCsvSpeed: (speed) => this.setCsvSpeed(speed),
      onCsvFingerspellingSpeed: (speed) => this.setCsvFingerspellingSpeed(speed),
    }).mount(settings.overlayExpanded)
    this.overlay.update({
      adapterName: settings.avatarAdapter,
      avatarSpeed: settings.avatarSpeed,
      playbackMode: PLAYBACK_MODES[settings.playbackMode] ? settings.playbackMode : 'play-together',
    })

    // Progressive plan state. `allUnits` always holds the full, latest-known unit list (every
    // unit's startMs/endMs/text is known immediately after POSTing - only motionAvailable/status
    // trickle in afterwards), so the overlay can describe what's coming even for units the
    // scheduler does not know about yet.
    this.allUnits = []
    this.readyIds = new Set()
    this.planStatusValue = 'pending'
    this.lastVtt = ''

    this.bridge = new PageBridge({ videoId: () => this.videoId })
    this.video = await waitForVideo()
    if (!this.video) {
      this.overlay.update({ status: 'no-captions', detail: 'No <video> element found on this page.' })
      return
    }
    this.media = createYouTubeMedia(this.video)

    await this.prepare()
  }

  async prepare() {
    try {
      this.overlay.update({ status: 'checking-backend', detail: '' })
      await callBackground('health')
    } catch (error) {
      this.overlay.update({
        status: 'backend-unavailable',
        detail: error.offline
          ? `Cannot reach ${config().apiBase}. Start the backend: cd backend && uvicorn app.main:app --port 8000`
          : error.message,
      })
      return
    }

    const generation = ++this.sourceGeneration
    await startSubtitleSource({
      videoId: this.videoId,
      manual: this.manualSubtitle,
      loadBundled: (id) => callBackground('getBundledSubtitle', { videoId: id }),
      buildPlan: (text, options) => this.buildPlan(text, options),
      discover: () => this.discoverYouTubeCaptions(generation),
      report: (patch) => this.reportSubtitle(patch),
      isCurrent: () => !this.destroyed && generation === this.sourceGeneration,
    })
  }

  /** Overlay patch for the active caption source and any bundled-subtitle failure. */
  reportSubtitle({ source, subtitleError }) {
    const patch = {}
    if (source !== undefined) patch.subtitleSource = source
    if (subtitleError !== undefined) patch.subtitleError = subtitleError
    this.overlay.update(patch)
  }

  /** Normal caption discovery: capture the English captions YouTube's own player loads. */
  async discoverYouTubeCaptions(generation) {
    let captions
    try {
      this.overlay.update({ status: 'preparing-captions', detail: '' })
      captions = await discoverCaptions(this.bridge, {
        onStatus: (detail) => this.overlay.update({ detail }),
      })
    } catch (error) {
      const unavailable = error instanceof CaptionsUnavailableError
      this.overlay.update({
        status: 'no-captions',
        detail: `${error.message}${unavailable ? ' Use “Load subtitle file…” to test with a local .vtt/.srt.' : ''}`,
      })
      // The player may still fetch its timed text later - most often because the viewer presses
      // the CC button themselves. Keep listening and continue automatically when it arrives,
      // instead of leaving the panel stuck on an error that a single click has already fixed.
      this.watchForLateCaptions()
      return
    }
    if (this.destroyed || generation !== this.sourceGeneration) return

    log('captions', captions.format, captions.cues.length, 'cues via', captions.via)
    this.overlay.update({
      subtitleSource: { kind: 'youtube' },
      detail: `${captions.cues.length} caption cues (${captions.format}, ${captions.track?.kind === 'asr' ? 'auto-generated' : 'manual'}, via ${captions.via})`,
    })
    await this.buildPlan(captions.vtt)
  }

  /**
   * Stay subscribed to the page bridge after a caption failure.
   *
   * YouTube only hands over timed text when its own player asks for it, and the most common way
   * that finally happens is the viewer pressing CC. One listener costs nothing and turns a dead
   * end into "it starts working the moment you turn captions on".
   */
  watchForLateCaptions() {
    if (this.lateCaptionOff) return
    this.lateCaptionOff = this.bridge.onTimedText((payload) => {
      if (this.destroyed || this.planId) return
      let converted
      try {
        converted = timedTextToVtt(payload.body)
      } catch {
        return // empty or unusable body; keep waiting
      }
      this.lateCaptionOff?.()
      this.lateCaptionOff = null
      log('late captions captured after the initial failure')
      this.overlay.update({
        subtitleSource: { kind: 'youtube' },
        detail: `Captions arrived (${converted.cues.length} cues). Preparing the sign plan…`,
      })
      this.buildPlan(converted.vtt)
    })
  }

  /**
   * POST the VTT and attach a scheduler immediately, without waiting for the whole plan.
   *
   * Measured against the real backend: `prepare_plan` commits each unit to the database as soon
   * as it is decided, and `GET /video-plans/{id}` already reflects that mid-run - unit 0 showed
   * `motionAvailable: true` within 3 s of POSTing, while the overall plan stayed
   * `status: "processing"` for minutes afterwards (one unit's rejected-transition seam search
   * alone measured 31 s). So the fix is entirely client-side: stop waiting for
   * `plan.status === 'ready'` before doing anything. The scheduler is attached straight away with
   * zero units and fed units one at a time as `pollPlanProgress` discovers them ready.
   *
   * `filename` tells the backend which parser to use (.srt or .vtt). Resolves to `{ ok: false,
   * error }` when the backend rejects the subtitle, so a bundled lesson can fall back.
   */
  async buildPlan(vtt, { filename = 'captions.vtt' } = {}) {
    const generation = this.sourceGeneration
    this.lastVtt = vtt
    this.overlay.update({ status: 'preparing-plan', detail: 'Sending captions to the Signora backend…' })
    let plan
    try {
      plan = await callBackground('createVideoPlan', {
        youtubeUrl: location.href.split('&')[0],
        vtt,
        filename,
      })
    } catch (error) {
      this.overlay.update({ status: 'plan-failed', detail: error.message })
      return { ok: false, error: error.message }
    }
    // A newer caption choice (e.g. a manual pick) arrived while this one was being posted.
    if (this.destroyed || generation !== this.sourceGeneration) return { ok: true }

    this.planId = plan.id
    this.allUnits = plan.units
    this.readyIds = new Set()
    this.planStatusValue = plan.status

    const csv = isCsvPlan(plan)
    const attached = csv ? await this.attachCsvPlayer(plan, generation) : await this.attachScheduler(plan, generation)
    if (!attached) return { ok: true } // superseded while the avatar loaded
    this.overlay.update({
      status: 'buffering-signs',
      detail: csv
        ? `Preparing the entire CSV sequence before signing… (${plan.units.length} units)`
        : `Preparing the first signs… (${plan.units.length} caption units total)`,
    })
    this.pollPlanProgress(plan.id)
    return { ok: true }
  }

  /**
   * Keep polling after the scheduler is already attached and playable, feeding newly-composed
   * units into it as they arrive and keeping the overlay's coverage/unsupported summary current.
   * Runs until the plan reaches a terminal status; never blocks playback while it runs.
   */
  async pollPlanProgress(planId) {
    const settings = config()
    const deadline = Date.now() + settings.planTimeoutMs
    let interval = settings.planPollMs

    while (!this.destroyed && this.planId === planId) {
      let plan
      try {
        plan = await callBackground('getVideoPlan', planId)
      } catch (error) {
        this.overlay.update({ detail: `Lost contact with the backend while composing: ${error.message}` })
        // Units still composing will never arrive: stop waiting for them, so 'sync-pause' does
        // not hold the video at a boundary forever. (A CSV sequence simply waits, in order, at
        // the first chunk that has not arrived - it is never skipped.)
        this.scheduler?.updateUnits(toScheduleUnits(this.allUnits, this.planStatusValue, { settled: true }))
        return
      }
      if (this.destroyed || this.planId !== planId) return

      this.allUnits = plan.units
      this.planStatusValue = plan.status
      if (this.csvPlayer) {
        this.csvPlayer.setUnits(plan.units, plan.status)
        if (this.reportCsvProgress(plan)) return
        await sleep(interval)
        continue
      }

      const { newlyReady, readyIds } = diffNewlyReady(plan.units, this.readyIds)
      this.readyIds = readyIds
      // The scheduler knows every unit from the start, each marked `motionPending` until it is
      // composed; this updates them in place as they become playable (or settle without motion).
      this.scheduler?.updateUnits(toScheduleUnits(plan.units, plan.status))
      if (newlyReady.length) {
        log(`${newlyReady.length} unit(s) became playable:`, newlyReady.map((u) => u.glosses).flat())
      }

      const summary = progressSummary(plan.units, this.readyIds)

      if (isPlanTerminal(plan.status)) {
        const { notSigned, fallbackUnits } = summarizeIssues(plan.units)
        this.unsupported = notSigned
        this.overlay.update({ coverage: plan.coverage, unsupported: notSigned, fallbackUnits })
        if (plan.status === 'failed' && summary.ready === 0) {
          this.overlay.update({ status: 'plan-failed', detail: plan.error || 'The sign plan failed.' })
        } else {
          this.overlay.update({
            detail: `${summary.ready}/${summary.total} caption units have composed motion.`,
          })
        }
        return
      }

      this.overlay.update({
        coverage: plan.coverage,
        detail: `Composing in the background… ${summary.ready}/${summary.total} units ready`,
      })

      if (Date.now() > deadline) {
        // The backend may legitimately still be working (compose time for a rejected multi-sign
        // transition has been measured over 30 s for a single unit); slow down rather than give
        // up, so a late unit can still appear if its caption window has not fully passed yet.
        interval = Math.max(interval, 5000)
      }
      await sleep(interval)
    }
  }

  // --- scheduling --------------------------------------------------------------------------

  /**
   * Create and load the configured avatar adapter (Unity, falling back visibly to the mock).
   * Resolves false, with the adapter discarded, when a newer caption or CSV choice superseded
   * this plan while the avatar was loading - so a replaced file can never attach a stale player.
   */
  async loadAdapter(plan, generation) {
    const settings = config()
    // Which adapter is *actually* in use, which is not the configured one if Unity failed and we
    // fell back. The overlay's mock view is driven off this, not off the config.
    this.adapterKind = settings.avatarAdapter === 'unity' ? 'unity' : 'mock'
    const current = () => !this.destroyed && generation === this.sourceGeneration

    const onState = (state) => {
      if (!current()) return
      const patch = {
        progress: state.progress ?? 0,
        activeGloss: state.activeGloss,
        spelledWord: this.spelledWordNow(),
        rate: this.csvPlayer ? this.csvPlayer.speed : this.media?.getPlaybackRate?.() ?? state.rate ?? 1,
      }
      if (state.reason === 'error') patch.detail = `The avatar could not play this sign: ${state.error}`
      this.overlay.update(patch)
      // A CSV sequence advances the moment a chunk finishes, not on its next tick. An avatar that
      // refused a chunk stops the sequence there: it must not read as "finished" and be skipped.
      if (state.reason === 'error') this.csvPlayer?.failCurrent(state.error)
      else if (state.reason === 'finished') this.csvPlayer?.notify()
      // The status line itself is painted from the scheduler's state (paintStatus), so a sign
      // starting never claims "Signing" over a hold or buffering state.
      if (this.adapterKind === 'mock') {
        this.overlay.renderMock({
          activeGloss: state.activeGloss, playing: state.playing, paused: state.paused,
        })
      }
    }

    let adapter
    if (settings.avatarAdapter === 'unity') {
      adapter = new UnityIframeAvatarAdapter({
        hostUrl: settings.unityHostUrl, mount: this.overlay.avatarMount(), onState,
      })
      this.pendingAdapter = adapter
      try {
        await adapter.loadPlan(plan)
      } catch (error) {
        adapter.destroy?.()
        if (!current()) return false
        warn('Unity avatar unavailable, falling back to the mock adapter:', error.message)
        this.overlay.update({
          detail: `Unity avatar unavailable (${error.message}) — using the mock adapter.`,
          adapterName: 'mock (unity failed)',
        })
        this.adapterKind = 'mock'
        adapter = new MockAvatarAdapter({ onState })
        await adapter.loadPlan(plan)
        // Unity's iframe may have been mounted before it failed; reclaim the view.
        const mount = this.overlay.avatarMount()
        if (mount) mount.innerHTML = ''
        this.overlay.renderMock({ activeGloss: null, playing: false, paused: false })
      }
    } else {
      adapter = new MockAvatarAdapter({ onState })
      await adapter.loadPlan(plan)
      this.overlay.renderMock({ activeGloss: null, playing: false, paused: false })
    }
    if (this.pendingAdapter === adapter) this.pendingAdapter = null
    if (!current()) {
      adapter.destroy?.()
      return false
    }
    this.adapter = adapter
    return true
  }

  /**
   * CSV play order: a CsvSequencePlayer walks the units in step order. Always Play together -
   * the video is never paused or seeked for it - and it starts when the video plays (or the
   * viewer presses Start signing in the overlay).
   */
  async attachCsvPlayer(plan, generation = this.sourceGeneration) {
    if (!await this.loadAdapter(plan, generation)) return false
    const speed = Number(config().csvSpeed) > 0 ? Number(config().csvSpeed) : 1
    const fingerspellingSpeed = Number(config().csvFingerspellingSpeed) > 0 ? Number(config().csvFingerspellingSpeed) : 1
    // With a queueing avatar (the Unity host page) chunks are queued ahead and handed off inside
    // one avatar frame. They are fetched packed: the service worker parses and packs them, so
    // neither this page nor the avatar iframe pays for parsing or cloning nested landmark arrays.
    const queue = Boolean(this.adapter.supportsQueue?.())
    log('CSV playback mode:', queue ? 'queued ahead' : 'play on finish')
    this.csvPlayer = new CsvSequencePlayer({
      adapter: this.adapter,
      loadMotion: queue
        ? (unit) => callBackground('getPackedUnitMotion', unit.motionUrl).then(decodePackedMotion)
        : (unit) => callBackground('getUnitMotion', unit.motionUrl),
      speed,
      fingerspellingSpeed,
    })
    this.adapter.setPlaybackRate(speed)
    this.overlay.update({ playbackMode: 'play-together', rate: speed })
    this.bindVideoEvents()
    this.syncAdvertisementState()
    // The avatar stops streaming while the tab is hidden; the sequence's clock must stop with it.
    if (typeof document !== 'undefined') {
      const onVisibility = () => this.csvPlayer?.setHidden(document.hidden)
      document.addEventListener('visibilitychange', onVisibility)
      this.listeners.push(() => document.removeEventListener('visibilitychange', onVisibility))
      this.csvPlayer.setHidden(document.hidden)
    }
    this.csvPlayer.setUnits(plan.units, plan.status)
    this.csvPlayer.begin()
    if (!this.video.paused && !this.video.ended) this.csvPlayer.videoPlaying()
    this.uiTimer = setInterval(() => {
      this.syncAdvertisementState()
      this.paintStatus()
    }, 250)
    return true
  }

  /** Overlay speed choice for a CSV sequence. Saved, applied immediately, never automatic. */
  async setCsvSpeed(speed) {
    const value = Number(speed)
    if (!Number.isFinite(value) || value <= 0) return
    await saveConfig({ csvSpeed: value })
    this.csvPlayer?.setSpeed(value)
    this.overlay.update({ rate: value })
    this.paintStatus()
  }

  async setCsvFingerspellingSpeed(speed) {
    const value = Number(speed)
    if (!Number.isFinite(value) || value <= 0) return
    await saveConfig({ csvFingerspellingSpeed: value })
    this.csvPlayer?.setFingerspellingSpeed(value)
    this.paintStatus()
  }

  /** Overlay summary for one polled CSV plan; true once the plan is terminal. */
  reportCsvProgress(plan) {
    const chunks = plan.units.filter((unit) => unit.csv?.kind === 'signs')
    const composed = chunks.filter((unit) => unit.motionAvailable).length
    const { notSigned } = summarizeIssues(plan.units)
    this.unsupported = notSigned
    this.overlay.update({ coverage: plan.coverage, unsupported: notSigned, fallbackUnits: 0 })
    if (plan.status === 'failed') {
      this.overlay.update({ status: 'plan-failed', detail: plan.error || 'The CSV plan failed.' })
      return true
    }
    if (isPlanTerminal(plan.status)) {
      this.overlay.update({ detail: `${composed}/${chunks.length} CSV sign chunks composed.` })
      return true
    }
    this.overlay.update({ detail: `Preparing before playback… ${composed}/${chunks.length} sign chunks ready` })
    return false
  }

  async attachScheduler(plan, generation = this.sourceGeneration) {
    const settings = config()
    if (!await this.loadAdapter(plan, generation)) return false

    // The scheduler is used exactly as the Watch page uses it; `loadMotion` routes through the
    // service worker. It is given every unit at once, those still composing marked
    // `motionPending` - see pollPlanProgress(). Every other behaviour (play/pause/seek/rate/
    // overrun) is the scheduler's own logic.
    this.scheduler = new YouTubeSignScheduler({
      media: this.media,
      avatar: this.adapter,
      units: toScheduleUnits(plan.units, plan.status),
      loadMotion: (unit) => callBackground('getUnitMotion', unit.motionUrl),
      overrunPolicy: overrunPolicyFor(settings),
      prepareMotion: (motion, unit, policy) => {
        // Called as each sign starts, with the policy it plays under.
        this.adapter?.setPlaybackRate(avatarRateFor(policy, this.media.getPlaybackRate(), config().avatarSpeed))
        // 'sync-pause' holds the video for the complete sign at the configured avatar speed.
        return policy === 'sync-pause' ? motion : {
          ...motion,
          // This is a video-caption performance, not a live microphone queue.  Fit the entire
          // composed unit to its source cue so the avatar and spoken words progress together.
          playbackTiming: { targetDurationMs: Math.max(250, unit.endMs - unit.startMs) },
        }
      },
      onSync: (detail) => {
        if (detail === 'Video resumed') this.resumedAt = Date.now()
        this.overlay.update({ detail: detail === 'In sync' ? '' : detail })
      },
    })

    this.bindVideoEvents()
    // Known before the first tick, so a pre-roll ad can never start a lesson sign.
    this.syncAdvertisementState()
    this.scheduler.start()
    // Seed the scheduler with the player's current state so a video already playing is picked up.
    this.scheduler.setPlayerState(this.video.paused ? YT_STATE.PAUSED : YT_STATE.PLAYING)
    this.adapter.setPlaybackRate(avatarRateFor(this.scheduler.overrunPolicy, this.media.getPlaybackRate(), config().avatarSpeed))

    this.syncAdvertisementState()
    this.uiTimer = setInterval(() => {
      this.syncAdvertisementState()
      this.paintStatus()
    }, 250)
    return true
  }

  /** Freeze the lesson avatar whenever YouTube swaps its stream for an advertisement. */
  syncAdvertisementState() {
    const showing = isYouTubeAdvertisement(this.video)
    if (showing === this.adShowing) return
    this.adShowing = showing
    this.scheduler?.setExternalPause(showing)
    this.csvPlayer?.setExternalPause(showing)
    log(showing ? 'advertisement started — signing paused' : 'advertisement ended — signing resumed')
  }

  /**
   * Overlay toggle. The choice is saved immediately; a running scheduler adopts it at its next
   * unit boundary, so a sign in progress is never re-timed and a hold it took is still released.
   */
  async setPlaybackMode(mode) {
    if (!PLAYBACK_MODES[mode]) return
    if (this.csvPlayer) {
      // A CSV sequence is never synchronised by pausing the video; the saved mode still applies
      // to subtitle files.
      this.overlay.update({ playbackMode: 'play-together' })
      return
    }
    const settings = await saveConfig({ playbackMode: mode })
    this.scheduler?.setOverrunPolicy(overrunPolicyFor(settings))
    this.overlay.update({ playbackMode: mode })
    log('playback mode', mode)
  }

  /** Change the subtitle avatar's rate without changing the YouTube video speed. */
  async setAvatarSpeed(speed) {
    const value = Number(speed)
    if (![0.5, 0.75, 1, 1.25, 1.5, 2].includes(value)) return
    const settings = await saveConfig({ avatarSpeed: value })
    this.overlay.update({ avatarSpeed: value })
    if (this.scheduler && this.media && !this.csvPlayer) {
      this.adapter?.setPlaybackRate(avatarRateFor(this.scheduler.overrunPolicy, this.media.getPlaybackRate(), settings.avatarSpeed))
    }
  }

  bindVideoEvents() {
    const add = (target, name, handler) => {
      target.addEventListener(name, handler)
      this.listeners.push(() => target.removeEventListener(name, handler))
    }

    for (const name of WATCHED_EVENTS) {
      add(this.video, name, () => {
        if (this.csvPlayer) {
          // CSV order is independent of the video clock: seeking, buffering and speed changes
          // never move or re-time it. Only play/pause/end matter, and the end never stops it.
          if (name === 'playing') this.csvPlayer.videoPlaying()
          else if (name === 'pause') this.csvPlayer.videoPaused({ ended: this.video.ended })
          else if (name === 'ended') this.csvPlayer.videoEnded()
          else if (name === 'ratechange') this.overlay.update({ rate: this.csvPlayer.speed })
          return
        }
        // Browsers can emit pause at natural end as well as ended. Treat that pause as
        // end-of-video so queued signing can continue instead of freezing.
        if (name === 'pause' && this.video.ended) {
          this.scheduler?.setPlayerState(YT_STATE.ENDED)
          return
        }
        if (name === 'ratechange') {
          const rate = this.media.getPlaybackRate()
          // Sync and pause uses a fixed avatar speed; video speed remains the viewer's choice.
          this.adapter?.setPlaybackRate(avatarRateFor(this.scheduler?.overrunPolicy, rate, config().avatarSpeed))
          this.overlay.update({ rate })
          return
        }
        if (name === 'seeking') {
          // The viewer's seek (not Signora's own snap-back to a caption boundary): drop the sign
          // from the old position even when the jump is too short to show in media time alone.
          if (!this.media.consumeExtensionSeek()) this.scheduler?.noteSeek()
          return
        }
        if (name === 'seeked') {
          // Not forwarded as a state: the scheduler detects the jump in tick() and resyncs.
          // See media/youtube-media.js for why.
          return
        }
        if (name === 'pause' && !this.media.isPausedByExtension()) {
          this.media.noteExternalPause()
        }
        const state = videoEventToPlayerState(name)
        if (state !== null) this.scheduler?.setPlayerState(state)
      })
    }

    // YouTube is a SPA: navigating to another video reuses the same <video> element.
    const onNavigate = () => {
      const current = videoId()
      if (current && current !== this.videoId) {
        log('navigated to', current, '- restarting session')
        this.restart()
      }
    }
    add(window, 'yt-navigate-finish', onNavigate)
    add(window, 'popstate', onNavigate)
  }

  /**
   * The word being fingerspelled on screen at this moment, for the bubble above the avatar, or
   * null while it performs an ordinary sign, holds, waits or rests.
   */
  spelledWordNow() {
    if (this.adShowing) return null
    if (this.csvPlayer) return spelledWordAt(this.csvPlayer.performingUnit)
    const active = this.scheduler?.active
    if (!active) return null
    const unit = this.allUnits.find((entry) => entry.id === active.id) ?? active
    return spelledWordAt(unit, this.adapter?.snapshot?.().activeOccurrence)
  }

  /**
   * Translate the live media/adapter/plan state into the overlay's status line.
   *
   * The caption and glosses shown are those of the unit the avatar is actually signing (or is
   * held or waiting for), so they stay with the sign even when Play together is running behind
   * the video. With nothing being signed they come from `describeReadiness` against
   * `this.allUnits`, the full timestamped unit list, so a caption still composing reads
   * "buffering" instead of showing nothing.
   */
  paintStatus() {
    if (this.csvPlayer && this.adapter) {
      this.paintCsvStatus()
      return
    }
    if (!this.scheduler || !this.adapter) return
    if (this.adShowing) {
      this.overlay.update({
        status: 'advertisement', caption: 'Advertisement — signing paused', glosses: [],
        activeGloss: null, unitStatus: null, fingerspelledWords: [], spelledWord: null,
      })
      return
    }
    const snapshot = this.adapter.snapshot?.() ?? {}
    const mediaMs = this.media.getCurrentTime() * 1000
    const readiness = describeReadiness(
      mediaMs, this.allUnits, this.readyIds, this.planStatusValue, config().lookaheadUnits,
    )
    const signing = this.scheduler.signingUnit
    const status = playbackStatus({
      policy: this.scheduler.overrunPolicy,
      autoPaused: Boolean(this.scheduler.autoPaused),
      buffering: Boolean(this.scheduler.bufferingUnit),
      waiting: Boolean(this.scheduler.waitingUnit),
      active: this.scheduler.active,
      avatarPlaying: Boolean(snapshot.playing) && !snapshot.paused,
      videoPaused: Boolean(this.video?.paused) && !this.scheduler.drainAtEnd,
      videoEnded: Boolean(this.video?.ended),
      mediaMs,
      resumedAgoMs: Date.now() - this.resumedAt,
      readiness: readiness.state,
    })

    const patch = {
      status, progress: snapshot.progress ?? 0, rate: this.media.getPlaybackRate(),
      modePending: this.scheduler.pendingPolicy !== null, spelledWord: this.spelledWordNow(),
    }
    const shown = signing
      ? this.allUnits.find((unit) => unit.id === signing.id) ?? signing
      : readiness.unit ?? readiness.units?.[0] ?? null
    if (shown) {
      patch.caption = shown.text || ''
      patch.glosses = shown.glosses || []
      // Highlight only while that unit's own motion is on screen.
      patch.activeGloss = (signing ? this.scheduler.active === signing : Boolean(readiness.unit))
        ? snapshot.activeGloss ?? null : null
      patch.unitStatus = shown.status
      patch.fingerspelledWords = shown.fingerspelledWords || []
    } else {
      // Do not leave an old caption on screen once no unit is being shown.
      Object.assign(patch, { caption: '', glosses: [], activeGloss: null,
        unitStatus: null, fingerspelledWords: [] })
    }
    this.overlay.update(patch)

    if (this.adapterKind === 'mock') {
      this.overlay.renderMock({
        activeGloss: snapshot.activeGloss, playing: snapshot.playing, paused: snapshot.paused,
      })
    }
  }

  /** Overlay state for a CSV sequence: which steps are being signed, not which caption is due. */
  paintCsvStatus() {
    if (this.adShowing) {
      this.overlay.update({
        status: 'advertisement', caption: 'Advertisement — signing paused', glosses: [],
        activeGloss: null, unitStatus: null, fingerspelledWords: [], spelledWord: null,
      })
      return
    }
    const snapshot = this.csvPlayer.snapshot()
    const view = describeCsv(snapshot)
    const avatar = this.adapter.snapshot?.() ?? {}
    const patch = {
      status: view.status, caption: view.caption, glosses: view.glosses,
      fingerspelledWords: view.fingerspelledWords, unitStatus: null, csv: view.csv,
      rate: snapshot.speed, modePending: false,
      progress: snapshot.itemCount ? Math.min(1, snapshot.index / snapshot.itemCount) : 0,
      activeGloss: snapshot.state === 'signing' ? avatar.activeGloss ?? null : null,
      spelledWord: this.spelledWordNow(),
    }
    // A plan that failed for any reason other than missing recordings still has to say so.
    if (this.planStatusValue === 'failed' && !['blocked', 'error'].includes(snapshot.state)) {
      patch.status = 'plan-failed'
    }
    if (view.detail) patch.detail = view.detail
    this.overlay.update(patch)
    if (this.adapterKind === 'mock') {
      this.overlay.renderMock({ activeGloss: avatar.activeGloss, playing: avatar.playing, paused: avatar.paused })
    }
  }

  // --- manual fallback ---------------------------------------------------------------------

  /**
   * Honest fallback when YouTube will not release its timed text: let the user supply the same
   * SRT/VTT the Watch page accepts. Everything downstream is identical, so the scheduler, pause,
   * seek, speed and overrun behaviour stay fully testable.
   */
  pickSubtitleFile() {
    const input = document.createElement('input')
    input.type = 'file'
    input.accept = '.vtt,.srt,.csv,text/vtt,application/x-subrip,text/csv'
    input.style.display = 'none'
    input.addEventListener('change', async () => {
      const file = input.files?.[0]
      input.remove()
      if (!file) return
      try {
        const text = await file.text()
        const csv = /\.csv$/i.test(file.name)
        // A .srt/.vtt goes to the backend unchanged; a JSON3/XML dump is converted first. A CSV
        // play order is sent byte-for-byte: its rows are the exact signing sequence.
        const trimmed = text.trimStart()
        const vtt = !csv && (trimmed.startsWith('{') || trimmed.startsWith('<'))
          ? timedTextToVtt(text).vtt
          : text
        // Stops any running sequence or scheduler before the new file is even sent.
        this.teardownScheduler()
        const filename = csv ? 'play-order.csv' : 'captions.vtt'
        this.manualSubtitle = { videoId: this.videoId, name: file.name, text: vtt, filename }
        this.overlay.update({
          subtitleSource: { kind: 'manual', name: file.name },
          subtitleError: '',
          detail: `Using local file ${file.name}`,
        })
        await this.buildPlan(vtt, { filename })
      } catch (error) {
        this.overlay.update({ status: 'plan-failed', detail: error.message })
      }
    })
    document.documentElement.appendChild(input)
    input.click()
  }

  // --- teardown ----------------------------------------------------------------------------

  teardownScheduler() {
    this.sourceGeneration += 1
    this.lateCaptionOff?.()
    this.lateCaptionOff = null
    if (this.uiTimer) { clearInterval(this.uiTimer); this.uiTimer = null }
    this.scheduler?.stop()
    this.scheduler = null
    // Stops the CSV sequence for good: no further chunk, pause timer or late download can act.
    this.csvPlayer?.stop()
    this.csvPlayer = null
    this.pendingAdapter?.destroy?.()
    this.pendingAdapter = null
    this.overlay?.update({ csv: null, spelledWord: null })
    this.adapter?.destroy?.()
    this.adapter?.clear?.()
    this.adapter = null
    for (const off of this.listeners.splice(0)) off()
    // Cutting planId stops any in-flight pollPlanProgress loop on its next iteration.
    this.planId = null
    this.allUnits = []
    this.readyIds = new Set()
    this.planStatusValue = 'pending'
  }

  async restart() {
    this.teardownScheduler()
    this.videoId = videoId()
    this.lastVtt = ''
    this.overlay.update({
      status: 'idle', caption: '', glosses: [], activeGloss: null, unitStatus: null, fingerspelledWords: [],
      progress: 0, coverage: null, unsupported: [], fallbackUnits: 0, detail: '',
      subtitleSource: null, subtitleError: '',
    })
    this.video = await waitForVideo()
    if (this.video) this.media = createYouTubeMedia(this.video)
    await this.prepare()
  }

  /**
   * Optional convenience: save the captions actually used to a local file. Never required for
   * playback - everything stays in memory and is sent straight to the backend.
   */
  downloadCaptions() {
    if (!this.lastVtt) return
    const csv = /\.csv$/i.test(this.manualSubtitle?.filename || '') && this.manualSubtitle?.text === this.lastVtt
    const blob = new Blob([this.lastVtt], { type: csv ? 'text/csv' : 'text/vtt' })
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = `${this.videoId || 'captions'}.${csv ? 'csv' : 'vtt'}`
    document.documentElement.appendChild(link)
    link.click()
    link.remove()
    setTimeout(() => URL.revokeObjectURL(url), 2000)
  }

  destroy() {
    this.destroyed = true
    this.teardownScheduler()
    this.bridge?.destroy()
    this.overlay?.destroy()
  }
}

export async function boot() {
  if (window.__signoraSession) return window.__signoraSession
  const session = new SignoraSession()
  window.__signoraSession = session
  try {
    await session.start()
  } catch (error) {
    warn('session failed to start', error)
  }
  return session
}
