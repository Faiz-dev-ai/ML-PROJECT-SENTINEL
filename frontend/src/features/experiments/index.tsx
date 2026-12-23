import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { request } from '../../api/client'
import { Badge, Confirm, Empty, Heading, Panel } from '../../ui/components'
import { message, title, value } from '../../ui/format'
import { catalog, experiment, experimentPage } from './contracts'
import { Setup, scenarioName } from './setup'
import { Outcomes, TrialResult } from './results'
import './experiments.css'

const endpoint = '/experiments'
const arms = { baseline: 'Baseline · no ML interventions', weighted_random_forest: 'Weighted Random Forest', weighted_xgboost: 'Weighted XGBoost' }
const active = (status: string) => status === 'queued' || status === 'running'

function Workspace({ id }: { id: string }) {
  const [trialId, setTrialId] = useState('')
  const [confirmCancel, setConfirmCancel] = useState(false)
  const queryClient = useQueryClient()
  const path = endpoint + '/' + encodeURIComponent(id)
  const details = useQuery({
    queryKey: ['experiment', id], queryFn: ({ signal }) => request(path, experiment, { signal }),
    refetchInterval: query => active(query.state.data?.status ?? '') ? 400 : false,
  })
  const action = useMutation({
    mutationFn: (verb: 'start' | 'cancel') => request(path + '/' + verb, experiment, { method: 'POST' }),
    onSuccess: row => {
      queryClient.setQueryData(['experiment', id], row)
      void queryClient.invalidateQueries({ queryKey: ['experiment-history'] })
    },
    onError: () => { void details.refetch() },
  })
  if (details.error) return <Empty error>{message(details.error)}</Empty>
  const data = details.data
  if (!data) return <p role="status">Loading experiment…</p>
  const current = data.trials.find(row => row.id === trialId) ?? data.trials[0]
  const completed = data.trials.filter(row => row.status === 'completed').length
  const running = data.trials.filter(row => row.status === 'running').length
  const steps = data.trials.reduce((sum, row) => sum + row.steps_done, 0)
  const planned = data.trials.reduce((sum, row) => sum + row.steps_planned, 0)
  const maximumCycles = Math.max(1, ...data.trials.map(row => row.metrics?.completed_cycles ?? 0))
  const maximumDowntime = Math.max(1, ...data.trials.map(row => row.metrics?.downtime_seconds ?? 0))
  return <>
    <Panel title={data.name} meta={<Badge label={title(data.status)} tone={data.status === 'failed' ? 'danger' : active(data.status) ? 'info' : 'neutral'} />}>
      <p>{scenarioName(data.scenario_id)} · {arms[data.arm]}</p>
      <p role="status">{completed} of {data.trials.length} trials completed · {running} running · {steps} of {planned} planned steps committed</p>
      <progress aria-label="Committed simulation steps" max={planned} value={steps} />
      {data.stopping === 'first_failure' && <p className="caption">Trials may complete early at the first failure step.</p>}
      {data.cancel_requested && active(data.status) && <p className="caption">Cancellation requested. The worker is finishing the current step.</p>}
      {(data.error || action.error) && <Empty error>{data.error ?? message(action.error)}</Empty>}
      <div className="actions">
        {data.status === 'created' && <button className="primary" disabled={action.isPending} onClick={() => action.mutate('start')}>Start experiment</button>}
        {(data.status === 'created' || active(data.status)) && <button disabled={action.isPending || data.cancel_requested}
          onClick={() => setConfirmCancel(true)}>Cancel experiment</button>}
        {!active(data.status) && data.status !== 'created' && <button onClick={() => { void details.refetch() }}>Refresh experiment</button>}
      </div>
      {confirmCancel && <Confirm heading="Cancel this experiment?" detail="Completed trials and committed observations will remain in history."
        action="Confirm cancellation" onCancel={() => setConfirmCancel(false)} onConfirm={() => { setConfirmCancel(false); action.mutate('cancel') }} />}
      <div className="table-scroll experiment-trials"><table><thead><tr><th scope="col">Trial</th><th scope="col">Seed</th><th scope="col">Status</th>
        <th scope="col">Simulated time</th><th scope="col">Failures</th><th scope="col">Cycles</th><th scope="col">Downtime (machine-s)</th></tr></thead>
        <tbody>{data.trials.map(row => <tr key={row.id}><th scope="row"><button aria-pressed={current?.id === row.id} onClick={() => setTrialId(row.id)}>Trial {row.ordinal}</button></th>
          <td>{row.seed}</td><td>{title(row.status)}</td><td>{value(row.simulated_seconds)} s</td>
          <td>{row.metrics?.failure_count ?? '—'}</td>
          <td>{row.metrics ? <span className="trial-meter">{row.metrics.completed_cycles}
            <meter aria-label={'Completed cycles for trial ' + row.ordinal} max={maximumCycles} value={row.metrics.completed_cycles} /></span> : '—'}</td>
          <td>{row.metrics ? <span className="trial-meter">{value(row.metrics.downtime_seconds)}
            <meter aria-label={'Downtime for trial ' + row.ordinal} max={maximumDowntime} value={row.metrics.downtime_seconds} /></span> : '—'}</td></tr>)}</tbody></table></div>
    </Panel>
    {!active(data.status) && data.status !== 'created' && <Outcomes path={path} />}
    {current && <TrialResult key={current.id} row={current} path={path + '/trials/' + encodeURIComponent(current.id)} />}
  </>
}

export default function Experiments() {
  const [preset, setPreset] = useState('')
  const [selected, setSelected] = useState('')
  const [before, setBefore] = useState<number>()
  const queryClient = useQueryClient()
  const scenarios = useQuery({ queryKey: ['experiment-catalog'], queryFn: ({ signal }) => request(endpoint + '/scenarios', catalog, { signal }) })
  const history = useQuery({
    queryKey: ['experiment-history', before],
    queryFn: ({ signal }) => request(endpoint, experimentPage, { signal, query: { before } }),
    refetchInterval: query => query.state.data?.items.some(item => active(item.status)) ? 1200 : false,
  })
  const configuration = scenarios.data?.scenarios.find(item => item.scenario_id === preset) ?? scenarios.data?.scenarios[0]
  return <>
    <Heading area="Experiment workspace" name="Experiments" description="Run and inspect reproducible baseline simulations in an isolated plant." />
    <div className="experiment-grid">
      <div className="experiment-column">
        <Panel title="Comparative experiments">
          <ul className="experiment-arms">{(scenarios.data?.arms ?? []).map(arm => <li key={arm.id}>
            <span>{arms[arm.id]}</span><Badge label={arm.available ? 'Available' : 'Unavailable · F11-C'} tone={arm.available ? 'ok' : 'neutral'} />
          </li>)}</ul>
          {scenarios.error && <Empty error>{message(scenarios.error)}</Empty>}
          {configuration && <label>Baseline scenario<select value={configuration.scenario_id} onChange={e => setPreset(e.target.value)}>
            {scenarios.data?.scenarios.map(item => <option key={item.scenario_id} value={item.scenario_id}>{scenarioName(item.scenario_id)}</option>)}
          </select></label>}
          {scenarios.data?.source_dirty && <p className="caption">This worker was started from a modified source tree. Its revision identifies the checkout base.</p>}
        </Panel>
        {configuration && <Setup key={configuration.scenario_id} configuration={configuration} limit={scenarios.data!.limits.trials}
          onCreate={id => { setSelected(id); setBefore(undefined); void queryClient.invalidateQueries({ queryKey: ['experiment-history'] }) }} />}
        <Panel title="Experiment history">
          {history.error && <Empty error>{message(history.error)}</Empty>}
          {history.data?.items.length === 0 && <Empty>No saved experiments yet.</Empty>}
          <ul className="experiment-history">{history.data?.items.map(row => <li key={row.id}>
            <button aria-pressed={selected === row.id} onClick={() => setSelected(row.id)}>{row.name}</button><Badge label={title(row.status)} />
          </li>)}</ul>
          <div className="actions">
            {before !== undefined && <button onClick={() => setBefore(undefined)}>Newest experiments</button>}
            {history.data?.next_before != null && <button onClick={() => setBefore(history.data!.next_before!)}>Older experiments</button>}
            <button onClick={() => { void history.refetch() }}>Refresh history</button>
          </div>
        </Panel>
      </div>
      <div className="experiment-column">
        {selected ? <Workspace key={selected} id={selected} /> : <Panel title="Results"><Empty>Save a configuration or open a previous experiment.</Empty></Panel>}
      </div>
    </div>
  </>
}
