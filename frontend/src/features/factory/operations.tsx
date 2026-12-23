import { useEffect, useId, useRef, useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../../api/client'
import { useOperation } from '../../live/operation'
import { liveStore, useLive } from '../../live/store'
import { Badge, Confirm, Lifecycle, Panel, Readout } from '../../ui/components'
import { machineLabel, numeric, seconds, title, value } from '../../ui/format'
import { Feedback, machineRoute, PredictionDetails, InterventionDetails } from '../shared'
import { MachineControl } from '../machine-control'
import { canPrepareDemo, runDemo, type DemoPlan, type DemoResult } from './demo'
import { scenarios } from './demo-presets'

export function FactoryPlayback({ showSelected }: { showSelected?: () => void }) {
  const state = useLive(s => s.state?.scheduler)
  const intelligence = useLive(s => s.state?.intelligence)
  const op = useOperation()
  const [reset, setReset] = useState(false)
  const [paused, setPaused] = useState(false)
  const [validation, setValidation] = useState('')
  if (!state) return null
  const scheduler = state
  const resuming = paused || scheduler.simulation_time > 0
  const unsafePlayback = scheduler.inference_enabled && (intelligence?.mode !== 'monitoring_only' || intelligence.autonomous_permitted)
  function apply(e: FormEvent<HTMLFormElement>, kind: 'speed' | 'step') {
    e.preventDefault()
    const number = numeric(new FormData(e.currentTarget).get(kind))
    if (!Number.isFinite(number) || (kind === 'speed' ? number < .1 || number > 16 : number < 0 || number > 400)) {
      setValidation(kind === 'speed' ? 'Enter a playback speed from 0.1 to 16×.' : 'Enter 0 to 400 simulation seconds. The server may apply a lower limit.')
      return
    }
    setValidation('')
    if (kind === 'speed') void op.run(() => api.configure({ speed: number }, scheduler.generation), 'Playback speed accepted.', scheduler.generation)
    else void op.run(() => api.step(number, scheduler.generation), 'Manual step accepted.', scheduler.generation)
  }
  return <section className="factory-playback" aria-label="Factory playback">
    <div className="actions">
      <button className="primary" disabled={op.disabled || (!scheduler.playing && unsafePlayback)} onClick={() => {
        if (scheduler.playing) void op.run(async () => { await api.scheduler('pause', scheduler.generation); setPaused(true) }, 'Playback paused.', scheduler.generation)
        else void op.run(() => api.scheduler(resuming ? 'resume' : 'play', scheduler.generation), 'Playback accepted.', scheduler.generation)
      }}>{scheduler.playing ? 'Pause' : resuming ? 'Resume' : 'Play'}</button>
      <span className="mono">{seconds(scheduler.simulation_time)} · {value(scheduler.speed)}×</span>
      <Link className="button" to="/simulation">Simulation lab</Link>
      {showSelected && <button onClick={showSelected}>Selected machine controls ↓</button>}
    </div>
    {unsafePlayback && <p className="caption">Starting playback requires scheduled inference to be disabled or configured for monitoring only.</p>}
    <details className="factory-playback-settings">
      <summary>Playback settings</summary>
      <div className="actions">
        <form className="actions" onSubmit={e => apply(e, 'speed')} key={scheduler.speed}>
          <label>Playback speed (×) <input name="speed" type="number" required min=".1" max="16" step="any" defaultValue={scheduler.speed} disabled={op.disabled} /></label>
          <button disabled={op.disabled}>Apply speed</button>
        </form>
        <form className="actions" onSubmit={e => apply(e, 'step')}>
          <label>Manual step (s) <input name="step" type="number" required min="0" max="400" step="any" defaultValue="1" disabled={op.disabled || scheduler.playing} /></label>
          <button disabled={op.disabled || scheduler.playing}>Advance simulation</button>
        </form>
        <button disabled={op.disabled} onClick={() => setReset(true)}>Reset simulation</button>
      </div>
      <p className="caption">Playback advances time. Start the selected machine separately or launch a guided scenario.</p>
    </details>
    {validation && <p role="alert" className="feedback error">{validation}</p>}
    {scheduler.last_error && <p role="alert" className="feedback error">Playback stopped · {title(scheduler.last_error)}</p>}
    <Feedback feedback={op.feedback} />
    {reset && <Confirm heading="Reset the simulation?" action="Confirm reset"
      detail="Playback pauses and a new generation starts at zero. Existing fault schedules replay and persisted history remains available."
      onCancel={() => setReset(false)} onConfirm={() => {
        setReset(false)
        void op.run(() => api.reset(scheduler.generation), 'Simulation reset accepted.', scheduler.generation, true)
      }} />}
  </section>
}

export function SelectedMachine({ id, generation }: { id: string; generation: string }) {
  const machine = useLive(s => s.state?.machines.find(m => m.machine_id === id))
  const time = useLive(s => s.state?.simulation_time)
  const service = useLive(s => s.state?.intelligence)
  const connection = useLive(s => s.connection)
  const interventions = useLive(s => s.records.intervention)
  if (!machine) return null
  const latestOutcome = interventions.filter(row => row.kind === 'intervention' && row.machine_id === id && row.generation === generation).at(-1)
  return <section id="factory-machine-details" tabIndex={-1} className="factory-context" aria-label="Selected machine details">
    <header className="factory-context-heading">
      <div><h2>{machineLabel(id)}</h2><span className="caption mono">{id} · {seconds(time)}</span></div>
      <div className="actions">
        <Lifecycle status={machine.lifecycle} />
        <Badge label={machine.fault_active ? 'Active fault' : 'No active fault'} tone={machine.fault_active ? 'warn' : 'neutral'} />
        <Badge label={machine.maintenance_active ? 'Maintenance active' : 'No active maintenance'} tone={machine.maintenance_active ? 'info' : 'neutral'} />
        {connection !== 'live' && <Badge label="Last known readings" tone="warn" />}
        <Link className="button" to={machineRoute(id)}>Open detailed inspector</Link>
      </div>
    </header>
    <div className="detail-grid">
      <Panel title="Machine telemetry">
        <dl className="readout-grid" aria-label="Observed telemetry">
          <Readout label="Actual spindle speed" data={machine.actual_rpm} unit="RPM" />
          <Readout label="Torque" data={machine.torque_nm} unit="N·m" />
          <Readout label="Mechanical power" data={machine.mechanical_power_w} unit="W" />
          <Readout label="Process temperature" data={machine.process_temperature_k} unit="K" />
        </dl>
        <details className="factory-details">
          <summary>More measurements</summary>
          <dl className="readout-grid">
            <Readout label="Ambient temperature" data={machine.ambient_temperature_k} unit="K" />
            <Readout label="Dataset tool wear" data={machine.tool_wear_minutes} unit="min" />
            <Readout label="Active cutting time" data={machine.active_cutting_minutes} unit="min" />
          </dl>
        </details>
        <div className="actions"><Link to={'/simulation?machine=' + encodeURIComponent(id)}>Faults and maintenance for this machine</Link></div>
      </Panel>
      <MachineControl machine={machine} generation={generation} />
    </div>
    <details className="panel factory-details">
      <summary>Intelligence · {service ? title(service.availability) : 'Unavailable'}</summary>
      <p className="caption">Prediction and recorded command outcome are separate from machine condition.</p>
      <PredictionDetails record={machine.latest_prediction} now={time} historical={connection !== 'live'} />
      {latestOutcome?.kind === 'intervention' && latestOutcome.payload.correlation.request_id !== machine.latest_prediction?.intervention?.correlation.request_id &&
        <><h3>Latest other recorded intervention</h3><InterventionDetails record={latestOutcome.payload} /></>}
      <div className="actions"><Link className="button" to="/intelligence">Intelligence monitoring</Link>
        <Link className="button" to="/history?kind=intervention">Intervention history</Link></div>
    </details>
  </section>
}

export function GuidedDemo({ selected }: { selected: string | null }) {
  const op = useOperation()
  const machine = useLive(s => s.state?.machines.find(m => m.machine_id === selected))
  const ready = useLive(s => !!(s.state && selected && canPrepareDemo(s.state, selected)))
  const timeline = useLive(s => s.state ? s.state.run_id + ':' + s.state.generation : '')
  const scenarioId = useId()
  const [preset, setPreset] = useState(scenarios[0]!.id)
  const [plan, setPlan] = useState<DemoPlan | null>(null)
  const [accepted, setAccepted] = useState<readonly string[]>([])
  const [result, setResult] = useState<DemoResult>()
  if (plan && (plan.run + ':' + plan.generation !== timeline || selected !== plan.machineId)) setPlan(null)
  const [running, setRunning] = useState(false)
  const [cancelling, setCancelling] = useState(false)
  const active = useRef<AbortController | null>(null)
  useEffect(() => () => {
    active.current?.abort()
    active.current = null
  }, [])
  const scenario = scenarios.find(s => s.id === preset)!

  function review() {
    const state = liveStore.get().state
    const current = state?.machines.find(m => m.machine_id === machine?.machine_id)
    if (op.disabled || !state || !current || !canPrepareDemo(state, current.machine_id)) return
    setPlan({ scenario, machineId: current.machine_id, run: state.run_id, generation: state.generation, time: state.simulation_time,
      priorLoad: current.operating_load, priorRPM: current.commanded_rpm, faultId: 'demo-' + scenario.id + '-' + crypto.randomUUID() })
  }
  function launch(current: DemoPlan) {
    setPlan(null)
    if (active.current || op.disabled) return
    void op.run(async () => {
      const controller = new AbortController()
      active.current = controller
      setRunning(true)
      setCancelling(false)
      setResult(undefined)
      setAccepted([])
      try {
        const outcome = await runDemo(current, controller.signal, step => {
          if (active.current === controller) setAccepted(previous => [...previous, step])
        })
        if (active.current === controller) setResult(outcome)
      } finally {
        if (active.current === controller) {
          active.current = null
          setRunning(false)
        }
      }
    }, '', current.generation)
  }
  return <details className="panel factory-details">
    <summary>Guided demonstration</summary>
    <label htmlFor={scenarioId}>Scenario</label>
    <select id={scenarioId} value={preset} disabled={running || !!plan} onChange={e => setPreset(e.target.value)}>
      {scenarios.map(s => <option key={s.id} value={s.id}>{s.label}</option>)}
    </select>
    <p>{scenario.purpose}</p>
    <p className="caption">{machine ? machineLabel(machine.machine_id) + ' · ' : 'Select a machine · '}{value(scenario.load * 100)}% requested load · {scenario.rpm} commanded RPM
      {scenario.fault && ' · fault in ' + seconds(scenario.fault.delay) + ' of simulation time'}</p>
    {!ready && <p className="caption">Select an offline machine with no active fault, pause playback, and use monitoring-only mode with autonomous permission disabled.</p>}
    <div className="actions">
      <button disabled={op.disabled || !ready} onClick={review}>Review demonstration</button>
      {running && <button disabled={cancelling} onClick={() => { active.current?.abort(); setCancelling(true) }}>
        {cancelling ? 'Waiting for in-flight request…' : 'Cancel remaining steps'}</button>}
    </div>
    <Feedback feedback={op.feedback?.error ? op.feedback : null} />
    {running && <p role="status">{cancelling ? 'Cancelling after the current request returns.' : 'Preparing demonstration…'}</p>}
    {result && <p role={result.status === 'failed' ? 'alert' : 'status'}>{result.detail} {result.status !== 'completed' && 'Review machine and playback state. Accepted steps are retained.'}</p>}
    {accepted.length > 0 && <ol aria-label="Accepted demonstration steps">{accepted.map(step => <li key={step}>{step}</li>)}</ol>}
    {plan && <Confirm heading={'Launch ' + plan.scenario.label.toLowerCase() + '?'} action="Launch demonstration" onCancel={() => setPlan(null)} onConfirm={() => launch(plan)}
      detail={<>
        <p>Set {machineLabel(plan.machineId)} from {value(plan.priorLoad * 100)}% load and {value(plan.priorRPM)} RPM to {value(plan.scenario.load * 100)}% and {plan.scenario.rpm} RPM.</p>
        {plan.scenario.fault && <p>Schedule {title(plan.scenario.fault.kind)} for {seconds(plan.time + plan.scenario.fault.delay)}, at severity {plan.scenario.fault.severity} with progression {plan.scenario.fault.progression_rate} per cutting second.</p>}
        <p>Then start the machine and play at the current speed. Existing fault schedules are retained. Accepted steps remain applied if a later step fails. A particular failure or prediction is never guaranteed.</p>
      </>} />}
  </details>
}
