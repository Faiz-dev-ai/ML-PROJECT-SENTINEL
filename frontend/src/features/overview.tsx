import { useMemo, useState } from 'react'
import { Activity, Boxes, CircleAlert, Pause, Play, Radio, Wrench } from 'lucide-react'
import { Link } from 'react-router-dom'
import { useLive } from '../live/store'
import { ExternalArrow, Heading, Lifecycle, Panel } from '../ui/components'
import { TelemetryChart } from '../ui/chart'
import { lifecycle } from '../api/contracts'
import { machineLabel, seconds } from '../ui/format'
import { ContextEmpty, Events, Fleet, machineRoute } from './shared'

export default function Overview() {
  const machines = useLive(s => s.state?.machines)
  const generation = useLive(s => s.state?.generation)
  const time = useLive(s => s.state?.simulation_time)
  const playing = useLive(s => s.state?.scheduler.playing)
  const telemetry = useLive(s => s.records.telemetry)
  const events = useLive(s => s.records.event)
  const [selected, select] = useState('')
  const machine = machines?.find(m => m.machine_id === selected) ?? machines?.find(m => m.lifecycle === 'RUNNING') ?? machines?.[0]
  const rows = useMemo(() => telemetry.filter(row => row.generation === generation && row.machine_id === machine?.machine_id), [telemetry, generation, machine?.machine_id])
  const recent = useMemo(() => events.filter(row => row.generation === generation).slice(-5), [events, generation])
  const summary = machines && [
    { label: 'Machines running', main: machines.filter(m => m.lifecycle === 'RUNNING').length, detail: machines.filter(m => m.lifecycle === 'OFFLINE').length + ' offline · ' + machines.filter(m => m.lifecycle === 'STOPPING').length + ' stopping', icon: Boxes, style: 'mint' },
    { label: 'Active faults', main: machines.filter(m => m.fault_active).length, detail: 'Machines with a fault', icon: CircleAlert, style: 'amber' },
    { label: 'Maintenance', main: machines.filter(m => m.maintenance_active).length, detail: machines.filter(m => m.lifecycle === 'FAILED').length + ' failed', icon: Wrench, style: 'blue' },
    { label: 'High ML risk', main: machines.some(m => m.latest_prediction?.disposition === 'accepted' && m.latest_prediction.prediction.risk_level !== 'unknown')
      ? machines.filter(m => m.latest_prediction?.disposition === 'accepted' && m.latest_prediction.prediction.risk_level === 'high').length : '—',
      detail: machines.filter(m => m.latest_prediction?.disposition === 'accepted').length + ' machines with accepted predictions', icon: Activity, style: 'quiet' },
  ]
  return <>
    <Heading area="Factory operations" name="Factory overview" description="Machine state, spindle telemetry and operational events."
      actions={<Link className="button primary" to="/simulation"><Radio size={16} /> Simulation lab <ExternalArrow /></Link>} />
    {!machines ? <ContextEmpty /> : <>
      <section className="status-band overview-status" aria-label="Factory status">
        <div className="status-band-label">
          {playing ? <Play size={15} className="playback-symbol running" aria-hidden="true" /> : <Pause size={15} className="playback-symbol" aria-hidden="true" />}
          <h2>{playing ? 'Playback running' : 'Playback paused'}</h2>
          <p>{machines.length} discovered {machines.length === 1 ? 'machine' : 'machines'} · {seconds(time)} simulation time</p></div>
        <div className="band-generation"><span className="caption">ACTIVE GENERATION</span><b title={generation}>{generation?.slice(0, 8)}</b></div>
      </section>
      <div className="metrics">
        {summary?.map(({label, main, detail, icon: Icon, style}) => <section className="metric" key={label}>
          <header><span>{label}</span><Icon size={17} className={style} aria-hidden="true" /></header>
          <strong>{main}</strong><p>{detail}</p>
        </section>)}
      </div>
      <div className="overview-grid">
        <Panel title="Spindle telemetry" meta={machine && <Link className="text-link" to={machineRoute(machine.machine_id)}>Inspect <ExternalArrow /></Link>}>
          {machine && <label className="inline-field"><span>Machine</span>
            <select value={machine.machine_id} onChange={e => select(e.target.value)}>{machines.map(m =>
              <option key={m.machine_id} value={m.machine_id}>{machineLabel(m.machine_id)}</option>)}</select></label>}
          <TelemetryChart key={generation + ':' + machine?.machine_id} rows={rows} endTime={time} compact />
        </Panel>
        <Panel title="Event log" meta={<Link className="text-link" to="/history?kind=event">History <ExternalArrow /></Link>}>
          <Events rows={recent} />
          <div className="fleet-breakdown"><h3>Lifecycle distribution</h3>
            <ul aria-label="Machines by lifecycle">{lifecycle.options.map(status => <li key={status}>
              <Lifecycle status={status} /><strong>{machines.filter(m => m.lifecycle === status).length}</strong>
            </li>)}</ul>
          </div>
        </Panel>
      </div>
      <Fleet />
    </>}
  </>
}
