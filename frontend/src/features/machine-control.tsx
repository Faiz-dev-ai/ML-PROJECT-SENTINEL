import { useState, type FormEvent } from 'react'
import { Play, Square, SlidersHorizontal } from 'lucide-react'
import { api } from '../api/client'
import type { Machine } from '../api/contracts'
import { useOperation } from '../live/operation'
import { Confirm, Panel, Readout } from '../ui/components'
import { numeric, value } from '../ui/format'
import { Feedback } from './shared'

export function MachineControl({ machine, generation }: { machine: Machine; generation: string }) {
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
    void op.run(() => api.controls(machine.machine_id, { load: load === undefined ? undefined : load / 100, rpm }, generation), 'Backend accepted the control settings.', generation)
  }
  return <Panel title="Machine controls" meta={<SlidersHorizontal className="quiet" size={17} aria-hidden="true" />}>
    <div className="actions">
      <button className="primary" disabled={op.disabled || !canStart} onClick={() =>
        void op.run(() => api.machineAction(machine.machine_id, 'start', generation), 'Start accepted. Rotation changes as the simulation advances.', generation)}>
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
        void op.run(() => api.machineAction(machine.machine_id, 'stop', generation), 'Stop accepted. Check actual RPM for deceleration.', generation)
      }} />}
  </Panel>
}
