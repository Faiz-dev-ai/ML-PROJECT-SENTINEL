import { useState, type FormEvent } from 'react'
import { useMutation } from '@tanstack/react-query'
import { Empty, Panel } from '../../ui/components'
import { message } from '../../ui/format'
import { request } from '../../api/client'
import { experiment, rules, scenario, type Scenario } from './contracts'

export const scenarioName = (id: string) => ({
  normal: 'Normal operation', overload: 'Progressive overload', cooling: 'Progressive cooling degradation',
  tool: 'Progressive tool degradation', rotational: 'Progressive rotational degradation',
  hdf: 'Heat dissipation failure', 'pwf-startup': 'Power failure during startup', 'pwf-steady': 'Power limits at running speed',
  osf: 'Overstrain failure', twf: 'Tool wear failure', rnf: 'Random failure', 'demand-profile': 'Scheduled demand profile',
}[id] ?? id)

export function parseSeedInputs(text: string) {
  if (!text.trim()) return undefined
  const seeds = text.split(',').map(item => item.trim())
  if (seeds.some(seed => !/^(0|[1-9][0-9]{0,19})$/.test(seed) || BigInt(seed) > 2n ** 64n - 1n)) {
    throw new Error('Enter comma-separated unsigned 64-bit decimal seeds.')
  }
  if (new Set(seeds).size !== seeds.length) throw new Error('Use distinct trial seeds in one batch.')
  return seeds
}

export function Setup({ configuration, limit, onCreate }: { configuration: Scenario; limit: number; onCreate: (id: string) => void }) {
  const [draft, setDraft] = useState(configuration)
  const [advanced, setAdvanced] = useState<string>()
  const [error, setError] = useState('')
  const machine = draft.machines[0]!
  const fault = draft.faults[0]
  const create = useMutation({
    mutationFn: (body: unknown) => request('/experiments', experiment, { method: 'POST', body }),
    onSuccess: row => onCreate(row.id),
  })
  function updateMachine(patch: Partial<typeof machine>) {
    setDraft(current => ({ ...current, machines: [{ ...current.machines[0]!, ...patch }, ...current.machines.slice(1)] }))
    setAdvanced(undefined)
  }
  function updateFault(patch: Partial<NonNullable<typeof fault>>) {
    if (!fault) return
    setDraft(current => ({ ...current, faults: [{ ...fault, ...patch }, ...current.faults.slice(1)] }))
    setAdvanced(undefined)
  }
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    create.reset()
    setError('')
    try {
      const form = new FormData(event.currentTarget)
      const seeds = parseSeedInputs(String(form.get('seeds') ?? ''))
      const trialCount = Number(form.get('trial_count'))
      if (seeds && seeds.length !== trialCount) throw new Error('Supply one explicit seed per trial.')
      if (advanced !== undefined) throw new Error('Apply or discard the edited JSON before saving.')
      const kind = String(form.get('repair'))
      create.mutate({
        name: form.get('name'), configuration: draft, trial_count: trialCount, seeds, stopping: form.get('stopping'),
        base_seed: seeds ? undefined : String(form.get('base_seed')),
        recovery: kind ? { kind, duration_seconds: Number(form.get('duration')), restart: form.has('restart') } : null,
      })
    } catch (cause) { setError(message(cause)) }
  }

  return <Panel title="Configure baseline">
    <form className="form-stack experiment-form" onSubmit={submit}>
      <fieldset disabled={create.isPending}>
        <label>Experiment name<input name="name" required maxLength={96} defaultValue={scenarioName(draft.scenario_id)} /></label>
        <label>Trial count<input name="trial_count" type="number" min={1} max={limit} defaultValue={1} required /></label>
        <label>Horizon (s)<input type="number" step="any" min={0.01} max={3600} required value={draft.horizon_seconds}
          onChange={e => { setDraft({ ...draft, horizon_seconds: Number(e.target.value) }); setAdvanced(undefined) }} /></label>
        <label>Base seed<input name="base_seed" inputMode="numeric" pattern="[0-9]{1,20}" defaultValue={String(configuration.seed)} required /></label>
        <label className="experiment-wide">Explicit seeds, optional<input name="seeds" placeholder="7, 19, 61" /></label>
        <p className="caption experiment-wide">Without explicit seeds, the worker derives one seed per trial from the base seed. Preset seeds are development inputs. Use explicit seeds to replay a previous trial.</p>
        <label>Stop at<select name="stopping"><option value="horizon">Fixed horizon</option><option value="first_failure">First failure step or horizon</option></select></label>
      </fieldset>
      <details>
        <summary>Machine, faults and service policy</summary>
        <fieldset disabled={create.isPending}>
          <legend>Primary machine · {machine.machine_id}</legend>
          <label>Product grade<select value={machine.product_type} onChange={e => {
            const product_type = e.target.value as typeof machine.product_type
            updateMachine({ product_type })
          }}><option>L</option><option>M</option><option>H</option></select></label>
          <label>Requested load (0–1)<input type="number" min={0} max={1} step="any" value={machine.initial_load} onChange={e => updateMachine({ initial_load: Number(e.target.value) })} /></label>
          <label>Commanded RPM<input type="number" min={0} step="any" value={machine.commanded_rpm} onChange={e => updateMachine({ commanded_rpm: Number(e.target.value) })} /></label>
          <label>Initial actual RPM<input type="number" min={0} step="any" value={machine.initial_state.actual_rpm}
            onChange={e => updateMachine({ initial_state: { ...machine.initial_state, actual_rpm: Number(e.target.value) } })} /></label>
          <label>Initial process temperature (K)<input type="number" min={0} step="any" value={machine.initial_state.process_temperature}
            onChange={e => updateMachine({ initial_state: { ...machine.initial_state, process_temperature: Number(e.target.value) } })} /></label>
          <label>Initial dataset wear (min)<input type="number" min={0} step="any" value={machine.initial_dataset_wear}
            onChange={e => updateMachine({ initial_dataset_wear: Number(e.target.value) })} /></label>
          <label className="experiment-check"><input type="checkbox" checked={machine.start_running} onChange={e => updateMachine({ start_running: e.target.checked })} /> Initialize running</label>
          <fieldset className="experiment-wide experiment-rules">
            <legend>Physical failure mechanisms</legend>
            {rules.map(rule => <label className="experiment-check" key={rule}><input type="checkbox" checked={machine.enabled_rules.includes(rule)}
              onChange={e => updateMachine({ enabled_rules: e.target.checked ? [...machine.enabled_rules, rule] : machine.enabled_rules.filter(item => item !== rule) })} /> {rule}</label>)}
          </fieldset>
        </fieldset>
        {fault && <fieldset disabled={create.isPending}>
          <legend>First scheduled fault · {fault.kind}</legend>
          <label>Activation time (s)<input type="number" min={0} step="any" value={fault.injection_time} onChange={e => updateFault({ injection_time: Number(e.target.value) })} /></label>
          <label>Initial fault severity<input type="number" min={0} max={1} step="any" value={fault.severity} onChange={e => updateFault({ severity: Number(e.target.value) })} /></label>
          <label>Severity per cutting second<input type="number" min={0} step="any" value={fault.progression_rate} onChange={e => updateFault({ progression_rate: Number(e.target.value) })} /></label>
        </fieldset>}
        <fieldset disabled={create.isPending}>
          <legend>Optional maintenance policy · one service per machine</legend>
          <label>Service type<select name="repair"><option value="">None</option><option value="GENERAL_RECOVERY">General recovery</option><option value="REPLACE_TOOL">Replace tool</option>
            <option value="REPAIR_COOLING">Repair cooling</option><option value="REPAIR_MECHANICAL">Repair mechanical</option></select></label>
          <label>Planned service duration (s)<input name="duration" type="number" min={.1} max={3600} step="any" defaultValue={4} required /></label>
          <label className="experiment-check"><input name="restart" type="checkbox" /> Restart after recovery</label>
        </fieldset>
        <label>Full configuration JSON<textarea rows={9} value={advanced ?? JSON.stringify(draft, null, 2)} onChange={e => setAdvanced(e.target.value)} /></label>
        <div className="actions">
          <button type="button" disabled={advanced === undefined} onClick={() => {
            try { setDraft(scenario.parse(JSON.parse(advanced!))); setAdvanced(undefined); setError('') }
            catch (cause) { setError(message(cause)) }
          }}>Apply JSON</button>
          <button type="button" disabled={advanced === undefined} onClick={() => setAdvanced(undefined)}>Discard JSON edits</button>
        </div>
      </details>
      {(error || create.error) && <Empty error>{error || message(create.error)}</Empty>}
      <div className="actions"><button className="primary" type="submit" disabled={create.isPending}>{create.isPending ? 'Saving…' : 'Save configuration'}</button></div>
    </form>
  </Panel>
}
