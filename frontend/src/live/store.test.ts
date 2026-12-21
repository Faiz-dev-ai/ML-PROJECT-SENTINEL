import { afterEach, describe, expect, it, vi } from 'vitest'
import type { StreamFrame, HistoryRecord } from '../api/contracts'
import { streamFrame } from '../api/contracts'
import { acceptsFrame, createLiveStore, mergeRecords, retryDelay } from './store'

function frame(sequence = 1, generation = 'g1', time = 0): StreamFrame {
  return {
    schema_version: '1.0.0', type: sequence === 1 ? 'snapshot' : 'update', sequence, history_cursor: 0, records: [],
    state: {
      run_id: 'runA', generation, simulation_time: time, machines: [],
      scheduler: { generation, simulation_time: time, playing: false, speed: 1, step_seconds: 1,
        inference_enabled: false, inference_interval: 1, inference_in_flight: false, inference_status: 'disabled', last_error: null },
      intelligence: { mode: 'monitoring_only', autonomous_permitted: false, availability: 'unconfigured', provenance: null, last_error: null },
    },
  }
}
const event = (id: number, generation = 'g1'): HistoryRecord =>
  ({ id, generation, kind: 'event', machine_id: 'fixture', simulation_time: 1, payload: { type: 'FAULT_INJECTED' } })

class Socket {
  close = vi.fn()
  onmessage: ((e: {data: string}) => void) | null = null
  onclose: (() => void) | null = null
  onerror: (() => void) | null = null
  sendFromServer(data: unknown) { this.onmessage?.({ data: JSON.stringify(data) }) }
}
function fixture(history = vi.fn().mockResolvedValue({ items: [], next_after: null })) {
  const sockets: Socket[] = []
  const connect = vi.fn(() => {
    const socket = new Socket()
    sockets.push(socket)
    return socket as unknown as WebSocket
  })
  const store = createLiveStore({ connect, history })
  store.start()
  return { sockets, connect, store, history }
}
afterEach(() => vi.useRealTimers())

describe('stream contract', () => {
  it('validates version, a coherent clock and strict numeric values', () => {
    const accepted = frame()
    expect(streamFrame.safeParse(accepted).success).toBe(true)
    expect(streamFrame.safeParse({ ...accepted, schema_version: '2.0.0' }).success).toBe(false)
    expect(streamFrame.safeParse({ ...accepted, state: { ...accepted.state, simulation_time: '0' } }).success).toBe(false)
    expect(streamFrame.safeParse({ ...accepted, state: { ...accepted.state, simulation_time: 1 } }).success).toBe(false)
  })
  it('rejects gaps and a backward clock inside one generation', () => {
    expect(acceptsFrame(frame(2))).toBe(false)
    expect(acceptsFrame(frame(3), frame(1))).toBe(false)
    expect(acceptsFrame(frame(2, 'g1', 0), frame(1, 'g1', 4))).toBe(false)
    expect(acceptsFrame(frame(2, 'g2', 0), frame(1, 'g1', 4))).toBe(true)
  })
  it('deduplicates by record ID, preserves old generation and caps the buffer', () => {
    const result = mergeRecords([event(1), event(2)], [event(4, 'g2'), event(3, 'g1'), event(4, 'ignored')], 2)
    expect(result.map(r => [r.id, r.generation])).toEqual([[3,'g1'], [4,'g2']])
  })
  it('reconnects with backoff, ignores obsolete callbacks and cleans up', () => {
    vi.useFakeTimers()
    const { sockets, store, connect } = fixture()
    store.start()
    expect(connect).toHaveBeenCalledTimes(1)
    sockets[0]?.sendFromServer(frame())
    const obsolete = sockets[0]?.onmessage
    sockets[0]?.onclose?.()
    expect(store.get().connection).toBe('stale')
    vi.advanceTimersByTime(retryDelay(0))
    sockets[1]?.sendFromServer(frame(1, 'g2'))
    obsolete?.({ data: JSON.stringify(frame(1, 'g1')) })
    expect(store.get().state?.generation).toBe('g2')
    expect(store.get().connection).toBe('live')
    store.stop()
    expect(sockets[1]?.close).toHaveBeenCalledOnce()
    vi.runAllTimers()
    expect(connect).toHaveBeenCalledTimes(2)
  })
  it('withholds unsupported streams until an explicit retry', () => {
    vi.useFakeTimers()
    const { sockets, store, connect } = fixture()
    sockets[0]?.sendFromServer({ ...frame(), schema_version: '99' })
    expect(store.get().connection).toBe('incompatible')
    vi.runAllTimers()
    expect(connect).toHaveBeenCalledOnce()
    store.retry()
    expect(connect).toHaveBeenCalledTimes(2)
    store.stop()
  })
  it('recovers a resync cursor without overwriting a reset snapshot', async () => {
    const backfill = vi.fn().mockImplementation(async (kind: string) => ({
      items: kind === 'event' ? [event(2,'g1'), event(3,'g2')] : [], next_after: null,
    }))
    const { sockets, store } = fixture(backfill)
    sockets[0]?.sendFromServer(frame())
    sockets[0]?.sendFromServer({ ...frame(2), history_cursor: 1, records: [event(1)] })
    sockets[0]?.sendFromServer({ ...frame(3,'g2'), type: 'resync', history_cursor: 3 })
    await vi.waitFor(() => expect(store.get().recovery).toBe('idle'))
    expect(backfill).toHaveBeenCalledWith('event', { after: 1, limit: 200, generation: undefined }, expect.any(AbortSignal))
    expect(store.get().state?.generation).toBe('g2')
    expect(store.get().records.event.map(r => r.generation)).toEqual(['g1','g1','g2'])
    store.stop()
  })
  it('keeps a legitimately idle stream connected after the initial deadline', () => {
    vi.useFakeTimers()
    vi.setSystemTime(new Date('2026-01-01T00:00:00Z'))
    const { sockets, store, connect } = fixture()
    sockets[0]?.sendFromServer(frame())
    const receivedAt = store.get().receivedAt
    vi.advanceTimersByTime(60_000)
    expect(store.get().connection).toBe('live')
    expect(store.get().receivedAt).toBe(receivedAt)
    expect(connect).toHaveBeenCalledOnce()
    store.stop()
  })
  it('retries a failed gap from its original cursor even after newer frames arrive', async () => {
    let fail = true
    const history = vi.fn().mockImplementation(async (kind: string) => {
      if (kind === 'event' && fail) throw new Error('Temporary archive failure')
      return { items: kind === 'event' ? [event(2, 'g1'), event(3, 'g2')] : [], next_after: null }
    })
    const { sockets, store } = fixture(history)
    sockets[0]?.sendFromServer(frame())
    sockets[0]?.sendFromServer({ ...frame(2), history_cursor: 1, records: [event(1)] })
    sockets[0]?.sendFromServer({ ...frame(3, 'g2'), type: 'resync', history_cursor: 3 })
    await vi.waitFor(() => expect(store.get().recovery).toBe('limited'))
    sockets[0]?.sendFromServer({ ...frame(4, 'g2'), history_cursor: 4, records: [event(4, 'g2')] })
    fail = false
    store.retryHistory()
    await vi.waitFor(() => expect(store.get().recovery).toBe('idle'))
    expect(history.mock.calls.filter(([kind]) => kind === 'event').map(([, query]) => query.after)).toEqual([1, 1])
    expect(store.get().records.event.map(row => row.id)).toEqual([1, 2, 3, 4])
    expect(sockets).toHaveLength(1)
    store.stop()
  })
})
