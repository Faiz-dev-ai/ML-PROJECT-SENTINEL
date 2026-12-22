import { memo, useCallback, useEffect, useMemo, useState } from 'react'
import { Aperture, ArrowUpRight, Box, CircleAlert, Gauge, Layers3, Maximize2, Orbit, RotateCcw, Wrench } from 'lucide-react'
import { Link } from 'react-router-dom'
import { useLive } from '../../live/store'
import { Badge, Lifecycle } from '../../ui/components'
import { machineLabel, value } from '../../ui/format'
import { machineRoute } from '../shared'
import { useMachineAsset } from './assets'
import { isDetail, machineSelection, placeMachines, type InspectionView } from './bindings'
import Viewport, { type RenderStats } from './viewport'
import { FactoryPlayback, GuidedDemo, SelectedMachine } from './operations'
import './factory.css'

const views = [
  { id: 'wide', name: 'Factory wide', icon: Maximize2 },
  { id: 'overview', name: 'Overview', icon: Layers3 },
  { id: 'exterior', name: 'Machine exterior', icon: Box },
  { id: 'mechanical', name: 'Mechanical inspection', icon: Wrench },
  { id: 'spindle', name: 'Spindle detail', icon: Aperture },
] as const

function supportsWebGL2() {
  try {
    const probe = document.createElement('canvas').getContext('webgl2')
    if (!probe) return false
    probe.getExtension('WEBGL_lose_context')?.loseContext()
    return true
  } catch { return false }
}

function useMedia(query: string) {
  const [matches, setMatches] = useState(() => window.matchMedia(query).matches)
  useEffect(() => {
    const media = window.matchMedia(query)
    const update = () => setMatches(media.matches)
    media.addEventListener('change', update)
    return () => media.removeEventListener('change', update)
  }, [query])
  return matches
}

function FactoryFallback({ reason, retry }: { reason: string; retry: () => void }) {
  return <div className="factory-message factory-fallback" role="status">
    <CircleAlert size={24} aria-hidden="true" />
    <h2>Factory view unavailable</h2>
    <p>{reason} The operational console is available for live machine readings.</p>
    <div className="actions">
      <Link to="/machines" className="button">Open machine inspector <ArrowUpRight size={15} /></Link>
      <button onClick={retry}>Retry 3D view</button>
    </div>
  </div>
}

type StageProps = {
  retry: () => void; timeline: string; slots: ReturnType<typeof placeMachines>; view: InspectionView
  selected: string | null; select: (id: string | null) => void; changeView: (view: InspectionView) => void
}

const FactoryStage = memo(function FactoryStage(props: StageProps) {
  const [supported] = useState(supportsWebGL2)
  if (!supported) return <div className="factory-stage"><FactoryFallback reason="This browser could not open WebGL 2." retry={props.retry} /></div>
  return <LoadedStage {...props} />
})

function LoadedStage({ retry, timeline, slots, view, selected, select, changeView }: StageProps) {
  const loaded = useMachineAsset()
  const [hover, setHover] = useState<{ id: string | null; timeline: string }>()
  const hovered = hover?.timeline === timeline ? machineSelection(hover.id, slots) : null
  const [frame, setFrame] = useState(false)
  const [failure, setFailure] = useState<string | null>(null)
  const [revision, setRevision] = useState(0)
  const [profile, setProfile] = useState({ run: 0, duration: 1600 })
  const [stats, setStats] = useState<RenderStats>()
  const compact = useMedia('(max-width: 800px)')
  const reduced = useMedia('(prefers-reduced-motion: reduce)')
  const onReady = useCallback(() => setFrame(true), [])
  const connection = useLive(s => s.connection)
  const playing = useLive(s => s.state?.scheduler.playing)
  const focused = hovered ?? selected
  const problem = loaded.status === 'failed' ? loaded.message : failure
  const enabled = frame && !problem
  return <>
    <section className="factory-stage" aria-label="Factory viewport">
      {problem ? <FactoryFallback reason={problem} retry={retry} /> : <>
        {loaded.status === 'ready' && <Viewport model={loaded.asset.model} slots={slots} timeline={timeline}
          selected={selected} hovered={hovered} onSelect={select} onHover={id => setHover({ id, timeline })}
          view={view} revision={revision} compact={compact} reduced={reduced} profile={profile.run} profileMs={profile.duration} onStats={setStats} onReady={onReady} onFailure={setFailure} />}
        {!frame && <div className="factory-message" role="status"><Box size={24} aria-hidden="true" />
          <h2>Preparing the machining hall</h2><p>{loaded.status === 'loading' ? 'Loading the local machine asset.' : 'Initializing materials and the camera.'}</p>
        </div>}
        {enabled && <div className="factory-stage-marker">
          <span className="factory-rule" aria-hidden="true" />
          <div><span className="factory-meta">{view === 'spindle' || view === 'mechanical' ? 'ILLUSTRATIVE CUTAWAY' : hovered ? 'SELECT MACHINE' : 'VERTICAL MACHINING'}</span>
            <strong>{focused ? machineLabel(focused) : 'Machining hall'}</strong></div>
        </div>}
        {enabled && <span className={'factory-motion ' + (hovered ? 'factory-hovering' : '')}>
          {connection !== 'live' ? 'Last known state · motion held' : reduced ? 'Reduced motion · spindle held' :
            playing ? 'Playback active · visual speed limited' : 'Playback paused · motion held'}</span>}
        {enabled && !slots.length && <p className="factory-no-machines">Awaiting a machine roster from the simulator.</p>}
      </>}
    </section>
    {enabled && <div className="factory-tools">
      <div className="factory-views" role="group" aria-label="Inspection views">
        {views.map(({ id, name, icon: Icon }) => <button key={id} aria-pressed={view === id}
          disabled={!slots.length && isDetail(id)} onClick={() => { changeView(id); setRevision(r => r + 1); setStats(undefined) }}>
          <Icon size={16} aria-hidden="true" /> {name}</button>)}
      </div>
      <div className="factory-inspection-actions">
        <span className="caption"><Orbit size={14} aria-hidden="true" /> Drag to orbit · scroll or pinch to zoom</span>
        <button aria-label="Reset camera" title="Reset camera" onClick={() => setRevision(r => r + 1)}><RotateCcw size={15} aria-hidden="true" /></button>
        <button onClick={() => { setStats(undefined); setProfile(p => ({ run: p.run + 1, duration: playing ? 12000 : 1600 })) }}>
          <Gauge size={15} aria-hidden="true" /> Measure render</button>
      </div>
    </div>}
    {enabled && stats && loaded.status === 'ready' && <output className="factory-profile" aria-label="Rendering measurements">
      <span>{compact ? 'Reduced' : 'Standard'} · {stats.fps} FPS observed · {stats.frames} frames</span>
      <span>{stats.calls} draw calls · {value(stats.triangles)} triangles</span>
      <span>{stats.geometries} geometries · {stats.textures} textures</span>
      <span>{value(loaded.asset.bytes / 1024)} KiB GLB · {Math.round(loaded.asset.readyMs)} ms fetch + decode</span>
      <span>{stats.renderer}</span>
    </output>}
  </>
}

function FactoryRoster({ selected, select }: { selected: string | null; select: (id: string | null) => void }) {
  const machines = useLive(s => s.state?.machines)
  const connection = useLive(s => s.connection)
  return <section className="factory-roster" aria-label="Discovered factory machines">
    <div className="factory-roster-heading"><Wrench size={17} aria-hidden="true" /><h2>Machine roster</h2></div>
    {!machines?.length ? <p className="caption">No machine identities received.</p> : <ul>
      {machines.map(machine => <li key={machine.machine_id} data-machine-id={machine.machine_id}>
        <button aria-pressed={selected === machine.machine_id} onClick={() => select(machine.machine_id)}>{machineLabel(machine.machine_id)}</button>
        <Lifecycle status={machine.lifecycle} />
        <span className="mono">{value(machine.actual_rpm)} RPM</span>
        {connection !== 'live' && <span className="caption">Last known</span>}
      </li>)}
    </ul>}
    {selected && <div className="actions">
      <button onClick={() => select(null)}>Deselect machine</button>
      <Link to={machineRoute(selected)}>Detailed inspector <ArrowUpRight size={14} aria-hidden="true" /></Link>
    </div>}
  </section>
}

export default function Factory() {
  const count = useLive(s => s.state?.machines.length)
  const connection = useLive(s => s.connection)
  const [attempt, setAttempt] = useState(0)
  const identity = useLive(s => s.state ? s.state.run_id + ':' + s.state.generation : '')
  const ids = useLive(s => s.state?.machines.map(m => m.machine_id).join('|') ?? '')
  const generation = useLive(s => s.state?.generation)
  const slots = useMemo(() => placeMachines(ids ? ids.split('|').map(machine_id => ({ machine_id })) : []), [ids])
  const [navigation, setNavigation] = useState<{ timeline: string; id: string | null; view: InspectionView }>({ timeline: identity, id: null, view: 'wide' })
  const selected = navigation.timeline === identity ? machineSelection(navigation.id, slots) : null
  if (navigation.timeline !== identity || selected !== navigation.id) {
    setNavigation({ timeline: identity, id: null, view: 'wide' })
  }
  const view = !selected && isDetail(navigation.view) ? 'wide' : navigation.view
  const select = useCallback((id: string | null) => setNavigation({ timeline: identity, id, view: id ? 'exterior' : 'wide' }), [identity])
  const changeView = useCallback((view: InspectionView) =>
    setNavigation({ timeline: identity, id: selected ?? (isDetail(view) ? slots[0]?.id ?? null : null), view }), [identity, selected, slots])
  const retry = useCallback(() => setAttempt(n => n + 1), [])
  return <div className="factory-page">
    <header className="factory-heading">
      <div><p className="eyebrow">Industrial digital twin</p><h1>Factory</h1></div>
      <div className="actions">
        <Badge label={count === undefined ? 'Awaiting roster' : count + (count === 1 ? ' machine discovered' : ' machines discovered')} />
        {connection !== 'live' && count !== undefined && <Badge label="Last known roster" tone="warn" />}
      </div>
    </header>
    {generation && <FactoryPlayback key={identity} showSelected={selected ? () => {
      const panel = document.getElementById('factory-machine-details')
      panel?.scrollIntoView({ block: 'start' })
      panel?.focus({ preventScroll: true })
    } : undefined} />}
    <FactoryStage key={attempt} retry={retry} timeline={identity} slots={slots}
      view={view} selected={selected} select={select} changeView={changeView} />
    <FactoryRoster selected={selected} select={select} />
    <GuidedDemo selected={selected} />
    {selected && generation && <SelectedMachine key={identity + ':' + selected} id={selected} generation={generation} />}
  </div>
}
