import { useState, type FormEvent } from 'react'
import { useSearchParams } from 'react-router-dom'
import { Play, Pause, RotateCcw, SkipForward, FlaskConical } from 'lucide-react'
import { api } from '../api/client'
import { faultInput, faultKinds, maintenanceInput, maintenanceKinds, schedulerInput } from '../api/contracts'
import { useOperation } from '../live/operation'
import { useLive } from '../live/store'
import { Badge, Confirm, Heading, Panel } from '../ui/components'
import { machineLabel, numeric, seconds, title } from '../ui/format'
import { ContextEmpty, Feedback } from './shared'

type Confirmation = { heading: string; detail: string; label: string; action: () => Promise<unknown>; success: string; reset?: boolean }

export function Scenario({ generation, selected }: { generation: string; selected?: string | null }) {
  const machines = useLive(s => s.state?.machines)
  const op = useOperation()
  const [params] = useSearchParams()
  const [id, setId] = useState(() => params.get('machine') ?? '')
  const [confirm, setConfirm] = useState<Confirmation>()
  const [validation, setValidation] = useState('')
  const machine = selected === undefined ? machines?.find(m => m.machine_id === id) ?? machines?.[0]
    : machines?.find(m => m.machine_id === selected)
  const canMaintain = !!machine && ['OFFLINE', 'FAILED'].includes(machine.lifecycle) && machine.actual_rpm === 0
  function fault(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    if (!machine) return
    const f = new FormData(e.currentTarget)
    const result = faultInput.safeParse({ fault_id: f.get('fault_id'), kind: f.get('kind'), severity: numeric(f.get('severity')),
      injection_time: numeric(f.get('injection_time')), progression_rate: numeric(f.get('progression_rate')) })
    if (!result.success) { setValidation('Check the identifier, severity, time and progression rate.'); return }
    setValidation('')
    setConfirm({ heading: 'Schedule this fault?', label: 'Confirm scheduling',
      detail: title(result.data.kind) + ' fault for ' + machineLabel(machine.machine_id) + ' at ' + seconds(result.data.injection_time) + ' simulation time.',
      action: () => api.fault(machine.machine_id, result.data, generation), success: 'Fault schedule accepted. See the event log for activation.' })
  }
  function maintain(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    if (!machine) return
    const f = new FormData(e.currentTarget)
    const result = maintenanceInput.safeParse({ kind: f.get('kind'), duration_seconds: numeric(f.get('duration_seconds')) })
    if (!result.success) { setValidation('Supply a positive maintenance duration.'); return }
    setValidation('')
    setConfirm({ heading: 'Begin maintenance?', label: 'Confirm maintenance',
      detail: title(result.data.kind) + ' for ' + machineLabel(machine.machine_id) + ' over ' + seconds(result.data.duration_seconds) + ' of simulation time.',
      action: () => api.maintenance(machine.machine_id, result.data, generation), success: 'Maintenance request accepted.' })
  }
  return <Panel title="Faults and maintenance" meta={<FlaskConical size={18} className="quiet" aria-hidden="true" />}>
    <label className="inline-field"><span>Scenario machine</span><select value={machine?.machine_id ?? ''} disabled={selected !== undefined || !machines?.length || op.busy || !!confirm}
      onChange={e => setId(e.target.value)}>{machines?.map(m => <option key={m.machine_id} value={m.machine_id}>{machineLabel(m.machine_id)}</option>)}</select></label>
    <div className="scenario-grid">
      <form className="form-stack" onSubmit={fault}>
        <h3>Schedule a fault</h3>
        <p className="caption">The fault activates on a simulation step at the requested absolute time.</p>
        <fieldset disabled={op.disabled || !machine}>
          <label>Fault ID <input name="fault_id" required maxLength={64} pattern="[A-Za-z0-9_\-]+" placeholder="cooling_test" /></label>
          <label>Fault kind <select name="kind">{faultKinds.map(k => <option key={k} value={k}>{title(k)}</option>)}</select></label>
          <label>Severity (0–1) <input name="severity" type="number" required min="0" max="1" step="any" defaultValue=".2" /></label>
          <label>Injection time (s) <input name="injection_time" type="number" required min="0" step="any" placeholder="Absolute simulation time" /></label>
          <label>Progression per active second <input name="progression_rate" type="number" required min="0" step="any" defaultValue="0" /></label>
          <button type="submit">Review fault schedule</button>
        </fieldset>
      </form>
      <form className="form-stack" onSubmit={maintain}>
        <h3>Maintenance</h3>
        <p className="caption">Requires an offline or failed machine at zero actual RPM.</p>
        <fieldset disabled={op.disabled || !canMaintain}>
          <label>Maintenance kind <select name="kind">{maintenanceKinds.map(k => <option key={k} value={k}>{title(k)}</option>)}</select></label>
          <label>Maintenance duration (s) <input name="duration_seconds" type="number" required min="0" step="any" defaultValue="5" /></label>
          <button type="submit">Review maintenance</button>
        </fieldset>
      </form>
    </div>
    {validation && <p role="alert" className="feedback error">{validation}</p>}
    <Feedback feedback={op.feedback} />
    {confirm && <Confirm heading={confirm.heading} detail={confirm.detail} action={confirm.label}
      onCancel={() => setConfirm(undefined)} onConfirm={() => { setConfirm(undefined); void op.run(confirm.action, confirm.success, generation) }} />}
  </Panel>
}

export default function Simulation() {
  const state = useLive(s => s.state?.scheduler)
  const intelligence = useLive(s => s.state?.intelligence)
  const op = useOperation()
  const [resetGeneration, setResetGeneration] = useState<string | null>(null)
  const [validation, setValidation] = useState('')
  const [pausedGeneration, setPausedGeneration] = useState<string | null>(null)
  if (!state || !intelligence) return <><Heading name="Simulation lab" area="Factory operations" /><ContextEmpty /></>
  const generation = state.generation
  const resuming = pausedGeneration === generation || state.simulation_time > 0
  const monitoringSafe = intelligence.mode === 'monitoring_only' && !intelligence.autonomous_permitted
  const apply = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    const f = new FormData(e.currentTarget)
    const result = schedulerInput.safeParse({ speed: numeric(f.get('speed')), step_seconds: numeric(f.get('step_seconds')),
      ...(monitoringSafe ? { inference_interval: numeric(f.get('inference_interval')), inference_enabled: f.has('inference_enabled') } : {}) })
    if (!result.success || (result.data.inference_enabled && !monitoringSafe)) {
      setValidation('Check the playback limits and the backend monitoring mode.'); return
    }
    setValidation('')
    void op.run(() => api.configure(result.data, generation), 'Scheduler configuration accepted.', generation)
  }
  const step = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    const duration = numeric(new FormData(e.currentTarget).get('seconds'))
    if (!Number.isFinite(duration) || duration < 0 || duration > 400) { setValidation('Enter 0–400 simulation seconds. The server can apply a lower maximum.'); return }
    setValidation('')
    void op.run(() => api.step(duration, generation), 'Manual step accepted.', generation)
  }
  return <>
    <Heading name="Simulation lab" area="Factory operations" description="Manage the simulation clock, monitoring cadence and fault scenarios." />
    <section className="status-band"><div className="status-band-label"><span className="section-kicker">SIMULATION TIME</span>
      <h2 className="mono">{seconds(state.simulation_time)}</h2><p>Generation {generation.slice(0, 8)}</p></div>
      <Badge label={state.playing ? 'Playback running' : 'Playback paused'} tone={state.playing ? 'ok' : 'neutral'} /></section>
    <div className="detail-grid">
      <Panel title="Playback controls">
        <div className="actions">
          {state.playing ? <button className="primary" disabled={op.disabled} onClick={() =>
            void op.run(async () => { const result = await api.scheduler('pause', generation); setPausedGeneration(generation); return result }, 'Playback paused.', generation)}>
            <Pause size={16} /> Pause</button> :
            <button className="primary" disabled={op.disabled} onClick={() =>
              void op.run(() => api.scheduler(resuming ? 'resume' : 'play', generation), 'Playback accepted.', generation)}>
              <Play size={16} /> {resuming ? 'Resume' : 'Play'}</button>}
          <button disabled={op.disabled} onClick={() => setResetGeneration(generation)}><RotateCcw size={15} /> Reset simulation</button>
        </div>
        <p className="caption controls-note">Start offline machines in the Machine Inspector. Playback advances the simulation clock.</p>
        <form className="form-stack divided" onSubmit={step}>
          <fieldset disabled={op.disabled || state.playing}>
            <label>Manual step (s) <input name="seconds" type="number" min="0" max="400" step="any" required defaultValue="1" /></label>
            <button type="submit"><SkipForward size={15} /> Advance simulation</button>
          </fieldset>
        </form>
        {state.last_error && <p className="feedback error" role="alert">Playback stopped · {title(state.last_error)}</p>}
      </Panel>
      <Panel title="Scheduler settings" meta={<Badge label={title(state.inference_status)} tone={state.inference_in_flight ? 'info' : 'neutral'} />}>
        <form className="form-stack" onSubmit={apply} key={[generation, state.speed, state.step_seconds, state.inference_interval, state.inference_enabled, monitoringSafe].join(':')}>
          <fieldset disabled={op.disabled}>
            <label>Playback speed (×) <input name="speed" type="number" min=".1" max="16" step="any" required defaultValue={state.speed} /></label>
            <label>Automatic step (s) <input name="step_seconds" type="number" min=".01" max="400" step="any" required defaultValue={state.step_seconds} /></label>
            <label>Inference interval (s) <input name="inference_interval" type="number" min=".01" max="3600" step="any" required disabled={!monitoringSafe} defaultValue={state.inference_interval} /></label>
            <label className="check"><input name="inference_enabled" type="checkbox" defaultChecked={state.inference_enabled}
              disabled={!monitoringSafe} /> Schedule monitoring inference</label>
            <p className="caption">{monitoringSafe ? 'Step duration is subject to the server’s configured maximum.' : 'Monitoring controls require a backend with autonomous permission disabled.'}</p>
            <button type="submit">Apply scheduler settings</button>
          </fieldset>
        </form>
      </Panel>
    </div>
    {validation && <p role="alert" className="feedback error">{validation}</p>}
    <Feedback feedback={op.feedback} />
    <Scenario key={generation} generation={generation} />
    {resetGeneration === generation && <Confirm heading="Reset the simulation?" detail="Playback pauses and a new generation starts at zero. Persisted history stays available. Existing fault schedules replay."
      action="Confirm reset" onCancel={() => setResetGeneration(null)} onConfirm={() => {
        setResetGeneration(null); setPausedGeneration(null); void op.run(() => api.reset(resetGeneration), 'Simulation reset accepted.', resetGeneration, true)
      }} />}
  </>
}
