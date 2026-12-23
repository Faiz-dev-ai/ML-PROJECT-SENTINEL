import { expect, it, vi } from 'vitest'
import { liveState } from '../../api/contracts'
import { canPrepareDemo, runDemo, type DemoPlan } from './demo'
import { scenarios } from './demo-presets'

function fixture() {
  const state = liveState.parse({
    run_id: 'run', generation: 'gen', simulation_time: 20,
    scheduler: { playing: false, speed: 1, step_seconds: 1, simulation_time: 20, generation: 'gen',
      inference_enabled: false, inference_interval: 1, inference_in_flight: false, inference_status: 'disabled', last_error: null },
    intelligence: { mode: 'monitoring_only', availability: 'unconfigured', autonomous_permitted: false, provenance: null, last_error: null },
    machines: [{ machine_id: 'bay', lifecycle: 'OFFLINE', actual_rpm: 0, commanded_rpm: 1450, operating_load: .4,
      torque_nm: null, mechanical_power_w: null, process_temperature_k: 310, ambient_temperature_k: 298,
      tool_wear_minutes: 0, active_cutting_minutes: 0, fault_active: false, maintenance_active: false, latest_prediction: null }],
  })
  const plan: DemoPlan = { scenario: scenarios[1]!, machineId: 'bay', run: 'run', generation: 'gen', time: 20, faultId: 'demo-fault', priorLoad: .4, priorRPM: 1450 }
  const command = () => vi.fn<(...args: unknown[]) => Promise<never>>().mockResolvedValue(undefined as never)
  const commands = { controls: command(), fault: command(), machineAction: command(), scheduler: command() }
  const get = () => ({ state, connection: 'live' as const })
  return { state, plan, commands, get }
}

it('applies the reviewed settings, schedules the progressive fault, starts the machine, then plays', async () => {
  const { commands, plan, get } = fixture()
  const accepted: string[] = []
  const result = await runDemo(plan, new AbortController().signal, step => accepted.push(step), commands, get)
  expect(result.status).toBe('completed')
  expect(accepted).toEqual(['Control settings', 'Fault scheduled', 'Machine started', 'Playback started'])
  expect(commands.controls).toHaveBeenCalledExactlyOnceWith('bay', { load: .65, rpm: 1500 }, plan.generation)
  expect(commands.fault).toHaveBeenCalledExactlyOnceWith('bay', {
    kind: 'OVERLOAD', severity: .15, progression_rate: .02, injection_time: 28, fault_id: 'demo-fault',
  }, plan.generation)
  expect(commands.machineAction).toHaveBeenCalledExactlyOnceWith('bay', 'start', plan.generation)
  expect(commands.scheduler).toHaveBeenCalledExactlyOnceWith('play', plan.generation)
})

it('retains only accepted stages on failure and does not start or play', async () => {
  const { commands, plan, get } = fixture()
  commands.fault.mockRejectedValueOnce(new Error('Fault conflict'))
  expect(await runDemo(plan, new AbortController().signal, () => {}, commands, get)).toEqual({
    status: 'failed', detail: 'Fault conflict', accepted: ['Control settings'],
  })
  expect(commands.machineAction).not.toHaveBeenCalled()
})

it('records an in-flight accepted response after cancellation and sends no further request', async () => {
  const { commands, plan, get } = fixture()
  const controller = new AbortController()
  commands.controls.mockImplementationOnce(async () => { controller.abort(); return undefined as never })
  const result = await runDemo(plan, controller.signal, () => {}, commands, get)
  expect(result).toMatchObject({ status: 'cancelled', accepted: ['Control settings'] })
  expect(commands.fault).not.toHaveBeenCalled()
})

it('abandons preparation if generation or permissions change and rejects stale review', async () => {
  const { commands, plan, state, get } = fixture()
  const token = new AbortController().signal
  state.intelligence.autonomous_permitted = true
  expect(canPrepareDemo(state, plan.machineId)).toBe(false)
  expect((await runDemo(plan, token, () => {}, commands, get)).status).toBe('failed')
  expect(commands.controls).not.toHaveBeenCalled()
  state.intelligence.autonomous_permitted = false
  const result = await runDemo(plan, token, () => { state.generation = 'new-gen' }, commands, get)
  expect(result).toMatchObject({ status: 'failed', accepted: ['Control settings'] })
  expect(commands.fault).not.toHaveBeenCalled()
})

it('rejects a missing, moving, faulted or disconnected machine before sending a command', async () => {
  const { commands, plan, state, get } = fixture()
  expect(canPrepareDemo(state, 'missing')).toBe(false)
  state.machines[0]!.actual_rpm = 10
  expect(canPrepareDemo(state, 'bay')).toBe(false)
  state.machines[0]!.actual_rpm = 0
  state.machines[0]!.fault_active = true
  expect(canPrepareDemo(state, 'bay')).toBe(false)
  const result = await runDemo(plan, new AbortController().signal, () => {}, commands, () => ({ ...get(), connection: 'stale' }))
  expect(result).toMatchObject({ status: 'failed', accepted: [] })
  expect(commands.controls).not.toHaveBeenCalled()
})

it('does not report a running demonstration after reset overtakes the accepted Play response', async () => {
  const { commands, plan, state, get } = fixture()
  const result = await runDemo(plan, new AbortController().signal, step => {
    if (step === 'Playback started') state.generation = 'new'
  }, commands, get)
  expect(result).toMatchObject({ status: 'failed', accepted: ['Control settings', 'Fault scheduled', 'Machine started', 'Playback started'] })
  expect(result.detail).toContain('earlier context')
})
