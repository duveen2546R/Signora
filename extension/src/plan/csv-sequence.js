/**
 * Ordered playback of a CSV play-order plan (backend/app/services/play_order_csv.py).
 *
 * A CSV plan is a reviewer's exact signing script, not captions: it is played step by step in
 * file order, never against the video's clock. So it deliberately does not use
 * YouTubeSignScheduler. Its rules:
 *
 *   - Units play strictly in ordinal order. Nothing is skipped, reordered or substituted: a unit
 *     still composing is waited for, and one the backend could not prepare (a missing recording,
 *     a rejected composition) blocks the sequence with a visible reason.
 *   - A pause unit holds the avatar for its `pauseMs` of wall-clock time (0.5 s for a word pause,
 *     0 ms for a phrase pause). The chosen signing speed scales motion only, never a pause.
 *   - Play together only: the video is never paused or seeked for the avatar. When the avatar
 *     falls behind it keeps going, in order, including after the video has ended.
 *   - The viewer can pause and resume it; a YouTube pause freezes it too (until the video ends),
 *     and an advertisement freezes it.
 *   - Only the current chunk and a small look-ahead are held in memory.
 *
 * Two ways of driving the avatar, chosen by what the adapter supports:
 *
 *   - Queue (the Unity host page, `adapter.supportsQueue()`): chunks and the 0.5 s fingerspelling
 *     holds are queued on the avatar ahead of time, in order, and the avatar hands from one to the
 *     next inside a single animation frame. Nothing waits for a `finished` round trip, so a chunk
 *     boundary is not a pause. Each chunk carries its speed class ('sign' or 'fingerspelling'),
 *     holds are never scaled, and the avatar reports each entry starting and ending; those events
 *     are what move the sequence (and the overlay) forward.
 *   - Play-on-finish (any other adapter, e.g. the mock): `play` one chunk, wait for it to finish,
 *     time holds here, then `play` the next.
 *
 * Framework-free with injectable clock and timers, so it is testable in plain Node.
 */

export const CSV_PLAN_KIND = 'csv-play-order'

let playerCount = 0
export const CSV_SPEEDS = [0.5, 0.75, 1, 1.25, 1.5, 1.75, 2, 2.25, 2.5, 2.75, 3]

const BLOCKING_STATUSES = new Set(['unsupported', 'motion-rejected', 'csv-blocked'])

export function isCsvPlan(plan) {
  return plan?.kind === CSV_PLAN_KIND
}

/** Plan units in play order, with what each one does. */
export function csvItems(units) {
  return [...(units ?? [])]
    .filter((unit) => unit.csv)
    .sort((a, b) => a.ordinal - b.ordinal)
    .map((unit) => ({
      unit,
      kind: unit.csv.kind === 'pause' ? 'pause' : 'signs',
      pauseMs: unit.csv.kind === 'pause' ? Math.max(0, Number(unit.csv.pauseMs) || 0) : 0,
    }))
}

/** Units that stop the sequence, with the backend's own explanation for each. */
export function csvBlockers(units) {
  return (units ?? [])
    .filter((unit) => unit.csv && BLOCKING_STATUSES.has(unit.status))
    .sort((a, b) => a.ordinal - b.ordinal)
    .map((unit) => {
      const issue = (unit.issues ?? []).find((entry) => entry.code !== 'csv-play-order') ?? {}
      return {
        unitId: unit.id,
        status: unit.status,
        steps: unit.csv.steps ?? [],
        message: issue.message || `Steps ${(unit.csv.steps ?? []).join(', ')} cannot be played (${unit.status}).`,
      }
    })
}

/**
 * Expected sequence length at `speed`: composed motion scales with speed, pauses do not.
 * `speedFor(targetMs)` is the speed that fits the sequence into `targetMs`, or null when the
 * pauses alone exceed it. Until every chunk is composed the figures cover only those that are
 * (`complete: false`).
 */
export function csvEstimate(units, speed = 1, fingerspellingSpeed = speed) {
  const items = csvItems(units)
  const signs = items.filter((item) => item.kind === 'signs')
  const composed = signs.filter((item) => item.unit.motionAvailable)
  const motionMs = composed.reduce((total, item) => total + (Number(item.unit.motionDurationMs) || 0), 0)
  const pauseMs = items.reduce((total, item) => total + item.pauseMs, 0)
  const rate = Number(speed) > 0 ? Number(speed) : 1
  const letterRate = Number(fingerspellingSpeed) > 0 ? Number(fingerspellingSpeed) : rate
  const letterMs = composed.filter((item) => item.unit.csv.motionType === 'fingerspelling')
    .reduce((total, item) => total + (Number(item.unit.motionDurationMs) || 0), 0)
  const scaledMotionMs = (motionMs - letterMs) / rate + letterMs / letterRate
  return {
    signUnits: signs.length,
    composedUnits: composed.length,
    complete: signs.length > 0 && composed.length === signs.length,
    motionMs,
    pauseMs,
    scaledMotionMs,
    totalMs: scaledMotionMs + pauseMs,
    speedFor(targetMs) {
      const available = targetMs - pauseMs
      return available > 0 ? motionMs / available : null
    },
  }
}

export function formatDuration(ms) {
  const total = Math.max(0, Math.round(Number(ms) / 1000))
  const minutes = Math.floor(total / 60)
  return `${minutes}:${String(total % 60).padStart(2, '0')}`
}

export class CsvSequencePlayer {
  constructor({
    adapter, loadMotion, onChange = () => {}, speed = 1, fingerspellingSpeed = speed, prefetch = 2, tickMs = 40,
    queueAhead = 2, stallMs = 5000,
    now = () => performance.now(),
    setInterval: startInterval = (fn, ms) => setInterval(fn, ms),
    clearInterval: stopInterval = (id) => clearInterval(id),
    setTimeout: startTimeout = (fn, ms) => setTimeout(fn, ms),
    clearTimeout: stopTimeout = (id) => clearTimeout(id),
  }) {
    this.adapter = adapter
    this.loadMotion = loadMotion
    this.onChange = onChange
    this.speed = Number(speed) > 0 ? Number(speed) : 1
    this.fingerspellingSpeed = Number(fingerspellingSpeed) > 0 ? Number(fingerspellingSpeed) : 1
    this.prefetchCount = prefetch
    this.tickMs = tickMs
    this.now = now
    this.timers = { startInterval, stopInterval, startTimeout, stopTimeout }

    this.units = []
    this.items = []
    this.planStatus = 'pending'
    this.index = 0
    this.current = null
    this.started = false
    this.finished = false
    this.stopped = false
    this.blocked = null
    this.error = null
    this.pauseReasons = new Set()
    this.cache = new Map()
    this.generation = 0
    this.interval = null
    this.pauseTimer = null
    this.ticking = false
    this.retick = false
    // Unpaused time since the first step started: the sequence's measured running length.
    this.activeMs = 0
    this.lastTickAt = null
    this.timeline = []

    // Queue mode (see the module comment).
    this.queueMode = Boolean(adapter?.supportsQueue?.())
    // Sign chunks queued on the avatar beyond the one on screen.
    this.queueAhead = queueAhead
    // How long past an entry's expected end the avatar may go silent before that is an error.
    this.stallMs = stallMs
    // Prefixes every entry id, so an event left over from another sequence is never mistaken for
    // one of ours.
    this.token = `csv${++playerCount}-${Math.round(this.now())}`
    // Next item to queue on the avatar.
    this.sent = 0
    // An enqueue awaiting the avatar's acknowledgement; items are queued strictly one at a time.
    this.sending = false
    // entryId -> item index, for every entry queued and not yet finished on screen.
    this.outstanding = new Map()
    // The first item that could not be queued (download or avatar refusal): { index, message }.
    this.failure = null
    this.lastAvatarEventMs = 0
    this.offEntry = null
    if (this.queueMode) {
      this.offEntry = adapter.onEntry((phase, entryId) => this.#onEntry(phase, entryId))
      adapter.setRateClasses?.(this.#rateClasses())
    }
  }

  // --- inputs --------------------------------------------------------------------------------

  setUnits(units, planStatus = this.planStatus) {
    this.units = units ?? []
    this.items = csvItems(this.units)
    this.planStatus = planStatus
    this.tick()
  }

  /** Start ticking. Signing itself begins when the video plays or the viewer presses resume. */
  begin() {
    if (this.stopped || this.interval !== null) return
    this.lastTickAt = this.now()
    this.interval = this.timers.startInterval(() => this.tick(), this.tickMs)
    this.tick()
  }

  videoPlaying() {
    this.#markStarted()
    this.#setPaused('video', false)
  }

  /** A viewer pause freezes the avatar, except once the video has ended. */
  videoPaused({ ended = false } = {}) {
    if (ended) return this.videoEnded()
    if (this.started) this.#setPaused('video', true)
  }

  /** The video finishing never stops the sequence: the rest is signed after it. */
  videoEnded() {
    this.#setPaused('video', false)
  }

  /** Overlay Pause. */
  pauseByUser() {
    if (!this.started) return
    this.#setPaused('user', true)
  }

  /** Overlay Resume (or Start): signs now, even if the video is paused or has ended. */
  resumeByUser() {
    this.#markStarted()
    this.pauseReasons.delete('video')
    this.#setPaused('user', false)
  }

  #markStarted() {
    if (this.started) return
    this.started = true
    this.lastTickAt = this.now()
  }

  toggleByUser() {
    if (this.isPaused() || !this.started) this.resumeByUser()
    else this.pauseByUser()
  }

  /** YouTube advertisement on screen. */
  setExternalPause(paused) {
    this.#setPaused('ad', Boolean(paused))
  }

  setSpeed(speed) {
    const value = Number(speed)
    if (!Number.isFinite(value) || value <= 0) return
    this.speed = value
    if (this.queueMode) this.adapter.setRateClasses?.(this.#rateClasses())
    else if (this.current?.kind === 'motion' && this.current.unit.csv.motionType !== 'fingerspelling') this.adapter?.setPlaybackRate?.(value)
    this.#emit()
  }

  setFingerspellingSpeed(speed) {
    const value = Number(speed)
    if (!Number.isFinite(value) || value <= 0) return
    this.fingerspellingSpeed = value
    if (this.queueMode) this.adapter.setRateClasses?.(this.#rateClasses())
    else if (this.current?.kind === 'motion' && this.current.unit.csv.motionType === 'fingerspelling') this.adapter?.setPlaybackRate?.(value)
    this.#emit()
  }

  /** Signing pauses while the avatar is out of view, as the avatar itself does. */
  setHidden(hidden) {
    this.#setPaused('hidden', Boolean(hidden))
  }

  #rateClasses() {
    return { sign: this.speed, fingerspelling: this.fingerspellingSpeed }
  }

  /** The speed class a sign chunk plays at. */
  static rateClassOf(unit) {
    return unit?.csv?.motionType === 'fingerspelling' ? 'fingerspelling' : 'sign'
  }

  /**
   * The avatar refused or failed the chunk it was given. Stop here, naming the steps, rather than
   * letting its `isPlaying() === false` be mistaken for a completed chunk and skipping it.
   */
  failCurrent(message = 'the avatar could not play it') {
    // In queue mode a refusal arrives on the enqueue's own acknowledgement instead.
    if (this.queueMode || this.stopped || this.error || this.current?.kind !== 'motion') return
    this.error = `Steps ${this.current.unit.csv.steps.join(', ')} were not signed: ${message}`
    this.current = null
    this.adapter?.resetToIdle?.()
    this.#emit()
  }

  /** The adapter reported its motion finished: advance now rather than on the next tick. */
  notify() {
    Promise.resolve().then(() => this.tick())
  }

  /** Stop for good: used when the plan is replaced, the file changes or the session ends. */
  stop() {
    if (this.stopped) return
    this.stopped = true
    this.generation += 1
    if (this.interval !== null) this.timers.stopInterval(this.interval)
    this.interval = null
    this.#clearPauseTimer()
    this.cache.clear()
    this.current = null
    this.offEntry?.()
    this.offEntry = null
    this.outstanding.clear()
    // Queue mode drops everything queued but keeps the pose reached rather than snapping away.
    if (this.queueMode) this.adapter?.clear?.()
    else this.adapter?.resetToIdle?.()
  }

  // --- state ---------------------------------------------------------------------------------

  isPaused() {
    return this.started && this.pauseReasons.size > 0
  }

  get state() {
    if (this.stopped) return 'stopped'
    if (this.error) return 'error'
    if (this.blocked) return 'blocked'
    if (this.finished) return 'finished'
    if (this.planStatus !== 'ready') return 'buffering'
    if (!this.started) return 'waiting-to-start'
    if (this.isPaused()) return 'paused'
    if (this.current?.kind === 'motion') return 'signing'
    if (this.current?.kind === 'pause') return 'pause-hold'
    return 'buffering'
  }

  /** The sign chunk on screen (including while paused mid-sign), or null during holds and waits. */
  get performingUnit() {
    return this.current?.kind === 'motion' ? this.current.unit : null
  }

  snapshot() {
    const item = this.items[Math.min(this.index, this.items.length - 1)] ?? null
    // An added fingerspelling hold has no step number, so take the largest step present.
    const lastStep = this.items.reduce((max, entry) => Math.max(max, ...(entry.unit.csv.steps ?? [])), 0)
    return {
      state: this.state,
      index: this.index,
      itemCount: this.items.length,
      unit: item?.unit ?? null,
      kind: item?.kind ?? null,
      steps: item?.unit.csv.steps ?? [],
      stepTotal: lastStep,
      speed: this.speed,
      fingerspellingSpeed: this.fingerspellingSpeed,
      activeMs: this.activeMs,
      pauseReasons: [...this.pauseReasons],
      blocked: this.blocked,
      // Chunks ahead that will stop the sequence when it reaches them.
      upcomingBlockers: csvBlockers(this.units),
      error: this.error,
      cachedMotions: this.cache.size,
      mode: this.queueMode ? 'queue' : 'play-on-finish',
      queuedEntries: this.outstanding.size,
      estimate: csvEstimate(this.units, this.speed, this.fingerspellingSpeed),
    }
  }

  // --- the sequence --------------------------------------------------------------------------

  tick() {
    if (this.stopped) return
    if (this.ticking) { this.retick = true; return }
    this.ticking = true
    try {
      do {
        this.retick = false
        this.#step()
      } while (this.retick && !this.stopped)
    } finally {
      this.ticking = false
    }
    this.#emit()
  }

  #step() {
    const at = this.now()
    const elapsed = this.lastTickAt === null ? 0 : Math.max(0, at - this.lastTickAt)
    this.lastTickAt = at

    // Known before signing starts (missing recordings are found before anything is composed):
    // nothing plays. Found later (a chunk the backend could not compose): everything before it
    // still plays in order, and the sequence stops at that chunk rather than skipping it.
    const blockers = csvBlockers(this.units)
    const reached = this.items[this.index]?.unit.id
    if (blockers.length && (!this.started || this.blocked
        || (!this.current && blockers.some((blocker) => blocker.unitId === reached)))) {
      if (!this.blocked) {
        this.blocked = blockers
        this.current = null
        this.#clearPauseTimer()
        if (this.queueMode) this.adapter?.clear?.()
        else this.adapter?.resetToIdle?.()
      } else {
        this.blocked = blockers
      }
      return
    }
    if (this.error || this.finished || !this.started) {
      this.#prefetch()
      return
    }
    // Waiting for composition up front prevents repeatedly catching the backend at a sentence
    // boundary. Motion files are still fetched with bounded look-ahead to limit memory use.
    if (this.planStatus !== 'ready') {
      this.#prefetch()
      return
    }
    if (this.isPaused()) {
      this.#prefetch()
      return
    }
    this.activeMs += elapsed

    if (this.queueMode) {
      this.#stepQueued()
      this.#prefetch()
      return
    }

    for (let guard = 0; guard <= this.items.length; guard += 1) {
      if (this.current?.kind === 'motion') {
        if (this.adapter.isPlaying()) break
        this.#finishCurrent()
        continue
      }
      if (this.current?.kind === 'pause') {
        if (this.activeMs < this.current.endsAtMs) break
        this.#clearPauseTimer()
        this.#finishCurrent()
        continue
      }

      const item = this.items[this.index]
      if (!item) {
        if (this.items.length) {
          this.finished = true
          this.finishedAtMs = this.activeMs
        }
        break
      }
      if (item.kind === 'pause') {
        this.#beginItem(item, 'pause')
        this.current.endsAtMs = this.activeMs + item.pauseMs
        if (item.pauseMs > 0) {
          // Wake exactly when the hold is over instead of up to one tick late.
          this.pauseTimer = this.timers.startTimeout(() => { this.pauseTimer = null; this.tick() }, item.pauseMs)
        }
        continue
      }

      const entry = this.cache.get(item.unit.id)
      if (item.unit.motionAvailable && !entry) {
        this.#load(item.unit)
        break
      }
      if (entry?.status === 'error') {
        this.error = `Steps ${item.unit.csv.steps.join(', ')} could not be loaded: ${entry.error}`
        this.adapter?.resetToIdle?.()
        break
      }
      if (entry?.status !== 'ready') break // still composing or downloading: wait, in order
      this.cache.delete(item.unit.id)
      try {
        this.adapter.setPlaybackRate?.(item.unit.csv.motionType === 'fingerspelling' ? this.fingerspellingSpeed : this.speed)
        this.adapter.play(entry.motion)
      } catch (error) {
        this.error = `Steps ${item.unit.csv.steps.join(', ')} could not be played: ${error.message}`
        break
      }
      this.#beginItem(item, 'motion')
      break
    }
    this.#prefetch()
  }

  #beginItem(item, kind) {
    this.current = { kind, unit: item.unit }
    this.timeline.push({ ordinal: item.unit.ordinal, kind, startMs: this.activeMs, endMs: null })
  }

  #finishCurrent() {
    const entry = this.timeline.at(-1)
    if (entry && entry.endMs === null) entry.endMs = this.activeMs
    this.current = null
    this.index += 1
  }

  #load(unit) {
    const generation = this.generation
    const entry = { status: 'loading', motion: null, error: null }
    this.cache.set(unit.id, entry)
    Promise.resolve()
      .then(() => this.loadMotion(unit))
      .then((motion) => { entry.status = 'ready'; entry.motion = motion })
      .catch((error) => { entry.status = 'error'; entry.error = error?.message || String(error) })
      .then(() => { if (generation === this.generation) this.tick() })
  }

  // --- queue mode ------------------------------------------------------------------------------

  #stepQueued() {
    if (this.outstanding.size === 0 && !this.sending && this.index < this.sent) {
      // Nothing left on the avatar: 0 ms pause markers already passed over count as reached, so a
      // blocked chunk right after one is recognised (by #step's blocker check) on the next pass.
      this.#passTo(this.sent)
      this.retick = true
    }
    if (this.failure && this.outstanding.size === 0 && !this.sending && this.sent >= this.failure.index) {
      // Everything before the failed chunk has now been performed: stop here, never skip it.
      this.#passTo(this.failure.index)
      this.error = this.failure.message
      this.current = null
      this.adapter?.clear?.()
      return
    }
    if (this.outstanding.size && this.#stalled()) {
      const item = this.items[this.index]
      this.error = `Steps ${(item?.unit.csv.steps ?? []).join(', ') || '(hold)'} were not signed: `
        + 'the avatar stopped reporting progress.'
      this.current = null
      this.outstanding.clear()
      this.adapter?.clear?.()
      return
    }
    this.#sendAhead()
    if (!this.sending && !this.failure && this.outstanding.size === 0 && this.sent >= this.items.length
        && this.items.length) {
      this.#passTo(this.items.length)
      this.current = null
      this.finished = true
      this.finishedAtMs = this.activeMs
    }
  }

  /** True when the avatar has been silent well past the end of the entry it should be showing. */
  #stalled() {
    const silentMs = this.activeMs - this.lastAvatarEventMs
    const item = this.current ? this.items[this.index] : null
    let expectedMs = 0
    if (item?.kind === 'pause') expectedMs = item.pauseMs
    else if (item) {
      const rate = CsvSequencePlayer.rateClassOf(item.unit) === 'fingerspelling' ? this.fingerspellingSpeed : this.speed
      expectedMs = (Number(item.unit.motionDurationMs) || 0) / rate
    }
    return silentMs > expectedMs * 1.5 + this.stallMs
  }

  /** Queue items on the avatar, in order, up to the look-ahead. */
  #sendAhead() {
    while (!this.sending && !this.failure && this.sent < this.items.length) {
      const index = this.sent
      const item = this.items[index]
      if (BLOCKING_STATUSES.has(item.unit.status)) return // reached by #step's blocker check
      if (item.kind === 'pause' && item.pauseMs <= 0) {
        // A pause marker that holds nothing: no entry at all, so no gap.
        this.sent += 1
        continue
      }
      if (item.kind === 'signs') {
        const queuedSigns = [...this.outstanding.values()].filter((i) => this.items[i]?.kind === 'signs').length
        if (queuedSigns > this.queueAhead) return
        const entry = this.cache.get(item.unit.id)
        if (item.unit.motionAvailable && !entry) { this.#load(item.unit); return }
        if (entry?.status === 'error') {
          this.failure = { index, message: `Steps ${item.unit.csv.steps.join(', ')} could not be loaded: ${entry.error}` }
          return
        }
        if (entry?.status !== 'ready') return // still composing or downloading: wait, in order
        this.cache.delete(item.unit.id)
        this.#enqueue(index, (options) => this.adapter.enqueueEntry(entry.motion,
          { ...options, rateClass: CsvSequencePlayer.rateClassOf(item.unit) }))
      } else {
        this.#enqueue(index, (options) => this.adapter.enqueueHold(item.pauseMs, options))
      }
    }
  }

  #enqueue(index, send) {
    const item = this.items[index]
    const entryId = `${this.token}:${index}`
    if (this.outstanding.size === 0) this.lastAvatarEventMs = this.activeMs
    // Registered before sending: the avatar can report the entry starting before it acknowledges.
    this.outstanding.set(entryId, index)
    this.sent = index + 1
    this.sending = true
    const generation = this.generation
    const refuse = (message) => {
      if (generation !== this.generation || this.stopped) return
      this.sending = false
      this.outstanding.delete(entryId)
      this.sent = Math.min(this.sent, index)
      this.failure = {
        index,
        message: item.kind === 'pause'
          ? `The hold before step ${item.unit.csv.steps[0] ?? '?'} was not performed: ${message}`
          : `Steps ${item.unit.csv.steps.join(', ')} were not signed: ${message}`,
      }
      this.tick()
    }
    let reply
    try {
      reply = send({ entryId })
    } catch (error) {
      refuse(error?.message || String(error))
      return
    }
    Promise.resolve(reply).then((result) => {
      if (generation !== this.generation || this.stopped) return
      if (!result?.ok) { refuse(result?.error || 'the avatar did not accept it'); return }
      this.sending = false
      this.tick()
    }, (error) => refuse(error?.message || String(error)))
  }

  /** The avatar started or finished one queued entry. */
  #onEntry(phase, entryId) {
    if (this.stopped || !this.outstanding.has(entryId)) return // not ours, or no longer wanted
    const index = this.outstanding.get(entryId)
    this.#settle()
    this.lastAvatarEventMs = this.activeMs
    const item = this.items[index]
    const kind = item.kind === 'pause' ? 'pause' : 'motion'
    if (phase === 'start') {
      this.#passTo(index)
      this.current = { kind, unit: item.unit, entryId }
      this.timeline.push({ ordinal: item.unit.ordinal, kind, startMs: this.activeMs, endMs: null })
    } else {
      this.outstanding.delete(entryId)
      const record = this.timeline.findLast((entry) => entry.ordinal === item.unit.ordinal && entry.endMs === null)
      if (record) record.endMs = this.activeMs
      this.index = Math.max(this.index, index + 1)
      // The next queued entry starts in this same avatar frame; show it rather than flickering
      // "buffering" until its own start event arrives.
      const next = Math.min(...this.outstanding.values())
      this.current = Number.isFinite(next)
        ? { kind: this.items[next].kind === 'pause' ? 'pause' : 'motion', unit: this.items[next].unit, predicted: true }
        : null
    }
    this.tick()
  }

  /** Move the on-screen position to `index`, logging any 0 ms pause markers passed on the way. */
  #passTo(index) {
    for (let i = this.index; i < index && i < this.items.length; i += 1) {
      const item = this.items[i]
      if (item.kind === 'pause' && item.pauseMs <= 0) {
        this.timeline.push({ ordinal: item.unit.ordinal, kind: 'pause', startMs: this.activeMs, endMs: this.activeMs })
      }
    }
    this.index = Math.max(this.index, index)
  }

  /** Fold running time up to now into activeMs. */
  #settle() {
    const at = this.now()
    if (this.started && !this.isPaused() && !this.finished && this.lastTickAt !== null) {
      this.activeMs += Math.max(0, at - this.lastTickAt)
    }
    this.lastTickAt = at
  }

  /** Keep the next few composed chunks downloaded; drop anything already passed. */
  #prefetch() {
    const upcoming = []
    // Queue mode downloads ahead of what has been queued on the avatar, not of what is on screen.
    const from = this.queueMode ? this.sent : this.index
    for (let i = from; i < this.items.length && upcoming.length < this.prefetchCount + 1; i += 1) {
      const item = this.items[i]
      if (item.kind !== 'signs') continue
      if (!this.queueMode && this.current?.kind === 'motion' && this.current.unit === item.unit) continue
      upcoming.push(item.unit)
    }
    const keep = new Set(upcoming.map((unit) => unit.id))
    for (const id of this.cache.keys()) if (!keep.has(id)) this.cache.delete(id)
    for (const unit of upcoming) {
      if (unit.motionAvailable && !this.cache.has(unit.id)) this.#load(unit)
    }
  }

  #setPaused(reason, paused) {
    const before = this.isPaused()
    if (paused) this.pauseReasons.add(reason)
    else this.pauseReasons.delete(reason)
    const after = this.isPaused()
    if (before !== after) {
      // Settle elapsed running time at the moment of the change, so a pause hold is frozen
      // exactly where it was and never counts paused time.
      const at = this.now()
      if (!before && this.lastTickAt !== null && this.started && !this.finished) {
        this.activeMs += Math.max(0, at - this.lastTickAt)
      }
      this.lastTickAt = at
      if (this.queueMode) {
        // Freezes the avatar's whole queue: mid-sign, mid-hold, or between two entries.
        this.adapter.setQueuePaused?.(after)
      } else if (this.current?.kind === 'motion') {
        if (after) this.adapter.pause?.()
        else this.adapter.resume?.()
      }
      if (!this.queueMode && this.current?.kind === 'pause') {
        this.#clearPauseTimer()
        if (!after) {
          const remaining = Math.max(0, this.current.endsAtMs - this.activeMs)
          this.pauseTimer = this.timers.startTimeout(() => { this.pauseTimer = null; this.tick() }, remaining)
        }
      }
    }
    this.tick()
  }

  #clearPauseTimer() {
    if (this.pauseTimer !== null) this.timers.stopTimeout(this.pauseTimer)
    this.pauseTimer = null
  }

  #emit() {
    try {
      this.onChange(this.snapshot())
    } catch {
      // A display error must never stop the sequence.
    }
  }
}

const CSV_STATUS = {
  'waiting-to-start': 'csv-waiting',
  signing: 'csv-signing',
  'pause-hold': 'csv-pause-hold',
  buffering: 'csv-buffering',
  paused: 'csv-paused',
  finished: 'csv-finished',
  blocked: 'csv-blocked',
  error: 'csv-error',
  stopped: 'idle',
}

function stepsText(steps, total) {
  if (!steps?.length) return ''
  const first = steps[0]
  const last = steps.at(-1)
  return `${first === last ? `Step ${first}` : `Steps ${first}–${last}`} of ${total}`
}

/**
 * Overlay text for one CSV player snapshot. Pure, so every state's wording is testable. Speed is
 * only ever described here, never chosen: the estimate says what the viewer's own choice gives.
 * Natural recorded speed (1×) is the default, so an interpreter sees the signs as recorded.
 */
export function describeCsv(snapshot) {
  const { state, unit, kind, steps, stepTotal, index, itemCount, activeMs, estimate } = snapshot
  const speed = Number(snapshot.speed) || 1
  const fingerspellingSpeed = Number(snapshot.fingerspellingSpeed) || speed
  const status = CSV_STATUS[state] ?? 'idle'

  let progressText
  if (state === 'finished') {
    progressText = `All ${stepTotal} steps signed in ${formatDuration(activeMs)} at ${speed.toFixed(2)}× normal, ${fingerspellingSpeed.toFixed(2)}× fingerspelling`
  } else {
    // A pause unit's text says what it is for, e.g. "Hold 0.5 s after NOUN fingerspelling (...)".
    const where = kind === 'pause'
      ? unit?.text || (unit?.csv?.pauseMs ? `Hold ${(unit.csv.pauseMs / 1000).toFixed(1)} s` : 'No hold')
      : stepsText(steps, stepTotal)
    progressText = [where, itemCount ? `chunk ${Math.min(index + 1, itemCount)}/${itemCount}` : '',
      `elapsed ${formatDuration(activeMs)}`].filter(Boolean).join(' · ')
  }

  const partial = estimate.complete ? '' : ` (${estimate.composedUnits}/${estimate.signUnits} chunks composed so far)`
  const estimateText = estimate.composedUnits
    ? `Estimated length at ${speed.toFixed(2)}× normal, ${fingerspellingSpeed.toFixed(2)}× fingerspelling: ${formatDuration(estimate.totalMs)} = signing `
      + `${formatDuration(estimate.scaledMotionMs)} + pauses ${(estimate.pauseMs / 1000).toFixed(1)} s${partial}.`
      + (speed > 1 || fingerspellingSpeed > 1 ? ' Faster than recorded speed: check that signs stay readable.' : '')
    : 'Estimate appears once the first chunk is composed.'

  const blockers = state === 'blocked' ? snapshot.blocked ?? [] : snapshot.upcomingBlockers ?? []
  let detail = ''
  if (state === 'error') detail = snapshot.error
  else if (blockers.length) {
    detail = `${state === 'blocked' ? 'CSV playback blocked' : 'The sequence will stop at'}: `
      + blockers.map((blocker) => blocker.message).join(' ')
  }

  return {
    status,
    caption: unit && kind === 'signs' ? unit.text || '' : '',
    glosses: unit && kind === 'signs' ? unit.glosses || [] : [],
    fingerspelledWords: unit && kind === 'signs' ? unit.fingerspelledWords || [] : [],
    detail,
    csv: {
      progressText,
      toggleLabel: state === 'waiting-to-start' ? 'Start signing' : state === 'paused' ? 'Resume signing' : 'Pause signing',
      toggleDisabled: ['finished', 'blocked', 'error', 'stopped'].includes(state),
      speed,
      fingerspellingSpeed,
      estimateText,
    },
  }
}
