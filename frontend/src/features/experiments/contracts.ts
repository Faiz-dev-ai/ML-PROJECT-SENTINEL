import { z } from 'zod'

export const rules = ['HDF', 'PWF', 'OSF', 'TWF', 'RNF'] as const
const status = z.enum(['created', 'queued', 'running', 'completed', 'cancelled', 'failed'])
const arm = z.enum(['baseline', 'weighted_random_forest', 'weighted_xgboost'])
const counts = z.record(z.string(), z.number().int().nonnegative())
const fault = z.looseObject({
  fault_id: z.string(), machine_id: z.string(), kind: z.enum(['OVERLOAD', 'COOLING', 'TOOL', 'ROTATIONAL']),
  severity: z.number(), progression_rate: z.number(), injection_time: z.number(),
})
const machine = z.looseObject({
  machine_id: z.string(), product_type: z.enum(['L', 'M', 'H']), start_running: z.boolean(),
  initial_load: z.number(), commanded_rpm: z.number(), initial_dataset_wear: z.number(),
  enabled_rules: z.array(z.enum(rules)),
  initial_state: z.looseObject({ actual_rpm: z.number(), process_temperature: z.number() }),
  environment: z.looseObject({ ambient_temperature: z.number() }),
})
export const scenario = z.looseObject({
  scenario_id: z.string(), source_revision: z.string(), seed: z.number(), timestep_seconds: z.number(),
  horizon_seconds: z.number(), machines: z.array(machine).min(1), faults: z.array(fault),
})
export type Scenario = z.infer<typeof scenario>
export const catalog = z.object({
  source_revision: z.string(), source_dirty: z.boolean().nullable(),
  limits: z.object({ trials: z.number(), machines: z.number(), steps: z.number(), horizon_seconds: z.number() }),
  arms: z.array(z.object({ id: arm, available: z.boolean() })), scenarios: z.array(scenario),
})
const failure = z.object({
  at: z.number(), causes: z.array(z.string()), maintenance_started_at: z.number().nullable(),
  maintenance_completed_at: z.number().nullable(), running_at: z.number().nullable(),
  first_cycle_at: z.number().nullable(), seconds_to_first_cycle: z.number().nullable(), censored_at: z.number().nullable(),
})
const machineMetrics = z.object({
  failure_count: z.number(), completed_cycles: z.number(), downtime_seconds: z.number(),
  productive_seconds: z.number(), availability: z.number().nullable(), failures: z.array(failure),
  maintenance: z.array(z.object({
    at: z.number(), kind: z.string(), status: z.string(), actual_seconds: z.number(), planned_seconds: z.number().nullable(),
  })),
})
const metrics = z.object({
  elapsed_seconds: z.number(), failure_count: z.number(), first_eligible_sample_seconds: z.number().nullable(),
  causes: counts, first_failure: z.object({ seconds: z.number(), event_observed: z.boolean() }),
  failure_free_completion: z.boolean().nullable(), completed_cycles: z.number(), cycles_per_hour: z.number().nullable(),
  productive_seconds: z.number(), planned_downtime_seconds: z.number(), unplanned_downtime_seconds: z.number(),
  downtime_seconds: z.number(), availability: z.number().nullable(), maintenance_count: z.number(),
  tool_replacements: z.number(), machines: z.record(z.string(), machineMetrics),
  interventions_enabled: z.literal(false), intervention_effectiveness: z.null(), estimated_cost: z.null(),
})
const trial = z.object({
  id: z.string(), ordinal: z.number(), status, seed: z.string(), steps_done: z.number(), steps_planned: z.number(),
  simulated_seconds: z.number(), metrics: metrics.nullable(), error: z.string().nullable(), configuration_digest: z.string(),
  pairing_key: z.string(), source_revision: z.string(), trace_digest: z.string().nullable(),
})
export type Trial = z.infer<typeof trial>
export const trialDetail = trial.extend({ exact_plan_json: z.string() })
const listing = z.object({
  id: z.string(), name: z.string(), status, arm, scenario_id: z.string(), created_at: z.string(),
})
export const experiment = listing.extend({
  trials: z.array(trial), cancel_requested: z.boolean(), stopping: z.enum(['horizon', 'first_failure']),
  error: z.string().nullable(),
})
export const experimentPage = z.object({ items: z.array(listing), next_before: z.number().nullable() })
const description = z.object({
  n: z.number(), mean: z.number(), median: z.number(), sample_sd: z.number().nullable(), min: z.number(), max: z.number(),
  q1: z.number().nullable(), q3: z.number().nullable(),
}).nullable()
export const summary = z.object({
  trial_count: z.number(), completed: z.number(), cancelled: z.number(), failed: z.number(),
  censored_first_failure: z.number(), failure_free_completions: z.number(),
  observed_first_failure_seconds: description, failures: description, completed_cycles: description,
  downtime_seconds: description, availability: description,
})
export const events = z.object({
  next_after: z.number().nullable(),
  items: z.array(z.object({
    event_id: z.string(), machine_id: z.string().nullable(), simulation_time: z.number(), kind: z.string(),
    data: z.record(z.string(), z.unknown()),
  })),
})
