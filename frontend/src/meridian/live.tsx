import { useEffect, useMemo, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import type { Shot } from './arc'
import { arc } from './arc'
import { stage } from './stage'
import { useLive } from '../live/store'
import { advanceSpindle, visualSpindleRate } from '../features/factory/bindings'
import { FactoryPlayback, GuidedDemo, SelectedMachine } from '../features/factory/operations'
import { Scenario } from '../features/simulation'
import { liveStore } from '../live/store'
import '../features/factory/factory.css'
import './live.css'

const ease = (v: number) => v * v * (3 - 2 * v)
function mix(a: Shot, b: Shot, t: number): Shot {
  return a.map((v, i) => v + (b[i]! - v) * t) as Shot
}
function filmShot(elapsed: number, portrait: boolean): Shot {
  const shots = portrait ? arc.shots.map((s, i) => i === 3 ? arc.portrait :
    [s[0], s[1], s[2], s[3], s[4], s[5], s[6] + 17] as Shot) : arc.shots
  const u = ease(Math.min(1, elapsed / 5000)) * 3
  const i = Math.min(2, Math.floor(u))
  return mix(shots[i]!, shots[i + 1]!, u - i)
}

export default function Meridian() {
  const canvas = useRef<HTMLCanvasElement>(null)
  const [mode, setMode] = useState<'film' | 'station' | 'operations'>('film')
  const [station, setStation] = useState(0)
  const [elapsed, setElapsed] = useState(0)
  const [playing, setPlaying] = useState(true)
  const [fallback, setFallback] = useState(false)
  const [selected, setSelected] = useState<string | null>(null)
  const [portrait, setPortrait] = useState(() => innerWidth < 850)
  const [reduced, setReduced] = useState(() => matchMedia('(prefers-reduced-motion: reduce)').matches)
  const [stats, setStats] = useState<{calls:number;triangles:number;bytes:number}|null>(null)
  const snapshot = useLive(s => s.state)
  const connection = useLive(s => s.connection)
  const identity = snapshot ? snapshot.run_id + ':' + snapshot.generation : ''
  const machine = snapshot?.machines.find(m => m.machine_id === selected)
  const ids = snapshot?.machines.map(m => m.machine_id).join('|') ?? ''
  const roster = useMemo(() => ids ? ids.split('|') : [], [ids])
  const selectedId = roster.includes(selected ?? '') ? selected : null
  const generation = snapshot?.generation
  const sampleKey = machine ? identity + ':' + machine.machine_id + ':' + machine.physics_sample_time_seconds : ''
  const rate = visualSpindleRate(machine, connection, !!snapshot?.scheduler.playing, reduced,
    snapshot?.scheduler.speed ?? 1)
  const current = useRef({mode,station,elapsed,playing,portrait,reduced,rate,sampleKey,identity,selectedId})
  current.current = {mode,station,elapsed,playing,portrait,reduced,rate,sampleKey,identity,selectedId}
  const motion = useRef({angle:0,key:'',machine:'',last:0})
  const kick = useRef<() => void>(() => {})
  useEffect(() => { kick.current() }, [mode, station, elapsed, playing, portrait, reduced, rate, sampleKey])

  useEffect(() => {
    const media = matchMedia('(prefers-reduced-motion: reduce)')
    const update = () => { setReduced(media.matches); if(media.matches){setElapsed(5000);setPlaying(false)} }
    const size = () => setPortrait(innerWidth < 850)
    media.addEventListener('change', update)
    addEventListener('resize', size)
    update()
    return () => { media.removeEventListener('change', update); removeEventListener('resize', size) }
  }, [])
  useEffect(() => {
    if (selected && !roster.includes(selected)) setSelected(null)
  }, [selected, roster])
  useEffect(() => { motion.current={angle:0,key:'',machine:'',last:0} }, [identity, selectedId])

  useEffect(() => {
    let disposed = false, frame = 0, reported = false
    let lastShot:Shot|undefined, from:Shot|undefined, targetKey='', transitionAt=0
    const element = canvas.current!
    let view: Awaited<ReturnType<typeof stage>> | undefined
    const lost = (event: Event) => { event.preventDefault(); setFallback(true) }
    element.addEventListener('webglcontextlost', lost)
    void stage(element, arc).then(result => {
      if(disposed){result.dispose();return}
      view=result
      kick.current=()=>{if(!frame && !disposed)frame=requestAnimationFrame(tick)}
      kick.current()
    }).catch(() => { if(!disposed)setFallback(true) })
    function tick(now:number){
      frame=0
      if(disposed || !view)return
      const state=current.current
      const rotor=motion.current
      if(rotor.machine!==state.identity+':'+state.selectedId){rotor.angle=0;rotor.key='';rotor.machine=state.identity+':'+state.selectedId}
      if(rotor.key!==state.sampleKey){rotor.key=state.sampleKey;rotor.last=now}
      const dt=rotor.last?Math.min(.05,(now-rotor.last)/1000):0
      rotor.last=now
      if(state.mode==='operations' && state.rate>0)rotor.angle=advanceSpindle(rotor.angle,state.rate,dt)
      let shot:Shot, opacity=0
      if(state.mode==='operations')shot=state.portrait?[3.2,2.25,-4.3,.25,1.6,0,47]:arc.operation
      else if(state.mode==='station'){
        const [, ,target,x,y,z]=arc.stations[state.station]!
        shot=[x,y,z,target,1.14,0,state.portrait?53:33]
      }else{
        shot=filmShot(state.elapsed,state.portrait)
        opacity=ease(Math.max(0,(state.elapsed-3350)/1650))
        if(state.playing && !state.reduced){
          const next=Math.min(5000,state.elapsed+Math.min(100,dt*1000))
          current.current.elapsed=next
          setElapsed(next)
          if(next===5000)setPlaying(false)
        }
      }
      const nextKey=state.mode+':'+(state.mode==='station'?state.station:'')+':'+state.portrait
      if(nextKey!==targetKey){from=lastShot;transitionAt=now;targetKey=nextKey}
      if(from){
        const progress=Math.min(1,(now-transitionAt)/850)
        shot=mix(from,shot,state.reduced?1:ease(progress))
        if(progress===1)from=undefined
      }
      lastShot=shot
      view.draw(shot,opacity,rotor.angle)
      if(!reported){reported=true;setStats({calls:view.stats.calls,triangles:view.stats.triangles,bytes:view.stats.bytes})}
      if(from || (state.mode==='film' && state.playing && !state.reduced) ||
          (state.mode==='operations' && state.rate>0))kick.current()
    }
    return () => {disposed=true;cancelAnimationFrame(frame);kick.current=()=>{};element.removeEventListener('webglcontextlost',lost);view?.dispose()}
  }, [])

  function enterOperations(){setMode('operations');setPlaying(false);setElapsed(5000)}
  function changeStation(index:number){setMode('station');setStation(Math.max(0,Math.min(arc.stations.length-1,index)));setPlaying(false)}
  return <div className={'meridian-live '+mode}>
    <canvas ref={canvas} aria-hidden="true" style={fallback?{display:'none'}:undefined}/>
    {fallback && <div className="meridian-static" role="status">3D unavailable · controls and telemetry remain accessible</div>}
    <div className="meridian-shade" aria-hidden="true" />
    <header className="meridian-head"><Link to="/" className="meridian-brand">SENTINEL</Link>
      <nav aria-label="Meridian navigation"><button onClick={()=>{setMode('film');setElapsed(5000);setPlaying(false)}}>The Long Shift</button>
        <button onClick={()=>changeStation(0)}>Drivetrain</button><Link to="/overview">The Evidence</Link></nav>
      <button onClick={enterOperations}>Operations ↗</button></header>
    <main>
      {mode==='film' && <><section className="meridian-title">
        <small>{elapsed<2700?'01 / 04 · Awakening':'Industrial intelligence / ARC'}</small>
        <h1>{elapsed<2700?<>Every machine<br/>has a limit.</>:<>The Long <em>Shift</em></>}</h1></section>
        <div className="meridian-transport"><button onClick={()=>{if(elapsed>=5000)setElapsed(0);setPlaying(!playing)}}>{playing?'Pause':'Play'}</button>
          <progress max="5000" value={elapsed}/><button onClick={()=>{setElapsed(5000);setPlaying(false)}}>Skip intro</button>
          <button onClick={()=>changeStation(0)}>Explore drivetrain ↓</button></div></>}
      {mode==='station' && <><section className="meridian-title"><small>Drivetrain / 0{station+1} — 06</small>
        <h1>{arc.stations[station]![0]}</h1><p>{arc.stations[station]![1]}</p></section>
        <div className="meridian-stations" aria-label="Mechanical stations">{arc.stations.map(([name],i)=><button key={name}
          aria-pressed={station===i} onClick={()=>changeStation(i)}>{name}</button>)}</div></>}
      {mode==='operations' && <div className="meridian-workspace">
        <div className="meridian-live-heading"><small>Authoritative simulation · {connection==='live'?'Connected':'Last known or unavailable'}</small>
          <h1>Meridian ARC</h1><p>Selected machine {selectedId ?? 'none'} · {machine?.lifecycle ?? 'Unavailable'}</p>
          <button onClick={()=>{setMode('station');setStation(0)}}>Inspect assembly ↗</button></div>
        <div className="meridian-live-panels"><section aria-label="Discovered machines"><h2>Machine fleet</h2>
          {roster.length===0?<p>Awaiting machine roster.</p>:roster.map(id=>{const item=snapshot!.machines.find(m=>m.machine_id===id)!
            return <button className="meridian-fleet" key={id} aria-pressed={selectedId===id} onClick={()=>setSelected(id)}>
              <b>{id}</b><span>{item.lifecycle} · {Math.round(item.actual_rpm)} RPM</span></button>})}</section>
          {generation && <FactoryPlayback />}
          <GuidedDemo selected={selectedId}/>
          {generation && <Scenario key={'scenario:'+identity+selectedId} generation={generation} selected={selectedId}/>}
          {selectedId&&generation&&<SelectedMachine key={'machine:'+identity+selectedId} id={selectedId} generation={generation}/>}</div>
        {machine&&<div className="meridian-rail" aria-label="Authoritative telemetry">
          {[['Actual RPM',machine.actual_rpm],['Commanded RPM',machine.commanded_rpm],['Requested load',machine.operating_load],
            ['Torque · Nm',machine.torque_nm],['Shaft power · W',machine.mechanical_power_w],['Air temp · K',machine.ambient_temperature_k],
            ['Process temp · K',machine.process_temperature_k],['Tool wear · min',machine.tool_wear_minutes],
            ['Cycles',machine.completed_cycles],['Physics sample · s',machine.physics_sample_time_seconds]].map(([label,value])=><div key={label}>
              <span>{label}</span><strong>{value==null?'—':Number(value).toFixed(label==='Requested load'?2:1)}</strong></div>)}
          </div>}
        {connection!=='live'&&<p className="meridian-stale" role="status">Retained values are stale. Commands and motion are suspended. <button onClick={()=>liveStore.retry()}>Retry connection</button></p>}
      </div>}
      <output className="meridian-render">{stats?`${stats.calls} calls · ${stats.triangles} triangles · ${(stats.bytes/1048576).toFixed(2)} MiB GLB`:fallback?'Static fallback':'Preparing 3D scene'}</output>
    </main>
  </div>
}
