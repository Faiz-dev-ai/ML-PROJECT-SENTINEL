import { useMemo, useState, type FormEvent } from 'react'
import { Link, useParams } from 'react-router-dom'
import { Play, Square, SlidersHorizontal } from 'lucide-react'
import { api } from '../api/client'
import type { Machine } from '../api/contracts'
import { useLive } from '../live/store'
import { useOperation } from '../live/operation'
import { Badge, Confirm, Empty, Heading, Lifecycle, Panel, Readout } from '../ui/components'
import { TelemetryChart } from '../ui/chart'
import { machineLabel, numeric, seconds, value } from '../ui/format'
import { ContextEmpty, Feedback, machineRoute, PredictionDetails } from './shared'

function MachineControl({ machine, generation }: { machine: Machine; generation: string }) {
  const op = useOperation()
  const [stop, confirmStop] = useState(false)
  const [validation, setValidation] = useState('')
  const changeable = machine.lifecycle === 'RUNNING' || machine.lifecycle === 'OFFLINE'
  const canStart = machine.lifecycle === 'OFFLINE' && machine.commanded_rpm > 0
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const load = form.get('load') === '' ? undefined : numeric(form.get('load'))
    const rpm = form.get('rpm') === '' ? undefined : numeric(form.get('rpm'))
    if (load === undefined && rpm === undefined) { setValidation('Enter a requested load or commanded RPM.'); return }
    if (rpm !== undefined && (!Number.isFinite(rpm) || rpm < 0 || (machine.lifecycle === 'RUNNING' && rpm === 0))) {
      setValidation('Enter a finite RPM. Use Stop machine to request zero RPM while running.'); return
    }
    if (load !== undefined && (!Number.isFinite(load) || load < 0 || load > 100)) {
      setValidation('Requested load must be between 0 and 100%.'); return
    }
    setValidation('')
    void op.run(() => api.controls(machine.machine_id, { load: load === undefined ? undefined : load / 100, rpm }), 'Backend accepted the control settings.', generation)
  }
  return <Panel title="Machine controls" meta={<SlidersHorizontal className="quiet" size={17} aria-hidden="true" />}>
    <div className="actions">
      <button className="primary" disabled={op.disabled || !canStart} onClick={() =>
        void op.run(() => api.machineAction(machine.machine_id, 'start'), 'Start accepted. Rotation changes as the simulation advances.', generation)}>
        <Play size={15} /> Start machine</button>
      <button disabled={op.disabled || machine.lifecycle !== 'RUNNING'} onClick={() => confirmStop(true)}><Square size={14} /> Stop machine</button>
    </div>
    <p className="caption controls-note">{machine.lifecycle === 'STOPPING' ? 'Stopping · the spindle is decelerating as simulation time advances.' :
      machine.lifecycle === 'OFFLINE' && !canStart ? 'Set a positive commanded RPM before starting.' :
      'Start and stop requests take effect as the simulation advances.'}</p>
    <dl className="control-targets" aria-label="Current requested settings">
      <Readout label="Requested load" data={machine.operating_load * 100} unit="%" />
      <Readout label="Commanded speed" data={machine.commanded_rpm} unit="RPM" />
    </dl>
    <form className="form-stack divided" onSubmit={submit}>
      <fieldset disabled={op.disabled || !changeable}>
        <label>Requested load (%) <input name="load" type="number" min="0" max="100" step="any" placeholder={value(machine.operating_load*100)} /></label>
        <label>Commanded speed (RPM) <input name="rpm" type="number" min="0" step="any" placeholder={value(machine.commanded_rpm)} /></label>
        <button type="submit">Apply controls</button>
      </fieldset>
    </form>
    {validation && <p role="alert" className="feedback error">{validation}</p>}
    <Feedback feedback={op.feedback} />
    {stop && <Confirm heading="Stop this machine?" detail="Cutting disengages and the spindle decelerates as simulation time advances."
      action="Confirm stop" onCancel={() => confirmStop(false)} onConfirm={() => {
        confirmStop(false)
        void op.run(() => api.machineAction(machine.machine_id, 'stop'), 'Stop accepted. Check actual RPM for deceleration.', generation)
      }} />}
  </Panel>
}

export default function Machines() {
  const { machineId } = useParams()
  const machines = useLive(s => s.state?.machines)
  const generation = useLive(s => s.state?.generation)
  const time = useLive(s => s.state?.simulation_time)
  const records = useLive(s => s.records.telemetry)
  const selected = machineId ? machines?.find(m => m.machine_id === machineId) : machines?.[0]
  const rows = useMemo(() => records.filter(row => row.machine_id === selected?.machine_id && row.generation === generation), [records, selected?.machine_id, generation])
  return <>
    <Heading name="Machine inspector" area="Factory operations" description="Live machine state, operating requests and measured telemetry." />
    {!machines || !generation ? <ContextEmpty /> : <>
      <nav aria-label="Machines" className="subnav">{machines.map(m => <Link key={m.machine_id} aria-current={m.machine_id === selected?.machine_id ? 'page' : undefined}
        to={machineRoute(m.machine_id)}>{machineLabel(m.machine_id)}</Link>)}</nav>
      {selected ? <>
        <section className="status-band machine-band">
          <div className="status-band-label"><span className="section-kicker">MACHINE IDENTIFIER</span>
            <h2>{machineLabel(selected.machine_id)}</h2><p className="mono">{selected.machine_id} · {seconds(time)}</p></div>
          <div className="actions">
            <Lifecycle status={selected.lifecycle} />
            <Badge label={selected.fault_active ? 'Active fault' : 'No active fault'} tone={selected.fault_active ? 'warn' : 'neutral'} />
            <Badge label={selected.maintenance_active ? 'Maintenance active' : 'No active maintenance'} tone={selected.maintenance_active ? 'info' : 'neutral'} />
          </div>
        </section>
        <div className="detail-grid">
          <Panel title="Live measurements"><dl className="readout-grid">
            <Readout label="Actual speed" data={selected.actual_rpm} unit="RPM" />
            <Readout label="Torque" data={selected.torque_nm} unit="N·m" />
            <Readout label="Mechanical power" data={selected.mechanical_power_w} unit="W" />
            <Readout label="Process temperature" data={selected.process_temperature_k} unit="K" />
            <Readout label="Ambient temperature" data={selected.ambient_temperature_k} unit="K" />
            <Readout label="Dataset tool wear" data={selected.tool_wear_minutes} unit="min" />
            <Readout label="Active cutting time" data={selected.active_cutting_minutes} unit="min" />
          </dl></Panel>
          <MachineControl key={generation + ':' + selected.machine_id} machine={selected} generation={generation} />
        </div>
        <Panel title="Telemetry samples"><TelemetryChart key={generation + ':' + selected.machine_id} rows={rows} endTime={time} /></Panel>
        <Panel title="Latest prediction"><PredictionDetails record={selected.latest_prediction} now={time} /></Panel>
      </> : <Empty>That machine is unavailable. Select a machine from the roster.</Empty>}
    </>}
  </>
}
