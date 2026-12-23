import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { request } from '../../api/client'
import { Empty, Panel, Readout } from '../../ui/components'
import { message, title, value } from '../../ui/format'
import { events, summary, trialDetail, type Trial } from './contracts'

const percent = (fraction: number | null) => fraction === null ? 'Unavailable' : value(100 * fraction) + '%'
const seconds = (number: number | null) => number === null ? 'Unavailable' : value(number) + ' s'

export function Outcomes({ path }: { path: string }) {
  const stats = useQuery({ queryKey: ['experiment-summary', path], queryFn: ({ signal }) => request(path + '/summary', summary, { signal }) })
  if (stats.error) return <Empty error>{message(stats.error)}</Empty>
  if (!stats.data) return null
  const row = stats.data
  return <Panel title="Repeated-trial results">
    <p>{row.completed} completed · {row.failed} failed to execute · {row.cancelled} cancelled</p>
    <p className="caption">{row.failure_free_completions} failure-free completions · {row.censored_first_failure} first-failure times censored.</p>
    {!row.completed ? <Empty>Results appear when trials complete.</Empty> : <div className="table-scroll">
      <table><thead><tr><th scope="col">Measure</th><th scope="col">Trials</th><th scope="col">Mean</th><th scope="col">Median</th><th scope="col">Sample SD</th><th scope="col">Q1–Q3</th><th scope="col">Min–max</th></tr></thead>
        <tbody>{[
          ['Failures', row.failures], ['Completed cycles', row.completed_cycles], ['Downtime (s)', row.downtime_seconds],
          ['Availability (%)', row.availability], ['Observed first failure (s)', row.observed_first_failure_seconds],
        ].map(([label, data]) => {
          if (typeof label !== 'string' || typeof data !== 'object' || data === null) return null
          const scale = label === 'Availability (%)' ? 100 : 1
          const format = (item: number | null) => item === null ? '—' : value(item * scale)
          return <tr key={label}><th scope="row">{label}</th><td>{data.n}</td><td>{format(data.mean)}</td><td>{format(data.median)}</td>
            <td>{format(data.sample_sd)}</td><td>{format(data.q1)}–{format(data.q3)}</td><td>{format(data.min)}–{format(data.max)}</td></tr>
        })}</tbody>
      </table>
    </div>}
    <p className="caption">Only completed trials enter distributions. Observed failure times omit censored trials. These summaries do not estimate model effects.</p>
  </Panel>
}

export function TrialResult({ row, path }: { row: Trial; path: string }) {
  const [after, setAfter] = useState(0)
  const [inspect, setInspect] = useState(false)
  const begin = useQuery({ queryKey: ['trial-events', path, after], queryFn: ({ signal }) =>
    request(path + '/events', events, { signal, query: { after, limit: 100 } }), enabled: inspect, staleTime: 0 })
  const manifest = useQuery({ queryKey: ['trial-plan', path], queryFn: ({ signal }) => request(path, trialDetail, { signal }), enabled: inspect })
  const data = row.metrics
  return <Panel title="Trial results" meta={<span className="caption">Trial {row.ordinal} · seed {row.seed}</span>}>
    <p className="caption">Configuration <code className="experiment-digest">{row.configuration_digest}</code></p>
    {row.trace_digest && <p className="caption">Observation trace <code className="experiment-digest">{row.trace_digest}</code></p>}
    {row.error && <Empty error>{row.error}</Empty>}
    {!data ? <Empty>No trial measurements are available yet.</Empty> : <>
      <dl className="experiment-metrics">
        <Readout label="Failure episodes" data={data.failure_count} unit="" />
        <Readout label="Completed process cycles" data={data.completed_cycles} unit="" />
        <Readout label="Productive exposure" data={data.productive_seconds} unit="machine-s" />
        <Readout label="Planned downtime" data={data.planned_downtime_seconds} unit="machine-s" />
        <Readout label="Unplanned downtime" data={data.unplanned_downtime_seconds} unit="machine-s" />
        <Readout label="Throughput" data={data.cycles_per_hour} unit="cycles/simulated h" />
        <Readout label="Maintenance episodes" data={data.maintenance_count} unit="" />
        <Readout label="Tools replaced" data={data.tool_replacements} unit="" />
      </dl>
      <p><strong>Availability {percent(data.availability)}</strong> · Productive time divided by productive time plus downtime.</p>
      {data.availability !== null && <meter aria-label="Observed availability" min={0} max={1} value={data.availability} />}
      <p><strong>First failure</strong> · {data.first_failure.event_observed ? seconds(data.first_failure.seconds) : 'Censored at ' + seconds(data.first_failure.seconds)}</p>
      <p><strong>First eligible sample before failure</strong> · {data.first_eligible_sample_seconds === null ? 'None observed' : seconds(data.first_eligible_sample_seconds)}</p>
      <p><strong>Failure causes</strong> · {Object.entries(data.causes).map(([cause, count]) => `${cause} (${count})`).join(', ') || 'None observed'}</p>
      <div className="table-scroll"><table><thead><tr><th scope="col">Machine</th><th scope="col">Failures</th><th scope="col">Cycles</th><th scope="col">Downtime</th><th scope="col">Availability</th></tr></thead>
        <tbody>{Object.entries(data.machines).map(([id, result]) => <tr key={id}>
          <th scope="row">{id}</th><td>{result.failure_count}</td><td>{result.completed_cycles}</td><td>{seconds(result.downtime_seconds)}</td><td>{percent(result.availability)}</td>
        </tr>)}</tbody></table></div>
      {Object.entries(data.machines).map(([id, result]) => (result.failures.length > 0 || result.maintenance.length > 0) &&
        <details key={id}><summary>{id} · failure, maintenance and recovery</summary>
          {result.failures.map((failure, i) => <p key={i}>
            {failure.causes.join(' + ')} at {seconds(failure.at)}. Service started {seconds(failure.maintenance_started_at)}, completed {seconds(failure.maintenance_completed_at)}.
            {' '}Back running {seconds(failure.running_at)}. {failure.first_cycle_at === null
              ? 'First cycle censored at ' + seconds(failure.censored_at)
              : 'First cycle ' + seconds(failure.first_cycle_at) + ' (' + seconds(failure.seconds_to_first_cycle) + ' after failure)'}.
          </p>)}
          {result.maintenance.map((service, i) => <p key={i}>
            {title(service.kind)} at {seconds(service.at)}. {seconds(service.actual_seconds)} elapsed of {seconds(service.planned_seconds)} planned ({service.status}).
          </p>)}
        </details>)}
      <p className="caption">ML intervention history and effectiveness are unavailable in baseline. Estimated cost is unavailable without a cost model.</p>
    </>}
    <details onToggle={e => setInspect(e.currentTarget.open)}>
      <summary>Manifest and authoritative events</summary>
      {manifest.error && <Empty error>{message(manifest.error)}</Empty>}
      {manifest.data && <details><summary>View manifest JSON</summary><pre className="experiment-json">{manifest.data.exact_plan_json}</pre></details>}
      {begin.error && <Empty error>{message(begin.error)}</Empty>}
      {begin.data && <div className="table-scroll"><table><thead><tr><th scope="col">Time</th><th scope="col">Machine</th><th scope="col">Event</th><th scope="col">Details</th></tr></thead>
        <tbody>{begin.data.items.map(item => <tr key={item.event_id}>
          <td>{seconds(item.simulation_time)}</td><td>{item.machine_id ?? 'Trial'}</td><td>{title(item.kind)}</td>
          <td>{Array.isArray(item.data.conditions) && item.data.conditions.length
            ? item.data.conditions.join(', ') : String(item.data.details ?? item.data.reason ?? '')}</td>
        </tr>)}</tbody></table></div>}
      <div className="actions">
        {after !== 0 && <button onClick={() => setAfter(0)}>First events</button>}
        {begin.data?.next_after != null && <button onClick={() => setAfter(begin.data!.next_after!)}>Next events</button>}
      </div>
    </details>
  </Panel>
}
