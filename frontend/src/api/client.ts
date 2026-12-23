import { z } from 'zod'
import * as contract from './contracts'

const backend = new URL(import.meta.env.VITE_BACKEND_URL || 'http://127.0.0.1:8765')
if (!['http:', 'https:'].includes(backend.protocol) || backend.username || backend.password ||
  backend.pathname !== '/' || backend.search || backend.hash) {
  throw new Error('VITE_BACKEND_URL must be an HTTP(S) origin')
}
export const backendOrigin = backend.origin
const prefix = '/api/v1'
export function streamUrl() {
  const url = new URL(prefix + '/stream', backend)
  url.protocol = backend.protocol === 'https:' ? 'wss:' : 'ws:'
  return url.href
}
export class ApiError extends Error {
  constructor(public code: string, message: string, public status?: number) { super(message) }
}
type Parameters = Record<string, string | number | undefined>
interface RequestOptions {
  method?: 'GET' | 'POST' | 'PATCH'
  body?: unknown
  query?: Parameters
  signal?: AbortSignal
  generation?: string
}
export async function request<T>(path: string, schema: z.ZodType<T>, options: RequestOptions = {}): Promise<T> {
  const url = new URL(prefix + path, backend)
  for (const [key, value] of Object.entries(options.query ?? {})) if (value !== undefined) url.searchParams.set(key, String(value))
  const timeout = AbortSignal.timeout(8000)
  const signal = options.signal ? AbortSignal.any([options.signal, timeout]) : timeout
  let response: Response
  let payload: unknown
  try {
    response = await fetch(url, {
      method: options.method ?? 'GET', signal, cache: 'no-store', redirect: 'error',
      headers: {
        ...(options.generation === undefined ? {} : { 'X-Simulation-Generation': options.generation }),
        ...(options.body === undefined ? {} : { 'Content-Type': 'application/json' }),
      },
      ...(options.body === undefined ? {} : { body: JSON.stringify(options.body) }),
    })
    try { payload = await response.json() } catch (error) {
      if (signal.aborted) throw error
      payload = undefined
    }
  } catch (error) {
    if (options.signal?.aborted) throw error
    const check = options.method ? ' Check live state before retrying.' : ''
    if (timeout.aborted) throw new ApiError('timeout', 'The backend response timed out.' + check)
    throw new ApiError('network', 'Cannot reach the backend. Check the service and the configured origin.' + check)
  }
  if (!response.ok) {
    const error = contract.errorBody.safeParse(payload)
    if (error.success) throw new ApiError(error.data.error.code, error.data.error.message, response.status)
    throw new ApiError('http', 'Backend request failed (' + response.status + ').', response.status)
  }
  const result = schema.safeParse(payload)
  if (!result.success) throw new ApiError('schema', 'The backend returned an unsupported response. Check the API version.')
  return result.data
}
const machinePath = (id: string) => '/machines/' + encodeURIComponent(id)
export const api = {
  runs: (after: number, signal?: AbortSignal) => request('/history/runs', contract.page(contract.run), { signal, query: { after, limit: 100 } }),
  generations: (run: string, after: number, signal?: AbortSignal) =>
    request('/history/runs/' + encodeURIComponent(run) + '/generations', contract.page(contract.generation), { signal, query: { after, limit: 100 } }),
  history: async (kind: contract.RecordKind, query: Parameters, signal?: AbortSignal) => {
    const page = await request('/history/' + kind, contract.page(contract.historyRecord), { query, signal })
    if (page.items.some(r => r.kind !== kind || r.id <= Number(query.after ?? 0) ||
      (query.generation !== undefined && r.generation !== query.generation) ||
      (query.machine_id !== undefined && r.machine_id !== query.machine_id))) {
      throw new ApiError('schema', 'The backend returned mismatched history records.')
    }
    return page
  },
  scheduler: (action: 'play' | 'pause' | 'resume', generation: string) => request('/scheduler/' + action, contract.scheduler, { method: 'POST', generation }),
  configure: (body: z.input<typeof contract.schedulerInput>, generation: string) =>
    request('/scheduler', contract.scheduler, { method: 'PATCH', generation, body: contract.schedulerInput.parse(body) }),
  step: (seconds: number, generation: string) => request('/simulation/step', contract.simulationView, { method: 'POST', generation, body: { seconds } }),
  reset: (generation: string) => request('/simulation/reset', contract.simulationView, { method: 'POST', generation }),
  machineAction: (id: string, action: 'start' | 'stop', generation: string) =>
    request(machinePath(id) + '/' + action, contract.machineView, { method: 'POST', generation }),
  controls: (id: string, body: z.input<typeof contract.controlInput>, generation: string) =>
    request(machinePath(id) + '/controls', contract.machineView, { method: 'PATCH', generation, body: contract.controlInput.parse(body) }),
  fault: (id: string, body: z.input<typeof contract.faultInput>, generation: string) =>
    request(machinePath(id) + '/faults', contract.machineView, { method: 'POST', generation, body: contract.faultInput.parse(body) }),
  maintenance: (id: string, body: z.input<typeof contract.maintenanceInput>, generation: string) =>
    request(machinePath(id) + '/maintenance', contract.machineView, { method: 'POST', generation, body: contract.maintenanceInput.parse(body) }),
  infer: (id: string, generation: string) => request(machinePath(id) + '/inference', contract.prediction, { method: 'POST', generation }),
}
