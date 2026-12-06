/**
 * The `window.signsure` object the avatar pages expose for a SignoraPlayer, built in one place so
 * the host page and the tests that drive it through the extension's iframe protocol use the same
 * surface. `calibrate` is supplied by the page, which owns where the calibration pose comes from.
 */
export function createSignsure(player, { calibrate } = {}) {
  return {
    calibrate: calibrate ?? ((payload) => {
      player.setCalibrationPose(payload)
      player.calibrate()
    }),
    play: (track) => player.play(track),
    enqueue: (track, sequence, tag) => player.enqueue(track, sequence, tag),
    // Ordered, gap-free queue used by the extension's CSV playback: chunks (packed or nested),
    // rate-independent holds, a speed per chunk class, and start/end events per entry.
    enqueueEntry: (track, options = {}) => {
      player.enqueue(track, null, options.tag ?? 'queued-entry', options)
      return { queued: true, entryId: options.entryId ?? null }
    },
    enqueueHold: (durationMs, options = {}) => {
      player.enqueueHold(durationMs, null, options.tag ?? 'queued-entry', options)
      return { queued: true, entryId: options.entryId ?? null }
    },
    setRateClasses: (rates) => player.setRateClasses(rates),
    capabilities: () => ({ queue: 1, packed: 1, holds: 1, rateClasses: 1 }),
    cancelQueued: (tag) => player.cancelQueued(tag),
    queuedDurationMs: () => player.queuedDurationMs(),
    clear: () => player.clear(),
    pause: () => player.pause(),
    resume: () => player.resume(),
    resetToIdle: () => player.resetToIdle(),
    setPlaybackRate: (rate) => player.setPlaybackRate(rate),
    isCalibrated: () => player.calibrated,
    isPlaying: () => Boolean(player.track),
  }
}
