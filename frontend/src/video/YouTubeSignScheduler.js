export const YT_STATE = { ENDED: 0, PLAYING: 1, PAUSED: 2, BUFFERING: 3, CUED: 5 }

// 'continue': video and avatar run together and the video is never paused for the avatar.
// 'pause': pause only when a sign overruns its cue.
// 'sync-pause': pause the video at the exact start of every unit, wait for its motion if it is
// still composing, play the whole sign, and resume the video only when the avatar finishes.
//
// In every policy a unit the video reaches by ordinary playback is owed a sign: one the video
// passes while the avatar is still busy, or while its motion is still composing (`motionPending`),
// is signed late, in order, never skipped. Only a seek (or starting mid-video) moves the schedule
// past units, and only a 'sync-pause' unit whose hold the viewer overrode is ever left behind.
export const OVERRUN_POLICIES = ['continue', 'pause', 'sync-pause']

// In 'sync-pause' a pause that lands later than this past the unit's start is snapped back to it.
const SNAP_TOLERANCE_MS = 40
// Media time that moves this far from what the wall clock predicts is a seek.
const SEEK_DRIFT_MS = 750
// ... or this far, when the page has reported a seek (`noteSeek`) the drift alone would miss.
const NOTED_SEEK_DRIFT_MS = 150
// After an advertisement the player restores the lesson stream; its clock is not trusted until then.
const AD_SETTLE_MS = 500

/** How long a composed motion lasts at its natural speed, or 0 when it does not say. */
function naturalDurationMs(motion) {
  const frames = Number(motion?.frameCount)
  const fps = Number(motion?.fps)
  return Number.isFinite(frames) && Number.isFinite(fps) && fps > 0 ? (frames / fps) * 1000 : 0
}

export default class YouTubeSignScheduler {
  constructor({ media, avatar, units, loadMotion, onUnit, onSync, now = () => performance.now(),
    overrunPolicy = 'pause', prepareMotion = (motion) => motion, maxHoldMs = 60000 }) {
    this.media = media
    this.avatar = avatar
    this.units = [...units].sort((a, b) => a.startMs - b.startMs)
    this.loadMotion = loadMotion
    this.onUnit = onUnit
    this.onSync = onSync
    this.now = now
    this.overrunPolicy = overrunPolicy
    this.prepareMotion = prepareMotion
    this.maxHoldMs = maxHoldMs
    this.pendingPolicy = null
    this.index = 0
    this.active = null
    this.autoPaused = false
    // YouTube advertisements reuse the lesson's <video> element but have an unrelated clock.
    // Preserve the lesson plan and freeze the exact avatar frame until content returns.
    this.externalPaused = false
    this.heldUnit = null
    this.holdStartedMs = null
    // The watchdog's allowance for the sign being held for: maxHoldMs on top of its own length.
    this.holdBudgetMs = maxHoldMs
    this.overriddenUnit = null
    this.boundaryTimer = null
    // False until the schedule has been placed at the video's position (first tick, or a seek).
    this.positioned = false
    this.adSettleUntil = null
    this.seekNoted = false
    this.drainAtEnd = false
    this.playerState = YT_STATE.CUED
    this.cache = new Map()
    this.lastMediaMs = null
    this.lastWallMs = null
    this.generation = 0
    this.timer = null
  }

  start() {
    if (this.timer === null) this.timer = setInterval(() => this.tick(), 100)
    this.tick()
  }

  stop() {
    if (this.timer !== null) clearInterval(this.timer)
    this.timer = null
    this._clearBoundaryTimer()
    this.generation += 1
    this.avatar.resetToIdle?.()
    // Never leave the video held by a pause the scheduler took.
    if (this.autoPaused) this._release()
  }

  /** Switch policy at the next unit boundary, so a sign in progress is never cut or re-timed. */
  setOverrunPolicy(policy) {
    if (!OVERRUN_POLICIES.includes(policy)) throw new Error(`unknown overrun policy: ${policy}`)
    this.pendingPolicy = policy
    if (!this.active) this._applyPendingPolicy()
  }

  /** Pause all lesson scheduling while YouTube is playing an advertisement. */
  setExternalPause(paused) {
    const next = Boolean(paused)
    if (this.externalPaused === next) return
    this.externalPaused = next
    this._clearBoundaryTimer()
    if (next) {
      this.avatar.pause?.()
      this.onSync?.('Advertisement playing — signing paused')
    } else {
      // Ad media time is not lesson media time; do not mistake the swap for a viewer seek, and
      // schedule nothing until the player has had a moment to restore the lesson's position.
      this.lastMediaMs = this._mediaMs()
      this.lastWallMs = this.now()
      this.adSettleUntil = this.now() + AD_SETTLE_MS
      if (this.playerState === YT_STATE.PLAYING && !this.autoPaused) this.avatar.resume?.()
      this.onSync?.('Advertisement ended')
    }
  }

  /** Follow the media's own advertisement probe, when it has one, before trusting its clock. */
  _syncAdvertisement() {
    const showing = this.media.isAdvertisement?.()
    if (typeof showing === 'boolean') this.setExternalPause(showing)
  }

  /**
   * The page saw the viewer seek. Seeks are also detected from the media clock alone, but only
   * past SEEK_DRIFT_MS; this catches a short one, so no sign from the old position plays on.
   */
  noteSeek() {
    // YouTube can emit seeking while switching the shared video element into or out of an ad.
    // Those events do not represent a viewer seeking the lesson and must not clear its queue.
    this._syncAdvertisement()
    if (this.externalPaused || this.adSettleUntil !== null) return
    this.drainAtEnd = false
    this.seekNoted = true
  }

  /**
   * Merge fresh unit data (e.g. a unit whose motion just finished composing) into the schedule.
   * Known units are updated in place so `active`/`heldUnit` keep their identity; new ones are
   * inserted in start order without moving the unit the schedule is currently on.
   */
  updateUnits(units) {
    const current = this.units[this.index] ?? null
    const byId = new Map(this.units.map((unit) => [unit.id, unit]))
    for (const unit of units) {
      if (byId.has(unit.id)) Object.assign(byId.get(unit.id), unit)
      else this.units.push(unit)
    }
    this.units.sort((a, b) => a.startMs - b.startMs)
    if (current) this.index = this.units.indexOf(current)
  }

  /** The unit the video is held at while its motion is still being composed, if any. */
  get bufferingUnit() {
    return this.autoPaused && this.heldUnit && this.heldUnit !== this.active ? this.heldUnit : null
  }

  /** A unit the video has reached whose motion is still composing; the avatar waits for it. */
  get waitingUnit() {
    if (this.active || this.lastMediaMs === null) return null
    const unit = this.units[this.index]
    return unit && unit.motionPending && unit.startMs <= this.lastMediaMs ? unit : null
  }

  /** The unit the avatar is signing, or will sign as soon as it is composed. */
  get signingUnit() {
    return this.active ?? this.bufferingUnit ?? this.waitingUnit
  }

  _applyPendingPolicy() {
    if (this.pendingPolicy === null) return
    this.overrunPolicy = this.pendingPolicy
    this.pendingPolicy = null
    // Only 'sync-pause' holds the video for a sign that is still composing; another mode never
    // keeps that hold.
    if (this.overrunPolicy !== 'sync-pause' && !this.active) {
      if (this.autoPaused) {
        this._release()
        this.onSync?.('Video resumed')
      }
      this.heldUnit = null
      this.overriddenUnit = null
    }
  }

  /** The avatar must not move: an advertisement, or a pause or stall Signora did not cause. */
  _avatarFrozen() {
    return this.externalPaused || (!this.autoPaused && !this.drainAtEnd
      && (this.playerState === YT_STATE.PAUSED || this.playerState === YT_STATE.BUFFERING))
  }

  _mediaMs() {
    return Number(this.media.getCurrentTime?.() ?? 0) * 1000
  }

  _hold(message, unit = this.active) {
    this.autoPaused = true
    this.heldUnit = unit
    this.holdStartedMs = this.now()
    this.media.pauseVideo()
    this.avatar.resume?.()
    this.onSync?.(message)
  }

  _release() {
    this.autoPaused = false
    this.holdStartedMs = null
    try {
      this.media.playVideo()
    } catch {
      // A player torn down during stop() cannot be resumed; there is nothing left to hold.
    }
  }

  setPlayerState(state) {
    // An advertisement's own player events must never be read as the lesson's.
    this._syncAdvertisement()
    // The viewer pressed play while the scheduler held the video: their choice wins, and the
    // held unit is not paused again.
    if (state === YT_STATE.PLAYING && this.autoPaused) {
      this.autoPaused = false
      this.holdStartedMs = null
      this.overriddenUnit = this.heldUnit
    }
    this.playerState = state
    if (this.externalPaused) {
      // YouTube emits normal player events while it swaps ad creatives. None of them should
      // restart the lesson avatar until the ad marker itself disappears.
      this.avatar.pause?.()
      this.lastMediaMs = Number(this.media.getCurrentTime?.() ?? 0) * 1000
      this.lastWallMs = this.now()
      return
    }
    const durationMs = Number(this.media.getDuration?.() ?? 0) * 1000
    if (this.overrunPolicy === 'continue' && state === YT_STATE.PAUSED && durationMs > 0
        && this._mediaMs() >= Math.max(0, durationMs - 3000)) {
      this.drainAtEnd = true
    } else if (state === YT_STATE.PLAYING) {
      this.drainAtEnd = false
    }
    if (state === YT_STATE.PLAYING) this.avatar.resume?.()
    if ((state === YT_STATE.PAUSED && !this.autoPaused && !this.drainAtEnd)
        || (state === YT_STATE.BUFFERING && !this.autoPaused)) {
      this.avatar.pause?.()
    }
    if (state === YT_STATE.PAUSED && this.autoPaused) this.avatar.resume?.()
    if (state === YT_STATE.ENDED) this.avatar.resume?.()
    if (this.drainAtEnd) this.avatar.resume?.()
    this.lastMediaMs = Number(this.media.getCurrentTime?.() ?? 0) * 1000
    this.lastWallMs = this.now()
  }

  _prefetch() {
    // The next two units that have motion; units still composing do not use up the look-ahead.
    for (const unit of this.units.slice(this.index).filter((u) => u.motionAvailable).slice(0, 2)) {
      if (this.cache.has(unit.id)) continue
      const promise = Promise.resolve(this.loadMotion(unit)).catch((error) => ({ loadError: error }))
      this.cache.set(unit.id, promise)
    }
  }

  async _launch(unit) {
    const generation = this.generation
    this.onSync?.('Preparing sign')
    try {
      if (!this.cache.has(unit.id)) this.cache.set(unit.id, Promise.resolve(this.loadMotion(unit)))
      const motion = await this.cache.get(unit.id)
      if (motion?.loadError) throw motion.loadError
      if (generation !== this.generation || this.active) return
      const prepared = this.prepareMotion(motion, unit, this.overrunPolicy)
      this.avatar.play(prepared)
      this.active = unit
      // The watchdog allows for the whole sign, at the slowest speed it can play at here.
      const rate = this.overrunPolicy === 'sync-pause' ? 1
        : Math.min(1, Number(this.media.getPlaybackRate?.() ?? 1) || 1)
      this.holdBudgetMs = this.maxHoldMs + naturalDurationMs(prepared) / rate
      this.onSync?.('Signing')
      if (this.overrunPolicy === 'sync-pause' && this.playerState === YT_STATE.PLAYING
          && this.heldUnit !== unit && this.overriddenUnit !== unit) {
        this._holdAt(unit, 'Video paused while the avatar signs', this._mediaMs())
      }
      // ...and it times the sign, not the wait for it to be composed.
      if (this.autoPaused) this.holdStartedMs = this.now()
      // Started while the viewer has paused, the video is stalling or an ad plays: the sign waits
      // frozen on its first frame and moves only when the lesson does.
      if (this._avatarFrozen()) this.avatar.pause?.()
    } catch (error) {
      if (generation === this.generation) {
        this.index += 1
        // A unit that cannot play must not keep the video held at its start.
        if (this.autoPaused && this.heldUnit === unit) this._release()
        if (this.heldUnit === unit) this.heldUnit = null
        this.onSync?.(`Motion unavailable: ${error.message}`)
      }
    }
  }

  /**
   * 'sync-pause' at a unit boundary: hold the video exactly at the unit's start (snapping back a
   * pause that landed late), then play the motion as soon as it is composed. A unit whose hold the
   * viewer overrode by pressing play is still signed if it becomes ready, but never held again.
   */
  _engageSync(unit, mediaMs) {
    if (this.heldUnit !== unit && this.overriddenUnit !== unit && this.playerState === YT_STATE.PLAYING) {
      this._holdAt(unit, unit.motionAvailable ? 'Video paused while the avatar signs' : 'Buffering next sign…', mediaMs)
    }
    if (unit.motionAvailable) this._launch(unit)
  }

  /** Hold the video for `unit`, put back on its start if the pause landed past it. */
  _holdAt(unit, message, mediaMs) {
    this._hold(message, unit)
    if (mediaMs - unit.startMs > SNAP_TOLERANCE_MS && this.media.seekTo) {
      this.media.seekTo(unit.startMs / 1000, true)
      this.lastMediaMs = unit.startMs
    }
  }

  /**
   * One 'sync-pause' scheduling step. Every unit the video reaches is held for and signed, however
   * late it is reached (a short caption crossed inside one tick, a backlog left by the other mode):
   * the video is put back on its start first, so the sign still matches the spoken words.
   */
  _syncStep(mediaMs) {
    if (this.active) return
    for (;;) {
      const unit = this.units[this.index]
      if (!unit) return
      const held = this.heldUnit === unit
      if (mediaMs < unit.startMs && !held) {
        this._armBoundary(unit, mediaMs)
        return
      }
      const settledWithoutMotion = !unit.motionAvailable && !unit.motionPending
      // The viewer pressed play while this unit was buffering, and its caption has now gone by.
      const abandoned = this.overriddenUnit === unit && unit.endMs <= mediaMs
      if (settledWithoutMotion || abandoned) {
        if (held && this.autoPaused) this._release()
        if (held) this.heldUnit = null
        this.index += 1
        continue
      }
      this._engageSync(unit, mediaMs)
      return
    }
  }

  /** Wake exactly when media time reaches the next unit's start, instead of up to a tick late. */
  _armBoundary(unit, mediaMs) {
    this._clearBoundaryTimer()
    if (this.timer === null || this.playerState !== YT_STATE.PLAYING) return
    const rate = Number(this.media.getPlaybackRate?.() ?? 1) || 1
    const delay = (unit.startMs - mediaMs) / rate
    if (delay > 150) return
    this.boundaryTimer = setTimeout(() => {
      this.boundaryTimer = null
      this.tick()
    }, Math.max(0, delay))
  }

  _clearBoundaryTimer() {
    if (this.boundaryTimer !== null) clearTimeout(this.boundaryTimer)
    this.boundaryTimer = null
  }

  /**
   * 'continue'/'pause': start each unit once the video reaches it, one after another. A unit the
   * video passes while the avatar is still signing, or while its motion is still composing, is
   * signed late rather than skipped.
   */
  _playStep(mediaMs) {
    if (this.active) return
    for (;;) {
      const unit = this.units[this.index]
      if (!unit || mediaMs < unit.startMs) return
      if (unit.motionAvailable) {
        this._launch(unit)
        return
      }
      if (unit.motionPending) return // composing: wait for it
      this.index += 1 // settled without motion: nothing to sign
    }
  }

  /** Start the schedule where the video already is: units over before then are not owed. */
  _position(mediaMs) {
    while (this.index < this.units.length && this.units[this.index].endMs <= mediaMs) this.index += 1
    this.positioned = true
  }

  _resync(mediaMs) {
    this.generation += 1
    this.active = null
    this.heldUnit = null
    this.overriddenUnit = null
    this._clearBoundaryTimer()
    this.avatar.resetToIdle?.()
    // The motion the video was waiting for is gone; hand playback back instead of staying paused.
    if (this.autoPaused) this._release()
    this._applyPendingPolicy()
    this.index = this.units.findIndex((unit) => unit.startMs >= mediaMs)
    if (this.index < 0) this.index = this.units.length
    this.positioned = true
    this.onSync?.('Resynced after seek')
  }

  tick() {
    const wallMs = this.now()
    // Checked before the clock is read: an ad's media time must never schedule a lesson sign.
    this._syncAdvertisement()
    const mediaMs = this._mediaMs()
    if (this.adSettleUntil !== null && wallMs >= this.adSettleUntil) this.adSettleUntil = null
    if (this.externalPaused || this.adSettleUntil !== null) {
      this.lastMediaMs = mediaMs
      this.lastWallMs = wallMs
      this.seekNoted = false
      return
    }
    const current = this.units.find((unit) => mediaMs >= unit.startMs && mediaMs < unit.endMs) ?? null
    this.onUnit?.(current)

    if (this.lastMediaMs !== null && this.lastWallMs !== null) {
      const elapsedWall = wallMs - this.lastWallMs
      const expected = this.playerState === YT_STATE.PLAYING
        ? elapsedWall * Number(this.media.getPlaybackRate?.() ?? 1) : 0
      const threshold = this.seekNoted ? NOTED_SEEK_DRIFT_MS : SEEK_DRIFT_MS
      if (Math.abs((mediaMs - this.lastMediaMs) - expected) > threshold) this._resync(mediaMs)
    }
    this.seekNoted = false
    this.lastMediaMs = mediaMs
    this.lastWallMs = wallMs

    if (this.active && this.autoPaused && this.holdStartedMs !== null
        && wallMs - this.holdStartedMs > this.holdBudgetMs) {
      // An avatar that never reports completion must not keep the video paused forever.
      this.avatar.resetToIdle?.()
    }

    if (this.active && !this.avatar.isPlaying()) {
      this.active = null
      this.heldUnit = null
      this.index += 1
      if (this.autoPaused) {
        this._release()
        this.onSync?.('Video resumed')
      } else {
        this.onSync?.('In sync')
      }
    }
    if (!this.active) this._applyPendingPolicy()

    const canHold = this.active && this.avatar.isPlaying() && !this.autoPaused
      && this.playerState === YT_STATE.PLAYING && this.heldUnit !== this.active
    if (canHold && this.overrunPolicy === 'pause' && mediaMs >= this.active.endMs) {
      this._hold('Video paused while the sign finishes')
    } else if (canHold && this.overrunPolicy === 'sync-pause') {
      // Signing began while the video was not playing (a viewer pause at the boundary); the video
      // now waits for it, back on the unit's start.
      this._holdAt(this.active, 'Video paused while the avatar signs', mediaMs)
    }

    if (!this.positioned && !this.active) this._position(mediaMs)
    // A snap-back above moved the video; schedule from where it now is.
    if (this.overrunPolicy === 'sync-pause') this._syncStep(this.lastMediaMs)
    else this._playStep(this.drainAtEnd ? Math.max(mediaMs, Number(this.media.getDuration?.() ?? 0) * 1000) : mediaMs)
    this._prefetch()
  }
}
