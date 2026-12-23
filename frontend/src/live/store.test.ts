import { afterEach, describe, expect, it, vi } from 'vitest'
import type { StreamFrame, HistoryRecord } from '../api/contracts'
import { heartbeatSubprotocol, streamFrame } from '../api/contracts'
import { acceptsFrame, createLiveStore, heartbeatDeadlineMs, mergeRecords, retryDelay } from './store'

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

const heartbeat = (sequence = 1) => ({ schema_version: '1.0.0', type: 'heartbeat', sequence })

class Socket {
  protocol = heartbeatSubprotocol
  onopen: (() => void) | null = null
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
    expect(store.get().connection).toBe('disconnected')
    vi.advanceTimersByTime(retryDelay(0))
    expect(store.get().connection).toBe('reconnecting')
    sockets[1]?.onopen?.()
    expect(store.get().connection).toBe('resynchronizing')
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
  it('keeps paused state live with heartbeats without touching snapshot receipt or history', () => {
    vi.useFakeTimers()
    vi.setSystemTime(new Date('2026-01-01T00:00:00Z'))
    const { sockets, store, connect } = fixture()
    sockets[0]?.sendFromServer(frame())
    const confirmed = store.get()
    for (let n = 0; n < 30; n++) {
      vi.advanceTimersByTime(2000)
      sockets[0]?.sendFromServer(heartbeat())
    }
    expect(store.get()).toBe(confirmed)
    expect(store.get().state?.scheduler.playing).toBe(false)
    expect(store.get().connection).toBe('live')
    sockets[0]?.sendFromServer({ ...frame(2), history_cursor: 1, records: [event(1)] })
    expect(store.get().records.event.map(row => row.id)).toEqual([1])
    expect(connect).toHaveBeenCalledOnce()
    store.stop()
  })
  it('expires a silent live connection and recovers history only after the replacement snapshot', async () => {
    vi.useFakeTimers()
    const { sockets, store, history } = fixture(vi.fn().mockImplementation(async kind => ({
      items: kind === 'event' ? [event(2, 'g2')] : [], next_after: null,
    })))
    sockets[0]?.sendFromServer(frame())
    sockets[0]?.sendFromServer({ ...frame(2, 'g1', 5), history_cursor: 1, records: [event(1)] })
    const lastConfirmed = store.get()
    const late = sockets[0]?.onmessage
    vi.advanceTimersByTime(heartbeatDeadlineMs)
    expect(store.get()).toMatchObject({ connection: 'stale', receivedAt: lastConfirmed.receivedAt, state: lastConfirmed.state })
    expect(sockets[0]?.close).toHaveBeenCalledOnce()
    expect(history).not.toHaveBeenCalled()
    vi.advanceTimersByTime(retryDelay(0))
    sockets[1]?.onopen?.()
    expect(store.get().connection).toBe('resynchronizing')
    late?.({ data: JSON.stringify(heartbeat(2)) })
    late?.({ data: JSON.stringify(frame(3, 'g1', 6)) })
    expect(store.get().state?.simulation_time).toBe(5)
    sockets[1]?.sendFromServer({ ...frame(1, 'g2'), history_cursor: 2 })
    expect(store.get().connection).toBe('live')
    expect(store.get().state?.generation).toBe('g2')
    expect(store.get().state?.simulation_time).toBe(0)
    expect(history).toHaveBeenCalledWith('event', { after: 1, limit: 200, generation: undefined }, expect.any(AbortSignal))
    await vi.advanceTimersByTimeAsync(0)
    expect(store.get().records.event.map(row => row.id)).toEqual([1, 2])
    store.stop()
    expect(vi.getTimerCount()).toBe(0)
  })
  it('uses valid data frames for liveness and rejects a heartbeat claiming a missing update', () => {
    vi.useFakeTimers()
    const { sockets, store } = fixture()
    sockets[0]?.sendFromServer(frame())
    vi.advanceTimersByTime(6000)
    sockets[0]?.sendFromServer(frame(2, 'g1', 10))
    vi.advanceTimersByTime(6000)
    expect(store.get().state?.simulation_time).toBe(10)
    expect(store.get().connection).toBe('live')
    sockets[0]?.sendFromServer(heartbeat(3))
    expect(store.get().connection).toBe('stale')
    expect(store.get().state?.simulation_time).toBe(10)
    store.stop()
  })
  it('rejects a late heartbeat when the watchdog callback is delayed', () => {
    vi.useFakeTimers()
    const { sockets, store } = fixture()
    const clock = vi.spyOn(performance, 'now').mockReturnValue(0)
    try {
      sockets[0]?.sendFromServer(frame())
      clock.mockReturnValue(heartbeatDeadlineMs + 1)
      sockets[0]?.sendFromServer(heartbeat())
      expect(store.get().connection).toBe('stale')
    } finally {
      clock.mockRestore()
      store.stop()
    }
  })
  it('requires a snapshot first and rejects a server that declines the subprotocol', () => {
    vi.useFakeTimers()
    const { sockets, store, connect } = fixture()
    sockets[0]!.protocol = ''
    sockets[0]?.onopen?.()
    expect(store.get().connection).toBe('incompatible')
    vi.advanceTimersByTime(10_000)
    expect(connect).toHaveBeenCalledOnce()
    store.retry()
    sockets[1]?.onopen?.()
    sockets[1]?.sendFromServer(heartbeat())
    expect(store.get().connection).toBe('stale')
    expect(store.get().state).toBeNull()
    store.stop()
  })
  it('discards old-run history arriving after a replacement server snapshot', async () => {
    vi.useFakeTimers()
    let release: (page: { items: HistoryRecord[]; next_after: null }) => void = () => {}
    const held = new Promise<{ items: HistoryRecord[]; next_after: null }>(resolve => { release = resolve })
    const history = vi.fn().mockImplementation((kind: string) =>
      kind === 'event' ? held : Promise.resolve({ items: [], next_after: null }))
    const { sockets, store } = fixture(history)
    sockets[0]?.sendFromServer({ ...frame(), history_cursor: 5 })
    expect(store.get().recovery).toBe('recovering')
    const oldSignal = history.mock.calls.find(([kind]) => kind === 'event')?.[2] as AbortSignal
    sockets[0]?.onclose?.()
    vi.advanceTimersByTime(retryDelay(0))
    const next = frame()
    sockets[1]?.sendFromServer({ ...next, state: { ...next.state, run_id: 'runB' } })
    expect(oldSignal.aborted).toBe(true)
    release({ items: [event(5)], next_after: null })
    await vi.advanceTimersByTimeAsync(0)
    expect(store.get().state?.run_id).toBe('runB')
    expect(store.get().records.event).toEqual([])
    expect(store.get().recovery).toBe('idle')
    store.stop()
  })
  it('backs off when a new peer never delivers a first snapshot', () => {
    vi.useFakeTimers()
    const { sockets, store, connect } = fixture()
    sockets[0]?.onopen?.()
    vi.advanceTimersByTime(4999)
    expect(store.get().connection).toBe('connecting')
    vi.advanceTimersByTime(1)
    expect(store.get().connection).toBe('disconnected')
    expect(store.get().state).toBeNull()
    vi.advanceTimersByTime(retryDelay(0))
    expect(connect).toHaveBeenCalledTimes(2)
    expect(store.get().connection).toBe('reconnecting')
    sockets[1]?.sendFromServer(frame())
    expect(store.get().connection).toBe('live')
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
