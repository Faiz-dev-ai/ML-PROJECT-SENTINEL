import { Link } from 'react-router-dom'
import type { HistoryRecord, Intervention, Prediction } from '../api/contracts'
import { useLive } from '../live/store'
import { Badge, Empty, Lifecycle, Panel } from '../ui/components'
import { machineLabel, provenanceLabel, seconds, title, value } from '../ui/format'

export const machineRoute = (id: string) => '/machines/' + encodeURIComponent(id)
export function ContextEmpty() {
  const connection = useLive(s => s.connection)
  return <Empty error={connection === 'stale' || connection === 'disconnected' || connection === 'incompatible'}>
    {connection === 'connecting' ? 'Waiting for the first backend snapshot.' : 'No live snapshot. Check the connection and retry from the status banner.'}
  </Empty>
}
export function Feedback({ feedback }: { feedback: { text: string; error: boolean } | null }) {
  return feedback && <p className={'feedback ' + (feedback.error ? 'error' : 'success')} role={feedback.error ? 'alert' : 'status'}>{feedback.text}</p>
}
const names = {
  air_temperature: 'Air temperature', process_temperature: 'Process temperature', rotational_speed: 'Rotational speed',
  torque: 'Torque', tool_wear: 'Tool wear', product_type: 'Product type',
}
export function PredictionDetails({ record, now, historical = false }: { record: Prediction | null; now?: number; historical?: boolean }) {
  if (!record) return <Empty>No prediction received for this machine in the current generation.</Empty>
  const p = record.prediction
  const age = now === undefined ? undefined : Math.max(0, now - p.correlation.simulation_time)
  return <div className="prediction-detail">
    <div className="actions">
      <Badge label={provenanceLabel(record.provenance)} tone={record.provenance === 'test_fixture' ? 'warn' : 'info'} />
      <Badge label={title(record.disposition)} tone={record.disposition === 'accepted' ? 'ok' : 'warn'} />
      <Badge label={historical ? 'Historical' : age === 0 ? 'Current clock' : 'Previous sample'} />
    </div>
    <dl className="detail-list">
      <div><dt>Class</dt><dd>{p.predicted_class ? title(p.predicted_class) : 'Unavailable'}</dd></div>
      <div><dt>AI4I classification score</dt><dd>{value(p.model_score)}</dd></div>
      <div><dt>Risk</dt><dd>{title(p.risk_level)}</dd></div>
      <div><dt>Anomaly flag</dt><dd>{p.anomaly_detected ? 'Flagged' : 'Clear'}</dd></div>
      <div><dt>Anomaly score</dt><dd>{value(p.anomaly_score)}</dd></div>
      <div><dt>Validity</dt><dd>{p.prediction_valid ? 'Valid' : 'Invalid'}</dd></div>
      <div><dt>Sample time</dt><dd>{seconds(p.correlation.simulation_time)}</dd></div>
      {age !== undefined && <div><dt>Sample age</dt><dd>{seconds(age)}</dd></div>}
      <div><dt>Model version</dt><dd>{p.model_version}</dd></div>
    </dl>
    <h3>Ranked contributing features</h3>
    {p.contributing_features.length ? <ol className="feature-rank">{p.contributing_features.map(name => <li key={name}>{names[name]}</li>)}</ol>
      : <p className="caption">The service supplied no ranked features.</p>}
    <p className="caption">The score describes AI4I classification. Anomaly flags indicate unusual measurements.</p>
    {record.compatibility_warnings.length > 0 && <ul className="warnings">{record.compatibility_warnings.map(w => <li key={w}>{w}</li>)}</ul>}
    {record.intervention ? <InterventionDetails record={record.intervention} /> : p.intervention &&
      <p className="caption">Proposal: {title(p.intervention.command)}. Execution outcome unavailable.</p>}
  </div>
}
export function InterventionDetails({ record }: { record: Intervention }) {
  return <div className="intervention-detail">
    <div className="actions"><Badge label={title(record.outcome)} tone={record.outcome === 'executed' ? 'ok' : record.outcome === 'rejected' || record.outcome === 'failed' ? 'warn' : 'info'} />
      <Badge label={provenanceLabel(record.provenance)} tone={record.provenance === 'test_fixture' ? 'warn' : 'info'} /></div>
    <dl className="detail-list">
      <div><dt>Requested command</dt><dd>{title(record.command.command)}</dd></div>
      <div><dt>Command ID</dt><dd className="mono wrap">{record.command.command_id}</dd></div>
      <div><dt>Machine</dt><dd>{machineLabel(record.correlation.machine_id)}</dd></div>
      <div><dt>Issued</dt><dd>{seconds(record.command.issued_at)}</dd></div>
      <div><dt>Expires</dt><dd>{seconds(record.command.expires_at)}</dd></div>
      <div><dt>Authorization</dt><dd>{record.authorized ? 'Authorized' : 'Unauthorized'}</dd></div>
      <div><dt>Outcome reason</dt><dd>{title(record.reason)}</dd></div>
      {Object.entries(record.command.parameters).map(([key, val]) => <div key={key}><dt>{title(key)}</dt><dd>{String(val)}</dd></div>)}
    </dl>
    {record.applied_state ? <p className="caption">Applied state · {title(record.applied_state.lifecycle)} · {value(record.applied_state.requested_load * 100)}% load · {value(record.applied_state.commanded_rpm)} RPM commanded</p>
      : <p className="caption">No applied state recorded.</p>}
  </div>
}
export function Events({ rows }: { rows: readonly HistoryRecord[] }) {
  const events = rows.filter(r => r.kind === 'event').slice().reverse()
  return events.length ? <ol className="events">{events.map(row => <li key={row.id}>
    <div><strong>{title(row.payload.type)}</strong><span>{machineLabel(row.machine_id)}{row.payload.maintenance_kind ? ' · ' + title(row.payload.maintenance_kind) : ''}</span></div>
    <time>{seconds(row.simulation_time)}</time>
  </li>)}</ol> : <Empty>No operational events recorded for this selection.</Empty>
}
export function Fleet() {
  const machines = useLive(s => s.state?.machines)
  return <Panel title="Machine roster" meta={<span className="caption">{machines?.length ?? 0} discovered</span>}>
    {machines?.length ? <div className="table-wrap" tabIndex={0} role="region" aria-label="Machine roster table"><table>
      <thead><tr><th scope="col">Machine</th><th scope="col">Lifecycle</th><th scope="col">Actual RPM</th><th scope="col">Load</th><th scope="col">Fault</th></tr></thead>
      <tbody>{machines.map(m => <tr key={m.machine_id}>
        <th scope="row"><Link to={machineRoute(m.machine_id)} className="machine-link">{machineLabel(m.machine_id)} <span aria-hidden="true">↗</span></Link></th>
        <td><Lifecycle status={m.lifecycle} /></td><td className="mono">{value(m.actual_rpm)}</td>
        <td className="mono">{value(m.operating_load * 100)}%</td><td>{m.fault_active ? <Badge label="Active" tone="warn" /> : 'Clear'}</td>
      </tr>)}</tbody>
    </table></div> : <Empty>No machines discovered.</Empty>}
  </Panel>
}
