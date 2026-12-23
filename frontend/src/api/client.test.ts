import { expect, it, vi } from 'vitest'
import { z } from 'zod'
import { api, request } from './client'
import { controlInput, faultInput, maintenanceInput, schedulerInput } from './contracts'

it('surfaces structured simulator errors without treating them as success', async () => {
  vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response(JSON.stringify({
    error: { code: 'playback_active', message: 'Pause playback before manually stepping' },
  }), { status: 409 }))
  await expect(request('/simulation/step', z.object({}), { method: 'POST' })).rejects.toMatchObject({
    status: 409, code: 'playback_active', message: 'Pause playback before manually stepping',
  })
})
it('rejects successful responses that do not match the contract', async () => {
  vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response('{"seconds":"2"}'))
  await expect(request('/simulation', z.object({ seconds: z.number() }))).rejects.toMatchObject({ code: 'schema' })
})
it('distinguishes network failures on mutating requests', async () => {
  vi.spyOn(globalThis, 'fetch').mockRejectedValue(new TypeError('network'))
  await expect(request('/simulation/step', z.object({}), { method: 'POST' })).rejects.toThrow('Check live state before retrying')
})
it('validates operational payloads against backend input bounds', () => {
  expect(controlInput.safeParse({ rpm: 0, load: 0 }).success).toBe(true)
  for (const body of [{}, { rpm: Infinity }, { load: 1.1 }, { load: '0.5' }, { rpm: null }, { rpm: 2, extra: true }]) {
    expect(controlInput.safeParse(body).success).toBe(false)
  }
  expect(schedulerInput.safeParse({ speed: 16, step_seconds: .01, inference_enabled: true, inference_interval: 3600 }).success).toBe(true)
  expect(schedulerInput.safeParse({ speed: 16.01, step_seconds: .01, inference_enabled: true, inference_interval: 1 }).success).toBe(false)
  expect(faultInput.safeParse({ fault_id: 'invalid id', kind: 'TOOL', severity: .1, injection_time: 2, progression_rate: 0 }).success).toBe(false)
  expect(maintenanceInput.safeParse({ kind: 'REPLACE_TOOL', duration_seconds: 0 }).success).toBe(false)
})

it('sends the reviewed generation and reports stale rejection without retrying', async () => {
  const fetch = vi.spyOn(globalThis, 'fetch').mockReset().mockResolvedValue(new Response(JSON.stringify({
    error: { code: 'stale_generation', message: 'Review the current state before submitting again.' },
  }), { status: 412 }))
  const generation = 'a'.repeat(32)
  await expect(api.controls('machine_001', { load: .8 }, generation)).rejects.toMatchObject({
    status: 412, code: 'stale_generation',
  })
  expect(fetch).toHaveBeenCalledTimes(1)
  expect(fetch.mock.calls[0]?.[1]).toMatchObject({
    method: 'PATCH', headers: { 'X-Simulation-Generation': generation, 'Content-Type': 'application/json' },
  })
})
