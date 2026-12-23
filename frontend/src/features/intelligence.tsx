import { useState } from 'react'
import { BrainCircuit } from 'lucide-react'
import { Link } from 'react-router-dom'
import { api } from '../api/client'
import { useOperation } from '../live/operation'
import { useLive } from '../live/store'
import { Badge, ExternalArrow, Heading, Panel } from '../ui/components'
import { machineLabel, provenanceLabel, title } from '../ui/format'
import { ContextEmpty, Feedback, InterventionDetails, PredictionDetails } from './shared'

export default function Intelligence() {
  const service = useLive(s => s.state?.intelligence)
  const generation = useLive(s => s.state?.generation)
  const time = useLive(s => s.state?.simulation_time)
  const machines = useLive(s => s.state?.machines)
  const records = useLive(s => s.records.intervention)
  const [selected, setSelected] = useState('')
  const machine = machines?.find(m => m.machine_id === selected) ?? machines?.[0]
  const op = useOperation()
  const available = service && service.availability !== 'unconfigured'
  const safe = service?.mode === 'monitoring_only' && !service.autonomous_permitted
  const recent = records.filter(r => r.kind === 'intervention' && r.generation === generation && r.machine_id === machine?.machine_id).slice(-3).reverse()
  return <>
    <Heading name="Intelligence" area="Decision support" description="Prediction validity, model evidence and recorded intervention outcomes."
      actions={<Link className="button" to="/history?kind=intervention">Intervention history <ExternalArrow /></Link>} />
    {!service || !generation ? <ContextEmpty /> : <>
      <section className="status-band"><div className="status-band-label">
        <span className="section-kicker">INTELLIGENCE SERVICE</span><h2>{title(service.availability)}</h2>
        <p>{service.availability === 'unconfigured' ? 'Configure the backend intelligence service to receive predictions.' :
          service.last_error ? title(service.last_error) : 'Availability reflects the last backend inference attempt.'}</p>
      </div><div className="actions">
        <Badge label={title(service.mode)} tone={safe ? 'info' : 'warn'} />
        {service.provenance && <Badge label={provenanceLabel(service.provenance)} tone={service.provenance === 'test_fixture' ? 'warn' : 'neutral'} />}
      </div></section>
      <div className="detail-grid intelligence-grid">
        <Panel title="Latest prediction" meta={<BrainCircuit size={18} className="quiet" aria-hidden="true" />}>
          <div className="actions intelligence-picker">
            <label className="inline-field"><span>Prediction machine</span>
              <select value={machine?.machine_id ?? ''} onChange={e => setSelected(e.target.value)}>
                {machines?.map(m => <option value={m.machine_id} key={m.machine_id}>{machineLabel(m.machine_id)}</option>)}
              </select></label>
            <button disabled={op.disabled || !available || !safe || !machine || machine.lifecycle !== 'RUNNING'}
              onClick={() => {
                if (machine) void op.run(() => api.infer(machine.machine_id, generation), 'Inference response recorded. Review the disposition below.', generation)
              }}>Request inference</button>
          </div>
          {!safe && <p className="caption">Manual inference requires backend monitoring mode with autonomous permission disabled.</p>}
          <Feedback feedback={op.feedback} />
          <PredictionDetails record={machine?.latest_prediction ?? null} now={time} />
        </Panel>
        <Panel title="Recent interventions">
          {recent.length ? recent.map(r => r.kind === 'intervention' && <InterventionDetails key={r.id} record={r.payload} />)
            : <p className="caption">No intervention outcomes recorded for this machine in the current generation.</p>}
        </Panel>
      </div>
    </>}
  </>
}
