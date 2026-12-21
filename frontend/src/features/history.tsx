import { useInfiniteQuery, useQueryClient } from '@tanstack/react-query'
import { useMemo, useState, type FormEvent } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { Database } from 'lucide-react'
import { api } from '../api/client'
import { recordKind, type HistoryRecord, type RecordKind } from '../api/contracts'
import { mergeRecords, useLive } from '../live/store'
import { TelemetryChart } from '../ui/chart'
import { Badge, Empty, Heading, Panel } from '../ui/components'
import { machineLabel, message, seconds, title, value } from '../ui/format'
import { Events, InterventionDetails, PredictionDetails } from './shared'

const tabs: { id: RecordKind; label: string }[] = [
  { id: 'telemetry', label: 'Telemetry' }, { id: 'prediction', label: 'Predictions' },
  { id: 'intervention', label: 'Interventions' }, { id: 'event', label: 'Operational events' },
]
const maximumPages = 5
const pageSize = 100
type Filters = { machine_id?: string; from_time?: number; to_time?: number }

function TelemetryTable({ rows }: { rows: readonly HistoryRecord[] }) {
  return <div className="table-wrap" tabIndex={0} role="region" aria-label="Historical telemetry table"><table><thead><tr>
    {['Time (s)', 'Machine', 'Actual RPM', 'Commanded RPM', 'Torque (N·m)', 'Power (W)', 'Process (K)', 'Air (K)', 'Wear (min)', 'Cutting (min)', 'Load (%)'].map(h =>
      <th key={h} scope="col">{h}</th>)}</tr></thead><tbody>
    {rows.map(row => {
      if (row.kind !== 'telemetry') return null
      const { telemetry: { features: f }, operational: o } = row.payload
      return <tr key={row.id}><td className="mono">{value(row.simulation_time)}</td><th scope="row">{machineLabel(row.machine_id)}</th>
        {[f.rotational_speed, o.commanded_rpm, f.torque, o.mechanical_power_w, f.process_temperature,
          f.air_temperature, f.tool_wear, o.active_cutting_minutes, o.requested_load*100].map((n,i) =>
          <td key={i} className="mono">{value(n)}</td>)}</tr>
    })}</tbody></table></div>
}

function Records({ generation, kind, filters }: { generation: string; kind: RecordKind; filters: Filters }) {
  const client = useQueryClient()
  const queryKey = ['history-records', kind, generation, filters]
  const query = useInfiniteQuery({
    queryKey, initialPageParam: 0, maxPages: maximumPages,
    queryFn: ({ pageParam, signal }) => api.history(kind, { ...filters, generation, limit: pageSize, after: pageParam }, signal),
    getNextPageParam: page => page.next_after ?? undefined,
  })
  const rows = useMemo(() => mergeRecords([], query.data?.pages.flatMap(p => p.items) ?? [], pageSize * maximumPages)
    .sort((a,b) => a.simulation_time - b.simulation_time || a.id - b.id), [query.data])
  const ids = useMemo(() => [...new Set(rows.map(r => r.machine_id))], [rows])
  const [chartMachine, setChartMachine] = useState('')
  const chartId = ids.includes(chartMachine) ? chartMachine : ids[0]
  const plotted = useMemo(() => rows.filter(r => r.machine_id === chartId), [rows, chartId])
  return <Panel title={tabs.find(tab => tab.id === kind)?.label ?? 'History'} meta={<Badge label="Historical snapshot" tone="info" />}>
    <div className="history-tools"><span className="caption">{rows.length} loaded records</span>
      <button disabled={query.isFetching} onClick={() => void query.refetch()}>Refresh records</button></div>
    {query.isPending ? <p role="status" className="caption">Reading persisted records…</p> : query.isError &&
      <Empty error>{message(query.error)}</Empty>}
    {!query.isPending && !query.isError && !rows.length && <Empty>No matching records. Adjust the filters or select another generation.</Empty>}
    {rows.length > 0 && (kind === 'telemetry' ? <>
      <label className="inline-field"><span>Chart machine</span><select value={chartId} onChange={e => setChartMachine(e.target.value)}>
        {ids.map(id => <option key={id} value={id}>{machineLabel(id)}</option>)}</select></label>
      <TelemetryChart key={chartId} rows={plotted} />
      <TelemetryTable rows={rows} />
    </> : kind === 'event' ? <Events rows={rows} /> : <div className="history-records">
      {rows.map(row => (row.kind === 'prediction' || row.kind === 'intervention') && <details key={row.id}>
        <summary>{machineLabel(row.machine_id)} · {seconds(row.simulation_time)} · {row.kind === 'prediction'
          ? title(row.payload.disposition) : title(row.payload.command.command) + ' · ' + title(row.payload.outcome)}</summary>
        {row.kind === 'prediction' ? <PredictionDetails record={row.payload} historical /> : <InterventionDetails record={row.payload} />}
      </details>)}
    </div>)}
    {query.hasNextPage && <button className="next-page" disabled={query.isFetching} onClick={() => void query.fetchNextPage()}>
      {query.isFetchingNextPage ? 'Loading records…' : 'Load next page'}</button>}
    {(query.data?.pageParams[0] ?? 0) > 0 && <div className="history-tools next-page"><p className="caption">Showing the most recently loaded pages.</p>
      <button disabled={query.isFetching} onClick={() => void client.resetQueries({ queryKey, exact: true })}>Start from first page</button></div>}
  </Panel>
}

export default function History() {
  const [params] = useSearchParams()
  const parsed = recordKind.safeParse(params.get('kind'))
  const kind = parsed.success ? parsed.data : 'telemetry'
  const currentRun = useLive(s => s.state?.run_id)
  const currentGeneration = useLive(s => s.state?.generation)
  const machines = useLive(s => s.state?.machines)
  const [runChoice, chooseRun] = useState('')
  const [genChoice, chooseGen] = useState('')
  const [filters, setFilters] = useState<Filters>({})
  const [validation, setValidation] = useState('')
  const runs = useInfiniteQuery({ queryKey: ['history-runs', currentRun], initialPageParam: 0, maxPages: maximumPages,
    queryFn: ({ pageParam, signal }) => api.runs(pageParam, signal), getNextPageParam: p => p.next_after ?? undefined })
  const runOptions = runs.data?.pages.flatMap(p => p.items) ?? []
  const run = runChoice || currentRun || runOptions.at(-1)?.run_id || ''
  const generations = useInfiniteQuery({ queryKey: ['history-generations', run, currentGeneration], initialPageParam: 0, enabled: !!run, maxPages: maximumPages,
    queryFn: ({ pageParam, signal }) => api.generations(run, pageParam, signal), getNextPageParam: p => p.next_after ?? undefined })
  const genOptions = generations.data?.pages.flatMap(p => p.items) ?? []
  const generation = genChoice || (run === currentRun ? currentGeneration : '') || genOptions.at(-1)?.generation || ''
  function filter(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    const data = new FormData(e.currentTarget)
    const id = String(data.get('machine_id') ?? '').trim()
    const from = data.get('from') ? Number(data.get('from')) : undefined
    const to = data.get('to') ? Number(data.get('to')) : undefined
    if ((id && !/^[A-Za-z0-9_-]{1,64}$/.test(id)) ||
      [from,to].some(t => t !== undefined && (!Number.isFinite(t) || t < 0)) ||
      (from !== undefined && to !== undefined && from > to)) {
      setValidation('Enter a valid machine ID or an inclusive, ordered time range.'); return
    }
    setValidation('')
    setFilters({ machine_id: id || undefined, from_time: from, to_time: to })
  }
  return <>
    <Heading name="History" area="Persistent records" description="Inspect stored measurements, decisions and operational events by run and generation." />
    <Panel title="Archive selection" meta={<Database className="quiet" size={17} aria-hidden="true" />}>
      <div className="filter-grid">
        <label>Simulation run<select value={runChoice} onChange={e => { chooseRun(e.target.value); chooseGen('') }}>
          <option value=""> {currentRun ? 'Live run · ' + currentRun.slice(0,8) : run ? 'Most recently loaded run' : 'No run selected'}</option>
          {runChoice && !runOptions.some(item => item.run_id === runChoice) && <option value={runChoice}>{runChoice.slice(0,8)} · selected run</option>}
          {runOptions.map(item => <option value={item.run_id} key={item.run_id}>{new Date(item.started_at).toLocaleString()} · {item.run_id.slice(0,8)}</option>)}
        </select></label>
        <label>Simulation generation<select value={genChoice} onChange={e => chooseGen(e.target.value)}>
          <option value="">{generation && !genChoice ? 'Default · ' + generation.slice(0,8) : 'Default generation'}</option>
          {genChoice && !genOptions.some(item => item.generation === genChoice) && <option value={genChoice}>{genChoice.slice(0,8)} · selected generation</option>}
          {genOptions.map(item => <option value={item.generation} key={item.generation}>{item.generation.slice(0,8)} · {title(item.reason)}</option>)}
        </select></label>
        {runs.hasNextPage && <button disabled={runs.isFetching} onClick={() => void runs.fetchNextPage()}>More runs</button>}
        {generations.hasNextPage && <button disabled={generations.isFetching} onClick={() => void generations.fetchNextPage()}>More generations</button>}
      </div>
      {(runs.isError || generations.isError) && <Empty error>{message(runs.error ?? generations.error)}
        <button onClick={() => { void runs.refetch(); if (run) void generations.refetch() }}>Retry archive selection</button></Empty>}
      <form className="filter-grid divided" onSubmit={filter} onReset={() => { setFilters({}); setValidation('') }}>
        <label>Machine ID <input name="machine_id" list="history-machine-options" maxLength={64} placeholder="All machines" /></label>
        <datalist id="history-machine-options">{machines?.map(m => <option key={m.machine_id} value={m.machine_id} />)}</datalist>
        <label>From time (s) <input type="number" name="from" min="0" step="any" placeholder="Any" /></label>
        <label>To time (s) <input type="number" name="to" min="0" step="any" placeholder="Any" /></label>
        <div className="actions"><button type="submit">Apply filters</button><button type="reset">Clear</button></div>
      </form>
      {validation && <p role="alert" className="feedback error">{validation}</p>}
    </Panel>
    <nav className="subnav" aria-label="History categories">{tabs.map(t =>
      <Link key={t.id} to={'?kind=' + t.id} aria-current={kind === t.id ? 'page' : undefined}>{t.label}</Link>)}</nav>
    {generation ? <Records key={generation + ':' + kind + ':' + JSON.stringify(filters)} generation={generation} kind={kind} filters={filters} /> :
      <Empty>{runs.isPending || (run && generations.isPending) ? 'Reading archive selections…' : 'Select a run with a recorded generation.'}</Empty>}
  </>
}
