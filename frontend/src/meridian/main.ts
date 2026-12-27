import '@fontsource-variable/manrope'
import '@fontsource/ibm-plex-mono/latin-400.css'
import './style.css'
import { arc, type Shot } from './arc'
import { stage } from './stage'

const asset = arc
const destinations = [
  ['overview', 'Overview'],
  ['machines', 'Machine Inspector'],
  ['intelligence', 'Intelligence'],
  ['simulation', 'Simulation Lab'],
  ['experiments', 'Experiments'],
  ['history', 'History'],
]
const metrics = [
  'Actual RPM',
  'Commanded RPM',
  'Requested load',
  'Torque · Nm',
  'Shaft power · W',
  'Process temp · K',
  'Tool wear · min',
  'Cycles',
]
const controls = ['Play', 'Pause', 'Start', 'Stop', 'Set RPM', 'Set load', 'Fault', 'Maintenance']
const get = <T extends HTMLElement = HTMLElement>(s: string) => document.querySelector<T>(s)!
get('main').innerHTML = `
<canvas aria-hidden="true"></canvas><div class="wash"></div>
<header>
<a class="brand" href="meridian.html"><i></i>SENTINEL</a>
<nav><button id="film">The Long Shift</button><button id="work">Drivetrain</button><button id="evidence">The Evidence</button></nav>
<button id="op">Operations <span>↗</span></button>
<button id="menu" aria-label="Open navigation">☰</button>
</header>
<section id="intro"><small>01 / 04 &nbsp; Awakening</small><h1>Every machine<br>has a <em>limit.</em></h1></section>
<section id="hero" hidden><small>Industrial intelligence &nbsp; / &nbsp; ARC</small><h1>The Long <em>Shift</em></h1></section>
<div id="loader" role="status">Preparing Meridian ARC…</div>
<div id="fallback" hidden>Static view · 3D unavailable</div>
<div class="transport"><button id="play" aria-label="Pause reveal">Ⅱ</button><div class="track"><b></b></div><button id="skip">Skip intro ↗</button></div>
<button id="explore" hidden><span>↓</span> Explore drivetrain</button>
<section id="inspection" aria-live="polite" hidden><small></small><h1></h1><p></p></section>
<div id="point" hidden></div>
<div id="stations" hidden><button id="prev" aria-label="Previous view">←</button>${asset.stations.map(([name], i) => `<button data-index="${i}">${name}</button>`).join('')}<button id="next" aria-label="Next view">→</button></div>
<section id="identity" hidden><small>Disconnected prototype</small><h1>${asset.name}</h1><p>No machine connected · Lifecycle unavailable</p><button id="inspect">Inspect assembly ↗</button><button id="spin">Illustrative rotation</button></section>
<aside hidden><small>Machine controls</small><p>Connect to a simulation to operate.</p><div>${controls.map((label) => `<button disabled>${label}</button>`).join('')}</div><p>Fault · Unknown<br>Maintenance · Unknown<br>Last contact · Unavailable</p></aside>
<footer hidden>${metrics.map((label) => `<div>${label}<strong>—</strong></div>`).join('')}</footer>
<dialog><button id="close" aria-label="Close">×</button><small>SENTINEL</small><div class="mobile"><button id="home">The Long Shift</button><button id="mechanics">Drivetrain</button></div><h2>The Evidence</h2><p>Engineering console · Requires a backend connection for data and commands.</p>${destinations.map(([path, name]) => `<a href="/#/${path}">${name} ↗</a>`).join('')}</dialog>`

const reduced = matchMedia('(prefers-reduced-motion: reduce)')
const dialog = get<HTMLDialogElement>('dialog')
const canvas = get<HTMLCanvasElement>('canvas')
let view: Awaited<ReturnType<typeof stage>> | undefined
let mode = -1,
  elapsed = 0,
  playing = false,
  spinning = false,
  angle = 0,
  last = 0,
  raf = 0
let from: Shot | undefined,
  current: Shot | undefined,
  started = 0,
  opacity = 0,
  oldOpacity = 0
let ready = false,
  quality = 1.5
const frames: number[] = []
Object.assign(window, {
  meridian: {
    frames,
    get stats() {
      return view?.stats
    },
  },
})
const mobile = () => innerWidth / innerHeight < 0.85 || innerWidth <= 850
const ease = (v: number) => v * v * (3 - 2 * v)
const blend = (a: Shot, b: Shot, t: number) => a.map((v, i) => v + (b[i]! - v) * t) as Shot
function shot(): Shot {
  if (mode === 6) return mobile() ? [3.2, 2.25, -4.3, 0.25, 1.6, 0, 47] : asset.operation
  if (mode >= 0) {
    const [, , x, cx, cy, cz] = asset.stations[mode]!
    return [cx, cy, cz, x, 1.14, 0, mobile() ? 53 : 33]
  }
  const path = asset.shots.map((s, i): Shot =>
    mobile() ? (i === 3 ? asset.portrait : [s[0], s[1], s[2], s[3], s[4], s[5], s[6] + 17]) : s,
  )
  const u = ease(elapsed / 5000) * 3,
    i = Math.min(2, Math.floor(u)),
    t = u - i
  // Catmull-Rom interpolation keeps velocity continuous through both intermediate views.
  return path[i]!.map((v, j) => {
    const a = path[Math.max(i - 1, 0)]![j]!,
      b = path[i + 1]![j]!,
      c = path[Math.min(3, i + 2)]![j]!
    return v + 0.5 * t * (b - a + t * (2 * a - 5 * v + 4 * b - c + t * (3 * (v - b) + c - a)))
  }) as Shot
}
function show(selector: string, on: boolean) {
  get(selector).hidden = !on
}
function ui() {
  const film = mode < 0,
    hero = film && elapsed >= 5000,
    ops = mode === 6,
    detail = !film && !ops
  document.body.className = ops ? 'ops' : detail ? 'detail' : hero ? 'hero' : 'intro'
  show('#intro', film && elapsed < 2700)
  show('#hero', hero)
  show('.transport', film && !!view)
  show('#skip', !hero)
  show('#explore', hero)
  show('#inspection', detail)
  show('#stations', detail)
  show('#point', detail && !!view)
  show('#fallback', !view && ready)
  show('#identity', ops)
  show('aside', ops)
  show('footer', ops)
  get('#op').innerHTML = ops ? 'Exit <span>↙</span>' : 'Operations <span>↗</span>'
  get('#play').textContent = hero ? '↻' : playing ? 'Ⅱ' : '▶'
  get('#play').ariaLabel = hero ? 'Replay reveal' : playing ? 'Pause reveal' : 'Play reveal'
  get('#spin').textContent = spinning ? 'Pause illustrative rotation' : 'Illustrative rotation'
  get<HTMLButtonElement>('#spin').disabled = !view
  if (detail) {
    const [name, copy] = asset.stations[mode]!
    get('#inspection small').textContent = 'Drivetrain   /   0' + (mode + 1) + ' — 06'
    get('#inspection h1').textContent = name
    get('#inspection p').textContent = copy
    document
      .querySelectorAll('[data-index]')
      .forEach((el, i) => el.setAttribute('aria-pressed', String(i === mode)))
    get('[aria-pressed=true]').scrollIntoView({ block: 'nearest', inline: 'center' })
  }
}

function invalidate() {
  if (!raf && ready && !document.hidden) raf = requestAnimationFrame(render)
}
function render(now: number) {
  raf = 0
  const dt = last ? Math.max(0, now - last) : 0
  if (dt > 0) {
    frames.push(dt)
    if (frames.length > 10000) frames.shift()
    if (
      frames.length % 60 === 0 &&
      quality > 0.75 &&
      frames.slice(-60).filter((v) => v > 23).length > 20
    ) {
      quality -= 0.25
      view?.resize(quality)
    }
  }
  last = now
  if (playing) {
    const before = elapsed
    elapsed = Math.min(5000, elapsed + dt)
    if (elapsed === 5000) playing = false
    if ((before < 2700 && elapsed >= 2700) || !playing) ui()
  }
  get('.track b').style.transform = 'scaleX(' + elapsed / 5000 + ')'
  if (spinning) angle += Math.min(dt, 60) * 0.0012
  const t = from ? ease(Math.min(1, Math.max(0, (now - started) / 850))) : 1
  current = from ? blend(from, shot(), t) : shot()
  opacity = oldOpacity * (1 - t) + t * (mode < 0 ? ease(Math.max(0, (elapsed - 3350) / 1650)) : 0)
  if (t === 1) from = undefined
  const anchor = view?.draw(current, opacity, angle, asset.stations[mode]?.[2])
  if (anchor) get('#point').style.transform = 'translate(' + anchor[0] + 'px,' + anchor[1] + 'px)'
  if (playing || spinning || from) invalidate()
  else last = 0
}
function go(n: number) {
  if (mode === 6 && n >= 6) return
  const wasOps = mode === 6
  mode = Math.max(-1, Math.min(6, n))
  playing = spinning = false
  elapsed = 5000
  if (wasOps !== (mode === 6)) {
    scrollTo(0, 0)
    ui()
    view?.resize(quality)
  }
  from = reduced.matches ? undefined : current
  started = performance.now()
  oldOpacity = opacity
  ui()
  invalidate()
}
function play() {
  if (!view) return
  if (elapsed === 5000) {
    elapsed = 0
    from = undefined
  }
  playing = !playing
  ui()
  invalidate()
}
function openMenu() {
  playing = spinning = false
  ui()
  dialog.showModal()
}
get('#menu').onclick = get('#evidence').onclick = openMenu
get('#close').onclick = () => dialog.close()
get('#home').onclick = get('#film').onclick = () => {
  dialog.close()
  go(-1)
}
get('#mechanics').onclick =
  get('#work').onclick =
  get('#explore').onclick =
  get('#inspect').onclick =
    () => {
      dialog.close()
      go(0)
    }
get('#play').onclick = play
get('#skip').onclick = () => go(-1)
get('#op').onclick = () => go(mode === 6 ? -1 : 6)
get('#spin').onclick = () => {
  spinning = !spinning
  ui()
  invalidate()
}
get('#prev').onclick = () => go(mode - 1)
get('#next').onclick = () => go(mode + 1)
document
  .querySelectorAll<HTMLButtonElement>('[data-index]')
  .forEach((b) => (b.onclick = () => go(Number(b.dataset.index))))
function step(direction: number) {
  if (mode === -1 && elapsed < 5000) go(-1)
  else go(mode + direction)
}
let wheelAt = -1000,
  touch = 0
addEventListener('wheel', (e) => {
  if (dialog.open || mode === 6 || Math.abs(e.deltaY) < 5) return
  if (performance.now() - wheelAt > 650) {
    wheelAt = performance.now()
    step(Math.sign(e.deltaY))
  }
})
canvas.ontouchstart = (e) => {
  touch = e.touches[0]!.clientY
}
canvas.ontouchend = (e) => {
  const delta = touch - e.changedTouches[0]!.clientY
  if (Math.abs(delta) > 45 && mode !== 6) step(Math.sign(delta))
}
addEventListener('keydown', (e) => {
  if (dialog.open) return
  if (e.key === 'Escape') go(-1)
  if (['ArrowDown', 'ArrowRight', 'PageDown'].includes(e.key)) step(1)
  if (['ArrowUp', 'ArrowLeft', 'PageUp'].includes(e.key)) step(-1)
  if (e.code === 'Space' && mode === -1 && e.target === document.body) play()
})
addEventListener('resize', () => {
  view?.resize(quality)
  invalidate()
})
document.addEventListener('visibilitychange', () => {
  last = 0
  if (document.hidden) {
    cancelAnimationFrame(raf)
    raf = 0
  } else invalidate()
})
reduced.onchange = () => go(-1)
addEventListener('pagehide', (e) => {
  if (!e.persisted) {
    cancelAnimationFrame(raf)
    ready = false
    view?.dispose(true)
  }
})
function fallback() {
  view?.dispose()
  view = undefined
  canvas.style.opacity = '0'
  document.documentElement.classList.add('static')
  show('#fallback', true)
  show('.transport', false)
}
canvas.addEventListener('webglcontextlost', () => {
  if (!ready) return
  go(-1)
  fallback()
})
ui()
await document.fonts.ready
try {
  view = await stage(canvas, asset)
} catch (error) {
  console.warn(error)
  fallback()
}
ready = true
show('#loader', false)
if (mode < 0 && elapsed === 0 && !reduced.matches && view && !dialog.open) playing = true
else elapsed = 5000
ui()
if (!view) show('.transport', false)
invalidate()
