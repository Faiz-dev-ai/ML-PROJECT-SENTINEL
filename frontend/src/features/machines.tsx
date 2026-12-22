import { useMemo } from 'react'
import { Link, useParams } from 'react-router-dom'
import { useLive } from '../live/store'
import { Badge, Empty, Heading, Lifecycle, Panel, Readout } from '../ui/components'
import { TelemetryChart } from '../ui/chart'
import { machineLabel, seconds } from '../ui/format'
import { ContextEmpty, machineRoute, PredictionDetails } from './shared'
import { MachineControl } from './machine-control'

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
