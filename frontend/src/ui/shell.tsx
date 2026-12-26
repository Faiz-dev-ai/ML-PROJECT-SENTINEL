import { Component, lazy, Suspense, useEffect, useRef, type ReactNode } from 'react'
import { NavLink, Navigate, Route, Routes, useLocation } from 'react-router-dom'
import { Activity, Box, BrainCircuit, ChevronRight, Database, FlaskConical, Gauge, LayoutDashboard, Microscope, Radio, RotateCw, Settings2, Sparkles } from 'lucide-react'
import { liveStore, useLive, type Connection } from '../live/store'
import { dismissStaleRejection, useOperationPending, useStaleRejection } from '../live/operation'
import { Badge, Empty, Heading } from './components'
import { clock, seconds } from './format'

const Overview = lazy(() => import('../features/overview'))
const Machines = lazy(() => import('../features/machines'))
const Intelligence = lazy(() => import('../features/intelligence'))
const Simulation = lazy(() => import('../features/simulation'))
const History = lazy(() => import('../features/history'))
const Factory = lazy(() => import('../features/factory'))
const Experiments = lazy(() => import('../features/experiments'))
const KineticStudio = lazy(() => import('../features/kinetic'))
const workspace = [
  { to: '/', label: 'Factory', icon: Box },
  { to: '/overview', label: 'Overview', icon: LayoutDashboard },
  { to: '/machines', label: 'Machine inspector', icon: Settings2 },
  { to: '/intelligence', label: 'Intelligence', icon: BrainCircuit },
  { to: '/simulation', label: 'Simulation lab', icon: FlaskConical },
  { to: '/history', label: 'History', icon: Database },
  { to: '/experiments', label: 'Experiments', icon: Microscope },
  { to: '/kinetic', label: 'Kinetic studio', icon: Sparkles },
]
const connectionLabels: Record<Connection, string> = {
  connecting: 'Connecting', live: 'Stream connected', stale: 'Stream stale',
  reconnecting: 'Reconnecting', disconnected: 'Stream disconnected',
  resynchronizing: 'Resynchronizing', incompatible: 'Incompatible stream',
}

function Context() {
  const connection = useLive(s => s.connection)
  const time = useLive(s => s.state?.simulation_time)
  const playing = useLive(s => s.state?.scheduler.playing)
  const intelligence = useLive(s => s.state?.intelligence.availability)
  const pending = useOperationPending()
  const receivedAt = useLive(s => s.receivedAt)
  return <header className="topbar"><div className="breadcrumb"><span>SENTINEL</span><ChevronRight size={13} /><b>Operations console</b></div>
    <div className="top-context">
      <span className="clock" title={seconds(time)}><Gauge size={15} aria-hidden="true" /><span className="sr-only">Simulation time </span>{clock(time)}</span>
      {playing !== undefined && <Badge label={connection === 'live' ? (playing ? 'Simulation playing' : 'Simulation paused')
        : (playing ? 'Last known: playing' : 'Last known: paused')} tone={connection === 'live' && playing ? 'ok' : 'neutral'} />}
      {intelligence && <Badge label={'ML ' + intelligence} tone={intelligence === 'available' ? 'ok' : intelligence === 'degraded' ? 'warn' : 'neutral'} />}
      {pending && <span role="status" className="caption">Awaiting backend confirmation</span>}
      <Badge label={connectionLabels[connection]} tone={connection === 'live' ? 'ok' : 'warn'} />
      {receivedAt !== null && <time className="caption snapshot-time" dateTime={new Date(receivedAt).toISOString()}>
        Snapshot received {new Date(receivedAt).toLocaleTimeString([], { hour12: false })}</time>}
    </div>
  </header>
}
function ConnectionBanner() {
  const connection = useLive(s => s.connection)
  const detail = useLive(s => s.detail)
  const hasData = useLive(s => s.state !== null)
  const recovery = useLive(s => s.recovery)
  if (connection === 'live' && recovery === 'idle') return null
  if (connection === 'live') return <div className="banner" role="status">
    {recovery === 'recovering' ? 'Retrieving missed records.' : <><span>Live stream connected. Some earlier records may only be available in History.</span>
      <button onClick={() => liveStore.retryHistory()}>Retry history</button></>}
  </div>
  return <div className="banner" role="status"><Radio size={17} aria-hidden="true" />
    <span>{connection === 'connecting' ? 'Connecting to the backend.' : detail || 'The backend connection is unavailable.'}
      {hasData && ' Displaying the last known snapshot. Controls are disabled.'}</span>
    {connection !== 'connecting' && <button onClick={() => liveStore.retry()}><RotateCw size={14} /> Retry now</button>}
  </div>
}
function StaleCommandNotice() {
  const rejection = useStaleRejection()
  if (!rejection) return null
  return <div className="banner">
    <span role="alert">{rejection}</span>
    <button onClick={dismissStaleRejection}>Dismiss</button>
  </div>
}
class RouteError extends Component<{children: ReactNode}, {failed: boolean}> {
  state = { failed: false }
  static getDerivedStateFromError() { return { failed: true } }
  render() {
    return this.state.failed ? <Empty error>Could not render this screen. Navigate to another section or reload.
      <button onClick={() => window.location.reload()}>Reload console</button></Empty> : this.props.children
  }
}
export function App() {
  const location = useLocation()
  const main = useRef<HTMLElement>(null)
  const previousPath = useRef(location.pathname)
  useEffect(() => {
    if (previousPath.current === location.pathname) return
    previousPath.current = location.pathname
    window.scrollTo(0, 0)
    main.current?.focus({ preventScroll: true })
  }, [location.pathname])
  if (location.pathname === '/kinetic') {
    return (
      <RouteError key="/kinetic">
        <Suspense fallback={<div style={{ height: '100dvh', display: 'grid', placeItems: 'center', background: 'radial-gradient(circle at 64% 40%, #162430 0%, #070c12 72%)', color: '#d8c2a2', fontFamily: 'var(--mono)', fontSize: 11, letterSpacing: '0.2em' }}>SENTINEL · OPENING KINETIC MATTER</div>}>
          <KineticStudio />
        </Suspense>
      </RouteError>
    )
  }
  return <div className="layout">
    <a href="#workspace" className="skip-link" onClick={e => { e.preventDefault(); main.current?.focus() }}>Skip to content</a>
    <aside className="sidebar">
      <NavLink className="brand" to="/" end><span className="brand-mark"><Activity size={24} aria-hidden="true" /></span>
        <span><strong>SENTINEL</strong><small>KINETIC MATTER</small></span></NavLink>
      <nav aria-label="Operations navigation">
        <p className="nav-label">WORKSPACE</p>
        {workspace.map(({to, label, icon: Icon}) => <NavLink key={to} to={to} end={to === '/'}><Icon size={18} aria-hidden="true" />{label}</NavLink>)}
      </nav>
      <div className="sidebar-footer"><span className="signal-dot" /><span>Kinetic workspace</span><b>F12</b></div>
    </aside>
    <div className="workspace">
      <Context />
      <main id="workspace" ref={main} tabIndex={-1}>
        <ConnectionBanner />
        <StaleCommandNotice />
        <RouteError key={location.pathname}><Suspense fallback={<p role="status" className="caption">Opening workspace…</p>}>
          <Routes>
            <Route index element={<Factory />} />
            <Route path="overview" element={<Overview />} />
            <Route path="machines/:machineId?" element={<Machines />} />
            <Route path="intelligence" element={<Intelligence />} />
            <Route path="simulation" element={<Simulation />} />
            <Route path="history" element={<History />} />
            <Route path="factory" element={<Navigate replace to="/" />} />
            <Route path="experiments" element={<Experiments />} />
            <Route path="*" element={<><Heading name="Page unavailable" area="SENTINEL" /><NavLink to="/overview" className="button">Return to overview</NavLink></>} />
          </Routes>
        </Suspense></RouteError>
      </main>
    </div>
  </div>
}
