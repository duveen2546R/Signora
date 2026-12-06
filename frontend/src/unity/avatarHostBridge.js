/**
 * Pure message-relay logic for the Unity avatar host page (`frontend/src/pages/AvatarHost.jsx`).
 *
 * This page is embedded as an iframe by the Signora Chrome extension
 * (`extension/src/avatar/unity-iframe.js`) so the Unity WebGL runtime can run on its own origin
 * rather than inside youtube.com's CSP. The extension and this page speak a small protocol:
 *
 *   extension -> host: { signora: 'cmd', id, method, args }
 *   host -> extension: { signora: 'ack', id, value }             (reply to one command)
 *                       { signora: 'ready' }                      (once the avatar is calibrated)
 *                       { signora: 'event', name: 'finished', playId } (SignoraPlayer.onFinished)
 *                       { signora: 'event', name: 'sign', gloss, occurrenceIndex }
 *                       { signora: 'event', name: 'entry-start' | 'entry-end', entryId }
 *                         (one queued entry - see `enqueueEntry` / `enqueueHold` - began or
 *                         finished on screen; entries hand off in the same animation frame)
 *
 * Kept framework-free and DOM-free so it is testable in plain Node: `handleCommand` takes a
 * message and a `window.signsure`-shaped object and returns the reply to send, with no side
 * effects of its own.
 */

/**
 * `window.signsure` (installed by `SignoraStage.jsx`) exposes: calibrate, play, enqueue,
 * cancelQueued, queuedDurationMs, clear, pause, resume, resetToIdle, setPlaybackRate,
 * isCalibrated, isPlaying, and the queue API used for gap-free CSV playback: enqueueEntry,
 * enqueueHold, setRateClasses, capabilities. `seek` is not among them - `SignoraPlayer` has no
 * intra-track seek. A command naming a method that does not exist is acknowledged with
 * `value: undefined` and no effect, so the extension can tell an older host page (whose
 * `capabilities` ack is empty) from one that supports the queue.
 */
export function handleCommand(message, signsure) {
  if (!message || message.signora !== 'cmd') return null
  const { id, method, args = [] } = message

  if (!signsure || typeof signsure[method] !== 'function') {
    // Unknown or unavailable method: acknowledge with no effect rather than throwing across the
    // frame boundary, so one unsupported command can never wedge the whole relay.
    return { signora: 'ack', id, value: undefined }
  }
  let value
  try {
    value = signsure[method](...args)
  } catch (error) {
    return { signora: 'ack', id, value: undefined, error: String((error && error.message) || error) }
  }
  return { signora: 'ack', id, value }
}

/** `SignoraPlayer`'s onEntryStart / onEntryEnd -> the event naming that queued entry. */
export function entryEvent(phase, entry) {
  return { signora: 'event', name: phase === 'start' ? 'entry-start' : 'entry-end', entryId: entry?.entryId ?? null }
}

/** `SignoraStage`'s `onSignStart` -> the `sign` event the extension's adapter expects. */
export function signEvent(gloss, occurrenceIndex) {
  return { signora: 'event', name: 'sign', gloss, occurrenceIndex }
}

/**
 * `SignoraStage`'s `onIdle` -> the `finished` event, naming the 'play' command whose motion just
 * ended so the extension can ignore one that arrives after a newer sign has started.
 */
export function finishedEvent(playId = null) {
  return playId == null ? { signora: 'event', name: 'finished' } : { signora: 'event', name: 'finished', playId }
}

/** The id to report with the next `finished` event, after relaying `message` to the avatar. */
export function nextPlayId(message, currentPlayId) {
  if (!message || message.signora !== 'cmd') return currentPlayId
  if (message.method === 'play') return message.id
  if (message.method === 'clear' || message.method === 'resetToIdle') return null
  return currentPlayId
}

export function readyEvent() {
  return { signora: 'ready' }
}

/**
 * Which origin this page's parent frame actually is, so replies are never broadcast with `'*'`.
 * `location.ancestorOrigins` (Chromium-only, which is exactly what matters here: this page only
 * ever needs to work inside the Signora Chrome extension) gives the real embedding origin without
 * guessing. Falls back to the one origin this page is ever expected to run under.
 */
export function resolveParentOrigin(win = window, fallback = 'https://www.youtube.com') {
  try {
    const ancestors = win.location && win.location.ancestorOrigins
    if (ancestors && ancestors.length > 0) return ancestors[0]
  } catch {
    // Not available in this browser or context; use the fallback.
  }
  return fallback
}

/** Only accept commands from the origin we resolved as the parent - never '*'. */
export function isTrustedMessageEvent(event, trustedOrigin) {
  return Boolean(event) && event.origin === trustedOrigin
}
