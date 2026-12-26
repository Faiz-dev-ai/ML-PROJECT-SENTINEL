import { z } from 'zod'

const number = z.number().nonnegative()
const cursor = z.int().nonnegative()
const identifier = z.string().regex(/^[A-Za-z0-9_-]{1,64}$/)
export const lifecycle = z.enum(['OFFLINE', 'RUNNING', 'STOPPING', 'FAILED', 'MAINTENANCE'])
export const recordKind = z.enum(['telemetry', 'prediction', 'intervention', 'event'])
export const features = z.object({
  air_temperature: number, process_temperature: number, rotational_speed: number,
  torque: number, tool_wear: number, product_type: z.enum(['L', 'M', 'H']),
})
const correlation = z.object({
  request_id: identifier, machine_id: identifier, sample_id: z.string().min(1).max(160),
  simulation_time: number, generation: identifier, state_revision: cursor,
})
const reason = z.string().min(1).max(256)
const commandBase = { command_id: identifier, issued_at: number, expires_at: number }
const load = number.max(1)
export const faultKinds = ['COOLING', 'OVERLOAD', 'ROTATIONAL', 'TOOL'] as const
export const maintenanceKinds = ['REPLACE_TOOL', 'REPAIR_COOLING', 'REPAIR_MECHANICAL', 'GENERAL_RECOVERY'] as const
const command = z.discriminatedUnion('command', [
  z.object({ ...commandBase, command: z.literal('CONTINUE'), parameters: z.strictObject({}) }),
  z.object({ ...commandBase, command: z.literal('WARN'), parameters: z.object({ reason, severity: z.enum(['info','warning']) }) }),
  z.object({ ...commandBase, command: z.literal('REDUCE_LOAD'), parameters: z.object({ target_load: load }) }),
  z.object({ ...commandBase, command: z.literal('ADJUST_SPEED'), parameters: z.object({ target_rpm: number.positive() }) }),
  z.object({ ...commandBase, command: z.literal('CONTROLLED_SHUTDOWN'), parameters: z.object({ reason }) }),
  z.object({ ...commandBase, command: z.literal('START_MAINTENANCE'), parameters: z.object({
    reason, kind: z.enum(['REPAIR_COOLING', 'REPAIR_MECHANICAL', 'GENERAL_RECOVERY']), duration_seconds: number.positive(),
  }) }),
  z.object({ ...commandBase, command: z.literal('REPLACE_TOOL'), parameters: z.object({ reason, duration_seconds: number.positive() }) }),
  z.object({ ...commandBase, command: z.literal('RESUME_OPERATION'), parameters: z.object({ target_load: load, target_rpm: number.positive() }) }),
]).refine(value => value.expires_at >= value.issued_at)
const provenance = z.enum(['external_service', 'test_fixture'])
export const intervention = z.object({
  correlation, model_version: z.string(), provenance, command, authorized: z.boolean(),
  outcome: z.enum(['rejected', 'recorded', 'executed', 'failed']), reason: z.string(),
  applied_state: z.object({ lifecycle: z.enum(['RUNNING', 'STOPPING']), requested_load: load, commanded_rpm: number }).nullable(),
})
const score = number.max(1).nullable()
export const prediction = z.object({
  prediction: z.object({
    schema_version: z.literal('1.0.0'), correlation, prediction_valid: z.boolean(),
    predicted_class: z.enum(['normal', 'failure']).nullable(), model_score: score,
    anomaly_detected: z.boolean(), anomaly_score: score, risk_level: z.enum(['low', 'medium', 'high', 'unknown']),
    contributing_features: features.keyof().array().max(6), model_version: z.string(), intervention: command.nullable(),
  }).refine(p => (!p.prediction_valid || (p.predicted_class !== null && p.model_score !== null)) &&
    (!p.anomaly_detected || p.anomaly_score !== null) && new Set(p.contributing_features).size === p.contributing_features.length),
  provenance, compatibility_warnings: z.string().array(),
  disposition: z.enum(['accepted', 'invalid_prediction', 'stale_response']), intervention: intervention.nullable(),
})
export const intelligence = z.object({
  availability: z.enum(['unconfigured', 'untested', 'available', 'degraded']),
  mode: z.enum(['monitoring_only', 'autonomous']), autonomous_permitted: z.boolean(),
  provenance: provenance.nullable(), last_error: z.string().nullable(),
})
export const scheduler = z.object({
  playing: z.boolean(), speed: number, step_seconds: number, simulation_time: number, generation: identifier,
  inference_enabled: z.boolean(), inference_interval: number, inference_in_flight: z.boolean(),
  inference_status: z.string(), last_error: z.string().nullable(),
})
export const machine = z.object({
  machine_id: identifier, lifecycle, actual_rpm: number, commanded_rpm: number, operating_load: load,
  torque_nm: number.nullable(), mechanical_power_w: number.nullable(),
  process_temperature_k: number, ambient_temperature_k: number, tool_wear_minutes: number,
  active_cutting_minutes: number, completed_cycles: cursor.optional(),
  physics_sample_time_seconds: number.nullable().optional(),
  fault_active: z.boolean(), maintenance_active: z.boolean(),
  latest_prediction: prediction.nullable(),
})
export const liveState = z.object({
  run_id: identifier, generation: identifier, simulation_time: number, scheduler, intelligence, machines: machine.array().max(20),
}).refine(x => x.generation === x.scheduler.generation && x.simulation_time === x.scheduler.simulation_time &&
  new Set(x.machines.map(m => m.machine_id)).size === x.machines.length &&
  x.machines.every(m => !m.latest_prediction || (
    m.latest_prediction.prediction.correlation.generation === x.generation &&
    m.latest_prediction.prediction.correlation.machine_id === m.machine_id &&
    m.latest_prediction.prediction.correlation.simulation_time <= x.simulation_time)))
  .refine(x => x.machines.every(m => m.physics_sample_time_seconds == null ||
    m.physics_sample_time_seconds <= x.simulation_time))
export const telemetry = z.object({
  telemetry: z.object({ schema_version: z.literal('1.0.0'), machine_id: identifier, simulation_time: number, features }),
  operational: z.object({
    machine_id: identifier, simulation_time: number, lifecycle, active_cutting_minutes: number,
    completed_process_cycles: cursor, requested_load: load, commanded_rpm: number,
    mechanical_power_w: number, dataset_wear_minutes: number,
  }),
})
const entry = z.object({ id: cursor.positive(), generation: identifier, machine_id: identifier, simulation_time: number })
export const historyRecord = z.discriminatedUnion('kind', [
  entry.extend({ kind: z.literal('telemetry'), payload: telemetry }),
  entry.extend({ kind: z.literal('prediction'), payload: prediction }),
  entry.extend({ kind: z.literal('intervention'), payload: intervention }),
  entry.extend({ kind: z.literal('event'), payload: z.object({
    type: z.string(), maintenance_kind: z.string().optional(), injection_time: number.optional(),
  }) }),
]).refine(row => {
  if (row.kind === 'event') return true
  if (row.kind === 'telemetry') return [row.payload.telemetry, row.payload.operational].every(
    sample => sample.machine_id === row.machine_id && sample.simulation_time === row.simulation_time)
  const origin = row.kind === 'prediction' ? row.payload.prediction.correlation : row.payload.correlation
  return origin.generation === row.generation && origin.machine_id === row.machine_id && origin.simulation_time === row.simulation_time
})
export const heartbeatSubprotocol = 'sentinel.heartbeat.v1'
export const streamHeartbeat = z.strictObject({
  schema_version: z.literal('1.0.0'), type: z.literal('heartbeat'), sequence: cursor.positive(),
})
export const streamFrame = z.object({
  schema_version: z.literal('1.0.0'), type: z.enum(['snapshot', 'update', 'resync']),
  sequence: cursor.positive(), history_cursor: cursor, state: liveState, records: historyRecord.array().max(100),
}).refine(x => (x.type === 'update' || x.records.length === 0) &&
  x.records.every((r,i) => r.id <= x.history_cursor && (i === 0 || r.id > (x.records[i - 1]?.id ?? 0))))
export const run = z.object({ id: cursor.positive(), run_id: identifier, started_at: z.iso.datetime({ offset: true }), ended_at: z.iso.datetime({ offset: true }).nullable() })
export const generation = z.object({ id: cursor.positive(), generation: identifier, run_id: identifier,
  started_at: z.iso.datetime({ offset: true }), reason: z.enum(['startup', 'reset']) })
export function page<T extends { id: number }>(schema: z.ZodType<T>) {
  return z.object({ items: schema.array().max(200), next_after: cursor.positive().nullable() }).refine(
    p => p.items.every((row, i) => i === 0 || row.id > (p.items[i - 1]?.id ?? 0)) &&
    (p.next_after === null || p.next_after === p.items.at(-1)?.id))
}
export const machineView = z.object({
  observation: z.object({
    machine_id: identifier, lifecycle, requested_load: load, commanded_rpm: number,
    state: z.object({ actual_rpm: number, process_temperature: number, tool_usage_minutes: number }),
    environment: z.object({ ambient_temperature: number }),
    latest: z.object({ torque: number, mechanical_power: number }).nullable(),
  }),
  simulation_time: number, dataset_wear_minutes: number,
})
export const simulationView = z.object({ simulation_time: number, machines: machineView.array() })
export const errorBody = z.object({ error: z.object({ code: z.string(), message: z.string() }) })
export const controlInput = z.strictObject({ load: load.optional(), rpm: number.optional() }).refine(x => x.load !== undefined || x.rpm !== undefined)
export const faultInput = z.strictObject({ fault_id: identifier, kind: z.enum(faultKinds), severity: load, injection_time: number, progression_rate: number })
export const maintenanceInput = z.strictObject({ kind: z.enum(maintenanceKinds), duration_seconds: number.positive() })
export const schedulerInput = z.strictObject({ speed: number.min(.1).max(16), step_seconds: number.min(.01).max(400),
  inference_interval: number.min(.01).max(3600), inference_enabled: z.boolean() }).partial()
  .refine(body => Object.values(body).some(value => value !== undefined))
export type Machine = z.infer<typeof machine>
export type LiveState = z.infer<typeof liveState>
export type StreamFrame = z.infer<typeof streamFrame>
export type HistoryRecord = z.infer<typeof historyRecord>
export type RecordKind = z.infer<typeof recordKind>
export type Prediction = z.infer<typeof prediction>
export type Intervention = z.infer<typeof intervention>
