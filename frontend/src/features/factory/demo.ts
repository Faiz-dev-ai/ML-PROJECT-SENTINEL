import { api } from '../../api/client'
import type { LiveState } from '../../api/contracts'
import { liveStore, type Connection } from '../../live/store'
import { message } from '../../ui/format'

import type { Scenario } from './demo-presets'

export type DemoPlan = {
  scenario: Scenario; machineId: string; run: string; generation: string; time: number; faultId: string
  priorLoad: number; priorRPM: number
}
type DemoState = { state: LiveState | null; connection: Connection }
type Commands = Pick<typeof api, 'controls' | 'fault' | 'machineAction' | 'scheduler'>
export type DemoResult = { status: 'completed' | 'cancelled' | 'failed'; accepted: readonly string[]; detail: string }

export function canPrepareDemo(state: LiveState, machineId: string) {
  const machine = state.machines.find(m => m.machine_id === machineId)
  return !state.scheduler.playing && machine?.lifecycle === 'OFFLINE' && machine.actual_rpm === 0 && !machine.fault_active &&
    state.intelligence.mode === 'monitoring_only' && !state.intelligence.autonomous_permitted
}

export async function runDemo(plan: DemoPlan, signal: AbortSignal, onAccepted: (step: string) => void,
  commands: Commands = api, get: () => DemoState = liveStore.getForControl): Promise<DemoResult> {
  const accepted: string[] = []
  function currentRun() {
    const { state, connection } = get()
    if (connection !== 'live' || !state) throw new Error('The live connection was interrupted.')
    if (state.run_id !== plan.run || state.generation !== plan.generation ||
      !state.machines.some(m => m.machine_id === plan.machineId)) {
      throw new Error('The reviewed simulation generation or machine changed. Accepted steps belong to the earlier context.')
    }
    return state
  }
  function check() {
    signal.throwIfAborted()
    const state = currentRun()
    if (state.simulation_time !== plan.time || state.scheduler.playing ||
      state.intelligence.mode !== 'monitoring_only' || state.intelligence.autonomous_permitted) {
      throw new Error('The reviewed simulation context changed. Check the live state.')
    }
    return state
  }
  async function step(label: string, action: () => Promise<unknown>) {
    check()
    await action()
    accepted.push(label)
    onAccepted(label)
  }
  try {
    const initial = check()
    const original = initial.machines.find(m => m.machine_id === plan.machineId)
    if (!canPrepareDemo(initial, plan.machineId) || original?.operating_load !== plan.priorLoad || original.commanded_rpm !== plan.priorRPM) {
      throw new Error('The machine or its requested settings changed since review.')
    }
    const { scenario, machineId, generation } = plan
    await step('Control settings', () => commands.controls(machineId, { load: scenario.load, rpm: scenario.rpm }, generation))
    if (scenario.fault) {
      const { delay, ...fault } = scenario.fault
      await step('Fault scheduled', () => commands.fault(machineId, { ...fault, injection_time: plan.time + delay, fault_id: plan.faultId }, generation))
    }
    await step('Machine started', () => commands.machineAction(machineId, 'start', generation))
    await step('Playback started', () => commands.scheduler('play', generation))
    if (signal.aborted) return { status: 'cancelled', accepted, detail: 'Playback was accepted before cancellation could take effect. Use Pause or Stop machine as needed.' }
    currentRun()
    return { status: 'completed', accepted, detail: 'The backend accepted the scenario. Watch the live machine readings for the actual outcome.' }
  } catch (error) {
    return { status: signal.aborted ? 'cancelled' : 'failed', accepted, detail: signal.aborted
      ? 'No further requests were sent after cancellation. A request already sent may have taken effect.'
      : message(error) }
  }
}
