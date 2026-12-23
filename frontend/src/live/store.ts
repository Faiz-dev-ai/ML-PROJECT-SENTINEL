import { useSyncExternalStore } from 'react'
import { api, streamUrl } from '../api/client'
import { heartbeatSubprotocol, streamFrame, streamHeartbeat, type HistoryRecord, type LiveState, type RecordKind, type StreamFrame } from '../api/contracts'

export const kinds = ['telemetry', 'prediction', 'intervention', 'event'] as const
export const recordLimit = 400
const maxRecoveryPages = 4
const initialHistoryWindow = 800
const initialSnapshotTimeoutMs = 5000
export const heartbeatDeadlineMs = 7000
export type Connection = 'connecting' | 'live' | 'stale' | 'reconnecting' | 'disconnected' | 'resynchronizing' | 'incompatible'
type RecordSets = Record<RecordKind, readonly HistoryRecord[]>
interface Snapshot {
  connection: Connection
  detail: string
  recovery: 'idle' | 'recovering' | 'limited'
  receivedAt: number | null
  state: LiveState | null
  records: RecordSets
}
const emptyRecords = (): RecordSets => ({ telemetry: [], prediction: [], intervention: [], event: [] })
export const retryDelay = (attempt: number) => Math.min(8000, 400 * 2 ** Math.min(attempt, 5))

export function mergeRecords(previous: readonly HistoryRecord[], next: readonly HistoryRecord[], limit: number) {
  const items = new Map(previous.map(record => [record.id, record]))
  for (const row of next) if (!items.has(row.id)) items.set(row.id, row)
  return [...items.values()].sort((a, b) => a.id - b.id).slice(-limit)
}

export function acceptsFrame(frame: StreamFrame, previous?: StreamFrame) {
  if (!previous) return frame.type === 'snapshot' && frame.sequence === 1
  return frame.type !== 'snapshot' && frame.sequence === previous.sequence + 1 &&
    frame.state.run_id === previous.state.run_id && frame.history_cursor >= previous.history_cursor &&
    (frame.state.generation !== previous.state.generation || frame.state.simulation_time >= previous.state.simulation_time) &&
    frame.records.every(row => row.id > previous.history_cursor) &&
    (frame.type === 'resync' || (frame.records.at(-1)?.id ?? previous.history_cursor) === frame.history_cursor)
}

function movesBackward(frame: StreamFrame, previous: StreamFrame) {
  return frame.state.run_id === previous.state.run_id && (frame.history_cursor < previous.history_cursor ||
    (frame.state.generation === previous.state.generation && frame.state.simulation_time < previous.state.simulation_time))
}

const preserve = <T,>(old: T, next: T): T => JSON.stringify(old) === JSON.stringify(next) ? old : next
function reconcile(old: LiveState | null, next: LiveState): LiveState {
  if (!old || old.run_id !== next.run_id || old.generation !== next.generation) return next
  const indexed = new Map(old.machines.map(m => [m.machine_id, m]))
  const machines = next.machines.map(m => preserve(indexed.get(m.machine_id) ?? m, m))
  return { ...next, scheduler: preserve(old.scheduler, next.scheduler), intelligence: preserve(old.intelligence, next.intelligence),
    machines: machines.length === old.machines.length && machines.every((m, i) => m === old.machines[i]) ? old.machines : machines }
}

interface Recovery { run: string; after: number; head: number; generation?: string }

function joinRecovery(a: Recovery | undefined, b: Recovery): Recovery {
  if (!a || a.run !== b.run) return b
  return { run: b.run, after: Math.min(a.after, b.after), head: Math.max(a.head, b.head),
    generation: a.generation === b.generation ? b.generation : undefined }
}
export function createLiveStore({
  connect = () => new WebSocket(streamUrl(), heartbeatSubprotocol), history = api.history,
}: { connect?: () => WebSocket; history?: typeof api.history } = {}) {
  const listeners = new Set<() => void>()
  let snapshot: Snapshot = { state: null, connection: 'connecting', detail: '', recovery: 'idle', receivedAt: null, records: emptyRecords() }
  let socket: WebSocket | undefined
  let keepRunning = false
  let timer: ReturnType<typeof setTimeout> | undefined
  let initial: ReturnType<typeof setTimeout> | undefined
  let watchdog: ReturnType<typeof setTimeout> | undefined
  let deadline: number | undefined
  let attempt = 0
  let last: StreamFrame | undefined
  let recovery: AbortController | undefined
  let queued: Recovery | undefined
  let incomplete: Recovery | undefined
  let recoveryPlan: Recovery | undefined

  function publish(update: Partial<Snapshot>) {
    snapshot = { ...snapshot, ...update }
    listeners.forEach(listener => listener())
  }
  function recordSets(rows: readonly HistoryRecord[], base = snapshot.records) {
    const records = { ...base }
    for (const kind of kinds) {
      const batch = rows.filter(row => row.kind === kind)
      if (batch.length) records[kind] = mergeRecords(records[kind], batch, recordLimit)
    }
    return records
  }
  function recover(plan: Recovery) {
    if (recovery) {
      if (plan.head > plan.after) queued = joinRecovery(queued, plan)
      return
    }
    plan = joinRecovery(incomplete, plan)
    if (plan.head <= plan.after) return
    incomplete = undefined
    const controller = new AbortController()
    recovery = controller
    recoveryPlan = plan
    publish({ recovery: 'recovering' })
    void Promise.allSettled(kinds.map(async kind => {
      let after = plan.after
      for (let n = 0; n < maxRecoveryPages; n++) {
        const page = await history(kind, { after, limit: 200, generation: plan.generation }, controller.signal)
        if (controller.signal.aborted || snapshot.state?.run_id !== plan.run) return false
        const records = page.items.filter(row => row.id <= plan.head)
        if (records.length) publish({ records: recordSets(records) })
        if (page.next_after === null || page.next_after >= plan.head) return false
        after = page.next_after
      }
      return true
    })).then(results => {
      if (recovery !== controller) return
      recovery = undefined
      recoveryPlan = undefined
      const limited = results.some(r => r.status === 'rejected' || r.value)
      if (limited) incomplete = plan
      publish({ recovery: limited ? 'limited' : 'idle' })
      if (queued) {
        const next = queued
        queued = undefined
        recover(next)
      }
    })
  }
  function disposeSocket() {
    clearTimeout(initial)
    clearTimeout(watchdog)
    deadline = undefined
    const previous = socket
    socket = undefined
    if (previous) {
      previous.onopen = previous.onmessage = previous.onclose = previous.onerror = null
      previous.close()
    }
  }
  function reconnect(connection: 'stale' | 'disconnected', detail: string) {
    disposeSocket()
    if (!keepRunning) return
    clearTimeout(timer)
    timer = setTimeout(() => open(true), retryDelay(attempt++))
    publish({ connection, detail })
  }
  function checkDeadline() {
    if (deadline === undefined || performance.now() < deadline) return true
    reconnect('stale', 'Application contact timed out. Retrieving a fresh snapshot.')
    return false
  }
  function refreshDeadline(current: WebSocket) {
    clearTimeout(watchdog)
    deadline = performance.now() + heartbeatDeadlineMs
    const check = () => {
      if (socket !== current || deadline === undefined || !checkDeadline()) return
      // setTimeout can fire early relative to the monotonic deadline.
      watchdog = setTimeout(check, deadline - performance.now())
    }
    watchdog = setTimeout(check, heartbeatDeadlineMs)
  }
  function incompatible(detail: string) {
    disposeSocket()
    publish({ connection: 'incompatible', detail })
  }
  function open(retrying = false) {
    if (!keepRunning || socket) return
    if (retrying) publish({ connection: 'reconnecting', detail: 'Reconnecting to the backend.' })
    let current: WebSocket
    try { current = connect() } catch { reconnect('disconnected', 'Stream could not connect.'); return }
    socket = current
    let previous: StreamFrame | undefined
    initial = setTimeout(() => {
      if (socket === current) reconnect('disconnected', 'No initial snapshot received. Retrying.')
    }, initialSnapshotTimeoutMs)
    current.onopen = () => {
      if (socket !== current) return
      if (current.protocol !== heartbeatSubprotocol) {
        incompatible('The backend did not negotiate heartbeat support. Check the backend, then reconnect.')
      } else if (last) {
        publish({ connection: 'resynchronizing', detail: 'Waiting for an authoritative snapshot.' })
      }
    }
    current.onclose = () => { if (socket === current) reconnect('disconnected', 'Connection interrupted. Retrying.') }
    current.onerror = () => { if (socket === current) reconnect('disconnected', 'Stream unavailable. Retrying.') }
    current.onmessage = event => {
      if (socket !== current || !checkDeadline()) return
      let raw: unknown
      try { raw = JSON.parse(event.data as string) }
      catch { reconnect('stale', 'Malformed stream message. Retrying.'); return }
      if (raw && typeof raw === 'object' && 'schema_version' in raw && raw.schema_version !== '1.0.0') {
        incompatible('Unsupported stream version. Check the backend, then reconnect.')
        return
      }
      if (raw && typeof raw === 'object' && 'type' in raw && raw.type === 'heartbeat') {
        const heartbeat = streamHeartbeat.safeParse(raw)
        if (!heartbeat.success || !previous || heartbeat.data.sequence !== previous.sequence) {
          reconnect('stale', 'Heartbeat does not match the last snapshot. Retrieving a fresh snapshot.')
          return
        }
        refreshDeadline(current)
        return
      }
      const parsed = streamFrame.safeParse(raw)
      if (!parsed.success || !acceptsFrame(parsed.data, previous) || (!previous && last && movesBackward(parsed.data, last))) {
        reconnect('stale', 'Invalid or out-of-order stream data. Retrieving a fresh snapshot.')
        return
      }
      clearTimeout(initial)
      refreshDeadline(current)
      attempt = 0
      const frame = parsed.data
      const old = last
      const newRun = old?.state.run_id !== frame.state.run_id
      if (newRun) { recovery?.abort(); recovery = undefined; recoveryPlan = undefined; queued = undefined; incomplete = undefined }
      const records = recordSets(frame.records, newRun ? emptyRecords() : snapshot.records)
      const needsRecovery = frame.type === 'resync' || !previous
      previous = last = frame
      publish({ state: reconcile(snapshot.state, frame.state), records, connection: 'live', detail: '', receivedAt: Date.now(),
        ...(newRun ? { recovery: 'idle' } : {}) })
      if (needsRecovery) {
        const after = newRun ? Math.max(0, frame.history_cursor - initialHistoryWindow) : old?.history_cursor ?? 0
        const earlier = !recovery && queued?.run === frame.state.run_id ? queued : undefined
        if (earlier) queued = undefined
        recover(joinRecovery(earlier, { run: frame.state.run_id, after,
          head: frame.history_cursor, ...(newRun ? { generation: frame.state.generation } : {}) }))
      }
    }
  }
  return {
    get: () => snapshot,
    getForControl() {
      checkDeadline()
      return snapshot
    },
    subscribe(listener: () => void) { listeners.add(listener); return () => { listeners.delete(listener) } },
    start() {
      if (keepRunning) return
      keepRunning = true
      open(Boolean(last))
    },
    stop() {
      keepRunning = false
      clearTimeout(timer)
      disposeSocket()
      recovery?.abort()
      recovery = undefined
      if (recoveryPlan) queued = joinRecovery(queued, recoveryPlan)
      recoveryPlan = undefined
    },
    retry() {
      clearTimeout(timer)
      disposeSocket()
      attempt = 0
      open(true)
    },
    retryHistory() {
      if (snapshot.connection === 'live' && !recovery && incomplete) recover(incomplete)
    },
  }
}

export const liveStore = createLiveStore()
export function useLive<T>(select: (snapshot: Snapshot) => T) {
  return useSyncExternalStore(liveStore.subscribe, () => select(liveStore.get()))
}
