/**
 * Bottom-right overlay panel.
 *
 * Built inside a shadow root so YouTube's stylesheet cannot reach in and the panel's styles
 * cannot leak out. Positioned above YouTube's control bar and sized so it never covers the
 * progress bar or the right-hand control cluster; `pointer-events` is enabled only on the panel
 * itself, so clicks anywhere else still reach the page.
 */

import { CSV_SPEEDS } from '../plan/csv-sequence.js'

const STATUS_TEXT = {
  idle: 'Idle',
  'checking-backend': 'Checking Signora backend…',
  'backend-unavailable': 'Signora backend unavailable',
  'preparing-captions': 'Preparing captions…',
  'no-captions': 'No English captions available',
  'preparing-plan': 'Preparing sign plan…',
  'plan-failed': 'Sign plan failed',
  ready: 'Ready — press play',
  signing: 'Signing',
  paused: 'Paused',
  'catch-up': 'Video paused while the sign finishes',
  'sync-hold': 'Video paused while the avatar signs',
  'sync-buffering': 'Buffering next sign…',
  'sync-resumed': 'Video resumed',
  'signing-behind': 'Signing — catching up with the video',
  advertisement: 'Advertisement — signing paused',
  'buffering-signs': 'Buffering next signs…',
  ended: 'Finished',
  'csv-waiting': 'CSV sequence ready — press play',
  'csv-signing': 'Signing CSV sequence',
  'csv-pause-hold': 'CSV pause',
  'csv-buffering': 'Buffering next CSV signs…',
  'csv-paused': 'CSV signing paused',
  'csv-finished': 'CSV sequence finished',
  'csv-blocked': 'CSV playback blocked',
  'csv-error': 'CSV playback stopped',
}

export const MODE_TEXT = {
  'play-together': 'Play together',
  'sync-pause': 'Sync and pause',
}

/**
 * How honest the current unit's signs are, for the label under the gloss chips. Fingerspelling is
 * named first: it is letter-by-letter alphabet fallback, never a reviewed ISL sign.
 */
export function unitNotice({ fingerspelledWords = [], unitStatus = null } = {}) {
  if (fingerspelledWords.length) {
    return `Fingerspelling (alphabet fallback, not a reviewed ISL sign): ${fingerspelledWords.join(', ')}`
  }
  if (unitStatus === 'literal-preview') {
    return 'Literal preview: candidate signs, not a reviewed ISL translation'
  }
  return ''
}

/** Which caption source the current plan was built from, in the viewer's words. */
export function subtitleSourceText(source) {
  if (!source) return ''
  if (source.kind === 'bundled') return `Using bundled lesson subtitle: ${source.title}`
  if (source.kind === 'youtube') return 'Using YouTube captions'
  if (source.kind === 'manual' && /\.csv$/i.test(source.name || '')) {
    return `Using CSV play order: ${source.name} (exact order, not interpreted)`
  }
  if (source.kind === 'manual') return 'Using manually selected subtitle file'
  return ''
}

const STATUS_KIND = {
  'backend-unavailable': 'bad',
  'no-captions': 'bad',
  'plan-failed': 'bad',
  'catch-up': 'warn',
  'sync-hold': 'good',
  'sync-buffering': 'warn',
  'sync-resumed': 'good',
  'signing-behind': 'warn',
  'csv-signing': 'good',
  'csv-pause-hold': 'good',
  'csv-waiting': 'good',
  'csv-buffering': 'warn',
  'csv-paused': 'warn',
  'csv-blocked': 'bad',
  'csv-error': 'bad',
  'buffering-signs': 'warn',
  advertisement: 'warn',
  paused: 'warn',
  signing: 'good',
  ready: 'good',
}

/** How far past the end of its caption a sign may run before the overlay calls it "behind". */
const BEHIND_MS = 250
/** How long the overlay says "Video resumed" after a Sync and pause hold ends. */
const RESUMED_NOTICE_MS = 1500

/**
 * The overlay status for one repaint. Pure, so every mode's states are testable: a hold or
 * "Video resumed" can only be shown by Sync and pause (or the catch-up policy), never by Play
 * together, and "Signing" is shown only while the avatar is really moving.
 */
export function playbackStatus({
  policy, autoPaused, buffering, waiting, active, avatarPlaying, videoPaused, videoEnded, mediaMs,
  resumedAgoMs = Infinity, readiness = 'idle',
}) {
  const behind = Boolean(active) && mediaMs >= active.endMs + BEHIND_MS
  if (autoPaused && buffering) return 'sync-buffering'
  if (autoPaused) return policy === 'sync-pause' ? 'sync-hold' : 'catch-up'
  if (videoEnded) return avatarPlaying ? 'signing-behind' : waiting ? 'buffering-signs' : 'ended'
  if (videoPaused) return 'paused'
  if (avatarPlaying) return behind ? 'signing-behind' : 'signing'
  if (waiting) return 'buffering-signs'
  if (policy === 'sync-pause' && resumedAgoMs < RESUMED_NOTICE_MS) return 'sync-resumed'
  if (readiness === 'buffering-current' || readiness === 'buffering-lookahead') return 'buffering-signs'
  return 'ready'
}

export class Overlay {
  constructor({
    onRetry, onPickSubtitle, onDownloadCaptions, onToggleEnabled, onChangeMode, onAvatarSpeed, onCsvToggle, onCsvSpeed, onCsvFingerspellingSpeed,
  } = {}) {
    this.onRetry = onRetry
    this.onCsvToggle = onCsvToggle
    this.onCsvSpeed = onCsvSpeed
    this.onCsvFingerspellingSpeed = onCsvFingerspellingSpeed
    this.onChangeMode = onChangeMode
    this.onAvatarSpeed = onAvatarSpeed
    this.onPickSubtitle = onPickSubtitle
    this.onDownloadCaptions = onDownloadCaptions
    this.onToggleEnabled = onToggleEnabled
    this.host = null
    this.root = null
    this.expanded = true
    this.state = {
      status: 'idle', detail: '', caption: '', glosses: [], activeGloss: null,
      progress: 0, rate: 1, avatarSpeed: 1, coverage: null, unsupported: [], avatarMount: null,
      playbackMode: 'play-together', modePending: false, fingerspelledWords: [], unitStatus: null,
      subtitleSource: null, subtitleError: '',
      // The whole word being fingerspelled right now, or null: shown in a bubble over the avatar.
      spelledWord: null,
      // CSV play-order controls, or null for caption playback (see describeCsv in csv-sequence.js).
      csv: null,
    }
  }

  mount(expanded = true) {
    if (this.host) return this
    this.expanded = expanded
    const host = document.createElement('div')
    host.id = 'signora-overlay-host'
    // A high stacking context, but still beneath YouTube's own modals/menus.
    Object.assign(host.style, {
      position: 'fixed', right: '16px', bottom: '16px', zIndex: '2147483000',
      width: '440px', maxWidth: 'calc(100vw - 32px)', pointerEvents: 'none',
    })
    this.host = host
    this.root = host.attachShadow({ mode: 'open' })
    this.root.innerHTML = `
      <style>
        :host { all: initial; }
        * { box-sizing: border-box; font-family: "Roboto", system-ui, -apple-system, sans-serif; }
        .panel {
          pointer-events: auto;
          background: rgba(15, 15, 17, 0.94);
          color: #f4f4f5;
          border: 1px solid rgba(255,255,255,0.14);
          border-radius: 12px;
          box-shadow: 0 10px 34px rgba(0,0,0,0.5);
          backdrop-filter: blur(8px);
          overflow: hidden;
          font-size: 13px;
          line-height: 1.45;
          /* Never taller than the window: the panel grows upwards, so the part pushed off screen
             would be the avatar's head and the bubble above it. The controls scroll instead. */
          display: flex; flex-direction: column; max-height: calc(100vh - 32px);
        }
        .head {
          flex: 0 0 auto;
          display: flex; align-items: center; gap: 8px;
          padding: 9px 11px; cursor: pointer; user-select: none;
          background: rgba(255,255,255,0.045);
          border-bottom: 1px solid rgba(255,255,255,0.09);
        }
        .mark { font-weight: 700; letter-spacing: .06em; font-size: 11px; text-transform: uppercase; color: #a5b4fc; }
        .dot { width: 8px; height: 8px; border-radius: 50%; background: #71717a; flex: 0 0 auto; }
        .dot.good { background: #22c55e; } .dot.warn { background: #f59e0b; } .dot.bad { background: #ef4444; }
        .dot.busy { background: #3b82f6; animation: pulse 1.1s ease-in-out infinite; }
        @keyframes pulse { 0%,100% { opacity: 1 } 50% { opacity: .35 } }
        .status { flex: 1 1 auto; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-weight: 500; }
        .chev { font-size: 11px; opacity: .65; }
        .body { padding: 10px 11px 12px; display: grid; gap: 9px; min-height: 0; overflow-y: auto;
                scrollbar-width: thin; scrollbar-color: rgba(255,255,255,.28) transparent; }
        .body[hidden] { display: none; }
        .label { font-size: 10px; text-transform: uppercase; letter-spacing: .07em; color: #a1a1aa; margin-bottom: 2px; }
        .caption { font-size: 13px; color: #fafafa; max-height: 54px; overflow: auto; }
        .muted { color: #a1a1aa; font-style: italic; }
        .glosses { display: flex; flex-wrap: wrap; gap: 4px; }
        .gloss {
          font-size: 11px; font-weight: 600; letter-spacing: .03em;
          padding: 2px 7px; border-radius: 999px;
          background: rgba(255,255,255,0.08); border: 1px solid rgba(255,255,255,0.12); color: #d4d4d8;
        }
        .gloss.active { background: #4f46e5; border-color: #6366f1; color: #fff; }
        .bar { height: 4px; border-radius: 999px; background: rgba(255,255,255,0.12); overflow: hidden; }
        .bar > i { display: block; height: 100%; background: linear-gradient(90deg,#6366f1,#22d3ee); transition: width .1s linear; }
        .meta { display: flex; gap: 10px; flex-wrap: wrap; font-size: 11px; color: #a1a1aa; }
        .meta b { color: #e4e4e7; font-weight: 600; }
        .detail { font-size: 11.5px; color: #fca5a5; }
        .warnrow { font-size: 11.5px; color: #fcd34d; }
        .avatar {
          width: 100%; height: min(52vh, 520px); min-height: 360px; border-radius: 8px; overflow: hidden;
          background: #000; border: 1px solid rgba(255,255,255,0.1);
          display: grid; place-items: center; position: relative;
        }
        .stage { position: sticky; top: 0; z-index: 1; container-type: inline-size; }
        /* The word being fingerspelled, as a speech bubble over the avatar's head. */
        .bubble {
          position: absolute; top: 5px; left: 50%; transform: translateX(-50%); pointer-events: none;
          max-width: 94%; padding: .22em .65em; white-space: nowrap;
          background: #f4f4f5; color: #18181b; border: 2px solid #18181b; border-radius: 12px;
          box-shadow: 0 4px 14px rgba(0,0,0,.35);
          /* Sized with the avatar view's height so it stays above the head; always one line, so
             long words shrink to fit the width. */
          font-size: min(clamp(20px, 2.9vh, 25px), calc(84cqw / (var(--letters, 1) * .8))); font-weight: 800;
          line-height: 1.2; letter-spacing: .04em;
        }
        .bubble[hidden] { display: none; }
        .bubble::before, .bubble::after {
          content: ""; position: absolute; left: 50%; transform: translateX(-50%);
          border-style: solid; border-color: transparent; border-bottom: 0;
        }
        .bubble::before { top: 100%; border-width: .6em .4em 0; border-top-color: #18181b; }
        .bubble::after { top: calc(100% - 1px); border-width: .45em .3em 0; border-top-color: #f4f4f5; }
        .mockglyph { font-size: 26px; font-weight: 800; letter-spacing: .05em; color: #fff; text-align: center; padding: 0 8px; }
        .mocknote { position: absolute; top: 5px; left: 7px; font-size: 9px; text-transform: uppercase;
                    letter-spacing: .08em; color: #a5b4fc; background: rgba(0,0,0,.45); padding: 1px 5px; border-radius: 4px; }
        .actions { display: flex; gap: 6px; flex-wrap: wrap; }
        button {
          font: inherit; font-size: 11.5px; font-weight: 600; color: #e4e4e7;
          background: rgba(255,255,255,0.09); border: 1px solid rgba(255,255,255,0.16);
          border-radius: 7px; padding: 5px 9px; cursor: pointer;
        }
        button:hover { background: rgba(255,255,255,0.16); }
        button.primary { background: #4f46e5; border-color: #6366f1; color: #fff; }
        button:focus-visible { outline: 2px solid #a5b4fc; outline-offset: 1px; }
        .modechip { font-size: 10px; font-weight: 600; color: #c7d2fe; background: rgba(99,102,241,.22);
                    border: 1px solid rgba(129,140,248,.45); border-radius: 999px; padding: 1px 7px; white-space: nowrap; }
        .modes { display: flex; gap: 4px; align-items: center; flex-wrap: wrap; }
        .modes button[aria-pressed="true"] { background: #4f46e5; border-color: #6366f1; color: #fff; }
        .modenote { font-size: 11px; color: #a1a1aa; }
        .notice { font-size: 11.5px; color: #93c5fd; }
        .source { font-size: 11.5px; color: #a7f3d0; }
        .csv { display: grid; gap: 5px; }
        .csv[hidden] { display: none; }
        .csvrow { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; font-size: 11.5px; color: #e4e4e7; }
        .csvrow[hidden] { display: none; }
        .csvnote { font-size: 11px; color: #a1a1aa; }
        select { font: inherit; font-size: 11.5px; color: #e4e4e7; background: #27272a;
                 border: 1px solid rgba(255,255,255,0.16); border-radius: 7px; padding: 3px 6px; }
        button:disabled { opacity: .45; cursor: default; }
      </style>
      <div class="panel">
        <div class="head" part="head">
          <span class="dot" id="dot"></span>
          <span class="mark">Signora</span>
          <span class="status" id="status">Idle</span>
          <span class="modechip" id="modechip" title="Playback mode">Play together</span>
          <span class="chev" id="chev">▾</span>
        </div>
        <div class="body" id="body">
          <div class="stage">
            <div class="avatar" id="avatar"></div>
            <div class="bubble" id="bubble" hidden></div>
          </div>
          <div class="source" id="source" hidden></div>
          <div class="detail" id="suberror" role="alert" hidden></div>
          <div>
            <div class="label">Current caption</div>
            <div class="caption" id="caption"><span class="muted">—</span></div>
          </div>
          <div>
            <div class="label">Signs</div>
            <div class="glosses" id="glosses"><span class="muted">—</span></div>
          </div>
          <div class="notice" id="notice" hidden></div>
          <div class="csv" id="csv" hidden>
            <div class="label">CSV play order</div>
            <div class="csvrow" id="csv-progress"></div>
            <div class="csvrow">
              <button id="csv-toggle" class="primary">Start signing</button>
              <label>Normal sign speed
                <select id="csv-speed">${CSV_SPEEDS.map((speed) => `<option value="${speed}">${speed.toFixed(2)}×</option>`).join('')}</select>
              </label>
              <label>Fingerspelling speed
                <select id="csv-fingerspelling-speed">${CSV_SPEEDS.map((speed) => `<option value="${speed}">${speed.toFixed(2)}×</option>`).join('')}</select>
              </label>
            </div>
            <div class="csvnote" id="csv-estimate"></div>
          </div>
          <div>
            <div class="label" id="modelabel">Playback mode</div>
            <div class="modes" role="group" aria-labelledby="modelabel">
              <button id="mode-together" data-mode="play-together" aria-pressed="true">Play together</button>
              <button id="mode-sync" data-mode="sync-pause" aria-pressed="false">Sync and pause</button>
              <span class="modenote" id="modenote" aria-live="polite"></span>
            </div>
          </div>
          <div class="csvrow" id="avatar-speed-row">
            <label for="avatar-speed">Avatar speed</label>
            <select id="avatar-speed">
              <option value="0.5">0.50×</option>
              <option value="0.75">0.75×</option>
              <option value="1">1.00× (default)</option>
              <option value="1.25">1.25×</option>
              <option value="1.5">1.50×</option>
              <option value="2">2.00×</option>
            </select>
            <span class="modenote">Relative to normal signing speed</span>
          </div>
          <div class="bar"><i id="bar" style="width:0%"></i></div>
          <div class="meta" id="meta"></div>
          <div class="warnrow" id="warn" hidden></div>
          <div class="detail" id="detail" hidden></div>
          <div class="actions">
            <button id="retry" class="primary">Retry</button>
            <button id="pick">Load subtitle / CSV file…</button>
            <button id="download">Download captions</button>
          </div>
        </div>
      </div>
    `
    const $ = (id) => this.root.getElementById(id)
    this.el = {
      dot: $('dot'), status: $('status'), chev: $('chev'), body: $('body'),
      caption: $('caption'), glosses: $('glosses'), bar: $('bar'), meta: $('meta'),
      warn: $('warn'), detail: $('detail'), avatar: $('avatar'), bubble: $('bubble'),
      retry: $('retry'), pick: $('pick'), download: $('download'),
      modechip: $('modechip'), notice: $('notice'), modenote: $('modenote'),
      source: $('source'), suberror: $('suberror'),
      csv: $('csv'), csvProgress: $('csv-progress'), csvToggle: $('csv-toggle'),
      csvSpeed: $('csv-speed'), csvEstimate: $('csv-estimate'),
      csvFingerspellingSpeed: $('csv-fingerspelling-speed'),
      avatarSpeedRow: $('avatar-speed-row'), avatarSpeed: $('avatar-speed'),
      modeButtons: [$('mode-together'), $('mode-sync')],
    }
    $('status').parentElement.addEventListener('click', () => this.toggle())
    this.el.retry.addEventListener('click', (e) => { e.stopPropagation(); this.onRetry?.() })
    this.el.pick.addEventListener('click', (e) => { e.stopPropagation(); this.onPickSubtitle?.() })
    this.el.download.addEventListener('click', (e) => { e.stopPropagation(); this.onDownloadCaptions?.() })
    this.el.csvToggle.addEventListener('click', (e) => { e.stopPropagation(); this.onCsvToggle?.() })
    this.el.avatarSpeed.addEventListener('change', (e) => {
      e.stopPropagation()
      this.onAvatarSpeed?.(Number(this.el.avatarSpeed.value))
    })
    this.el.csvSpeed.addEventListener('change', (e) => {
      e.stopPropagation()
      this.onCsvSpeed?.(Number(this.el.csvSpeed.value))
    })
    this.el.csvFingerspellingSpeed.addEventListener('change', (e) => {
      e.stopPropagation()
      this.onCsvFingerspellingSpeed?.(Number(this.el.csvFingerspellingSpeed.value))
    })
    for (const button of this.el.modeButtons) {
      button.addEventListener('click', (e) => {
        e.stopPropagation()
        if (this.state.csv) return // a CSV sequence always plays together with the video
        this.update({ playbackMode: button.dataset.mode })
        this.onChangeMode?.(button.dataset.mode)
      })
    }

    document.documentElement.appendChild(host)
    this.el.body.hidden = !this.expanded
    this.el.chev.textContent = this.expanded ? '▾' : '▸'
    return this
  }

  /** Where an avatar adapter may mount its own view (the Unity iframe). */
  avatarMount() {
    return this.el?.avatar ?? null
  }

  toggle() {
    this.expanded = !this.expanded
    this.el.body.hidden = !this.expanded
    this.el.chev.textContent = this.expanded ? '▾' : '▸'
  }

  update(patch) {
    Object.assign(this.state, patch)
    this.render()
  }

  render() {
    if (!this.el) return
    const s = this.state

    const busy = ['checking-backend', 'preparing-captions', 'preparing-plan'].includes(s.status)
    this.el.dot.className = `dot ${busy ? 'busy' : (STATUS_KIND[s.status] || '')}`
    this.el.status.textContent = STATUS_TEXT[s.status] || s.status

    this.el.caption.innerHTML = ''
    if (s.caption) this.el.caption.textContent = s.caption
    else this.el.caption.innerHTML = '<span class="muted">—</span>'

    this.el.glosses.innerHTML = ''
    if (s.glosses?.length) {
      s.glosses.forEach((gloss, index) => {
        const chip = document.createElement('span')
        // Match on position as well as name so a repeated word highlights the right occurrence.
        const active = s.activeGloss !== null
          && gloss === s.activeGloss
          && (s.activeIndex === undefined || s.activeIndex === null || s.activeIndex === index)
        chip.className = `gloss${active ? ' active' : ''}`
        chip.textContent = gloss
        this.el.glosses.appendChild(chip)
      })
    } else {
      this.el.glosses.innerHTML = '<span class="muted">—</span>'
    }

    const mode = MODE_TEXT[s.playbackMode] ? s.playbackMode : 'play-together'
    this.el.modechip.textContent = MODE_TEXT[mode]
    for (const button of this.el.modeButtons) {
      button.setAttribute('aria-pressed', String(button.dataset.mode === mode))
      button.disabled = Boolean(s.csv)
    }
    this.el.modenote.textContent = s.csv ? 'CSV sequences always use Play together'
      : s.modePending ? 'applies after the current sign' : ''

    this.el.csv.hidden = !s.csv
    this.el.avatarSpeedRow.hidden = Boolean(s.csv)
    if (this.root?.activeElement !== this.el.avatarSpeed) this.el.avatarSpeed.value = String(s.avatarSpeed ?? 1)
    if (s.csv) {
      this.el.csvProgress.textContent = s.csv.progressText || ''
      this.el.csvToggle.textContent = s.csv.toggleLabel || 'Pause signing'
      this.el.csvToggle.disabled = Boolean(s.csv.toggleDisabled)
      if (this.root?.activeElement !== this.el.csvSpeed) this.el.csvSpeed.value = String(s.csv.speed ?? 1)
      if (this.root?.activeElement !== this.el.csvFingerspellingSpeed) this.el.csvFingerspellingSpeed.value = String(s.csv.fingerspellingSpeed ?? 1)
      this.el.csvEstimate.textContent = s.csv.estimateText || ''
    }

    const source = subtitleSourceText(s.subtitleSource)
    this.el.source.hidden = !source
    this.el.source.textContent = source
    this.el.source.title = s.subtitleSource?.name || ''
    this.el.suberror.hidden = !s.subtitleError
    this.el.suberror.textContent = s.subtitleError || ''

    this.el.bubble.hidden = !s.spelledWord
    if (s.spelledWord && this.el.bubble.textContent !== s.spelledWord) {
      this.el.bubble.textContent = s.spelledWord
      this.el.bubble.style.setProperty('--letters', String([...s.spelledWord].length))
    }

    const notice = unitNotice(s)
    this.el.notice.hidden = !notice
    this.el.notice.textContent = notice

    this.el.bar.style.width = `${Math.round((s.progress || 0) * 100)}%`

    const bits = [`<span>Speed <b>${Number(s.rate || 1).toFixed(2)}×</b></span>`]
    if (s.coverage) {
      bits.push(`<span>Coverage <b>${s.coverage.percent}%</b></span>`)
      bits.push(`<span>Units <b>${s.coverage.signedUnits}/${s.coverage.totalUnits}</b></span>`)
    }
    if (s.fallbackUnits) {
      // Playable, but a join used a labelled fallback (rest pass-through or a reviewed settle).
      bits.push(`<span title="Units whose transitions used a labelled fallback">Fallback <b>${s.fallbackUnits}</b></span>`)
    }
    if (s.adapterName) bits.push(`<span>Avatar <b>${s.adapterName}</b></span>`)
    this.el.meta.innerHTML = bits.join('')

    const unsupported = s.unsupported || []
    this.el.warn.hidden = unsupported.length === 0
    if (unsupported.length) {
      this.el.warn.textContent = `Not signed: ${unsupported.slice(0, 12).join(', ')}`
        + (unsupported.length > 12 ? ` (+${unsupported.length - 12} more)` : '')
    }

    this.el.detail.hidden = !s.detail
    if (s.detail) this.el.detail.textContent = s.detail
  }

  /** Mock-adapter view: show the sign being performed. */
  renderMock({ activeGloss, playing, paused }) {
    if (!this.el) return
    const mount = this.el.avatar
    if (mount.firstElementChild?.tagName === 'IFRAME') return // Unity owns the view
    mount.innerHTML = `
      <span class="mocknote">mock avatar</span>
      <span class="mockglyph">${activeGloss ? activeGloss.replace(/_/g, ' ')
        : (playing ? (paused ? '⏸' : '…') : '🧍')}</span>
    `
  }

  destroy() {
    this.host?.remove()
    this.host = null
    this.el = null
  }
}
