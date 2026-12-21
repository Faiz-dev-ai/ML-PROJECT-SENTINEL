import { useEffect, useId, useMemo, useRef, useState } from 'react'
import type { HistoryRecord } from '../api/contracts'
import { Empty, ObservabilityLabel } from './components'
import { seconds, value } from './format'

export const series = {
  speed: { label: 'Spindle speed', unit: 'RPM', measurements: ['Actual RPM', 'Commanded RPM'] },
  torque: { label: 'Torque', unit: 'N·m', measurements: ['Torque'] },
  power: { label: 'Mechanical power', unit: 'W', measurements: ['Mechanical power'] },
  heat: { label: 'Temperature', unit: 'K', measurements: ['Process temperature', 'Ambient temperature'] },
  time: { label: 'Wear and cutting time', unit: 'min', measurements: ['Dataset tool wear', 'Active cutting time'] },
  load: { label: 'Requested load', unit: '%', measurements: ['Requested load'] },
}
type Metric = keyof typeof series
type Sample = Extract<HistoryRecord, { kind: 'telemetry' }>
const axisFormat = new Intl.NumberFormat('en', { maximumSignificantDigits: 5 })
const axisLabel = (n: number) => n !== 0 && (Math.abs(n) < .01 || Math.abs(n) >= 1e6) ? n.toExponential(1) : axisFormat.format(n)

export function plotScales(start: number, end: number, low: number, max: number) {
  const span = Math.max(max - low, 1)
  const tick = 10 ** Math.floor(Math.log10(span / 4))
  const high = Math.min(Number.MAX_VALUE, low + Math.ceil(span / (tick * 4)) * tick * 4)
  return {
    low, high, start, end,
    positionX: (time: number) => start === end ? .5 : (time - start) / (end - start),
    positionY: (reading: number) => high === low ? 0 : (reading - low) / (high - low),
  }
}
export function measurements(row: Sample, metric: Metric): number[] {
  const { telemetry: { features }, operational } = row.payload
  switch (metric) {
    case 'speed': return [features.rotational_speed, operational.commanded_rpm]
    case 'torque': return [features.torque]
    case 'power': return [operational.mechanical_power_w]
    case 'heat': return [features.process_temperature, features.air_temperature]
    case 'time': return [features.tool_wear, operational.active_cutting_minutes]
    case 'load': return [operational.requested_load * 100]
  }
}

export function TelemetryChart({ rows, endTime, compact = false }: { rows: readonly HistoryRecord[]; endTime?: number; compact?: boolean }) {
  const [metric, setMetric] = useState<Metric>('speed')
  const [range, setRange] = useState('0')
  const [selected, setSelected] = useState<number | null>(null)
  const plot = useRef<SVGSVGElement>(null)
  const [size, setSize] = useState({ width: 720, height: 224 })
  const id = useId()
  const data = useMemo(() => {
    const samples = rows.filter((row): row is Sample => row.kind === 'telemetry')
      .sort((a, b) => a.simulation_time - b.simulation_time || a.id - b.id)
    const end = endTime ?? samples.at(-1)?.simulation_time ?? 0
    return samples.filter(sample => range === '0' || sample.simulation_time >= end - Number(range))
      .map(row => ({ row, values: measurements(row, metric) }))
  }, [rows, metric, range, endTime])
  const config = series[metric]
  const last = data.at(-1)
  const active = data.find(p => p.row.id === selected) ?? last
  const showingPlot = Boolean(active)
  useEffect(() => {
    if (!showingPlot || !plot.current) return
    const observer = new ResizeObserver(([entry]) => {
      if (!entry || entry.contentRect.width === 0) return
      const { width, height } = entry.contentRect
      setSize({ width, height })
    })
    observer.observe(plot.current)
    return () => observer.disconnect()
  }, [showingPlot])
  const left = size.width < 460 ? 43 : 58, right = size.width - 12, top = 13, bottom = size.height - 40
  const values = data.flatMap(p => p.values)
  const lowest = metric === 'heat' ? Math.floor(Math.min(300, ...values) / 5) * 5 : 0
  const start = data[0]?.row.simulation_time ?? 0
  const end = last?.row.simulation_time ?? start
  const scale = plotScales(start, end, lowest, Math.max(lowest, ...values))
  const x = (t: number) => left + (right - left) * scale.positionX(t)
  const y = (v: number) => bottom - (bottom - top) * scale.positionY(v)
  const timeTicks = start === end ? [start] : (size.width < 380 ? [0, .5, 1] : [0, .25, .5, .75, 1]).map(r => start + (end - start) * r)
  return <div className={'telemetry-chart' + (compact ? ' compact' : '')}>
    <div className="chart-toolbar">
      <label className="sr-only" htmlFor={id + '-metric'}>Measurement</label>
      <select id={id + '-metric'} value={metric} onChange={e => setMetric(e.target.value as Metric)}>
        {Object.entries(series).map(([key, item]) => <option key={key} value={key}>{item.label}</option>)}
      </select>
      <label className="sr-only" htmlFor={id + '-range'}>Plot range</label>
      <select id={id + '-range'} value={range} onChange={e => setRange(e.target.value)}>
        <option value="0">Loaded samples</option><option value="30">Last 30 s</option><option value="120">Last 120 s</option>
      </select>
    </div>
    {active ? <>
      <div className="chart-legend">{config.measurements.map((name, i) =>
        <span key={name}><i className={'series-' + i} />{name}</span>)}</div>
      <svg ref={plot} className="plot" viewBox={'0 0 ' + size.width + ' ' + size.height} role="img" aria-labelledby={id + '-plot'}>
        <title id={id + '-plot'}>{config.label} in {config.unit} by simulation time. Individual points are stored samples.</title>
        {[0, 1, 2, 3, 4].map(i => {
          const tickValue = scale.low + (scale.high - scale.low) * (i / 4)
          return <g key={i}><line x1={left} x2={right} y1={y(tickValue)} y2={y(tickValue)} />
            <text x={left - 7} y={y(tickValue) + 4} textAnchor="end">{axisLabel(tickValue)}</text></g>
        })}
        {timeTicks.map((time, index) => <text key={index} x={x(time)} y={bottom+18}
          textAnchor={start === end ? 'middle' : index === 0 ? 'start' : index === timeTicks.length - 1 ? 'end' : 'middle'}>{axisLabel(time)}</text>)}
        <text className="axis-label" x={(left + right) / 2} y={size.height - 4} textAnchor="middle">Simulation time (s)</text>
        <line className="cursor-line" x1={x(active.row.simulation_time)} x2={x(active.row.simulation_time)} y1={top} y2={bottom} />
        {data.map(point => point.values.map((v, i) => {
          const radius = active.row.id === point.row.id ? 4.5 : 2.8
          const cx = x(point.row.simulation_time), cy = y(v)
          return <g key={point.row.id + ':' + i} className={'series-' + i} onPointerEnter={() => setSelected(point.row.id)}>
            <title>{config.measurements[i]} at {seconds(point.row.simulation_time)}: {value(v)} {config.unit}</title>
            {i === 0 ? <circle cx={cx} cy={cy} r={radius} /> : <rect x={cx - radius} y={cy - radius} width={radius * 2} height={radius * 2} rx={1} />}
          </g>
        }))}
      </svg>
      <label className="plot-scrubber"><span>Inspect sample</span><input type="range" min={0} max={Math.max(1, data.length - 1)}
        disabled={data.length < 2} value={data.findIndex(p => p.row.id === active.row.id)} aria-valuetext={seconds(active.row.simulation_time)}
        onChange={e => setSelected(data[Number(e.target.value)]?.row.id ?? null)} /></label>
      <div className="plot-reading"><strong>{seconds(active.row.simulation_time)}</strong>
        {active.values.map((v, i) => <span key={config.measurements[i]}>{config.measurements[i]} <b>{value(v)} {config.unit}</b></span>)}</div>
      <ObservabilityLabel>{data.length} stored {data.length === 1 ? 'sample' : 'samples'} · gaps are preserved</ObservabilityLabel>
    </> : <Empty>No stored samples in this selection. Advance the simulation or widen the range.</Empty>}
  </div>
}
