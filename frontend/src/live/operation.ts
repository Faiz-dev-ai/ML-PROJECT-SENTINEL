import { useState, useSyncExternalStore } from 'react'
import { liveStore, useLive } from './store'
import { message } from '../ui/format'

let busy = false
const observers = new Set<() => void>()
function changeBusy(next: boolean) {
  busy = next
  observers.forEach(observer => observer())
}
const subscribe = (listener: () => void) => {
  observers.add(listener)
  return () => { observers.delete(listener) }
}
const getBusy = () => busy

export function useOperationPending() { return useSyncExternalStore(subscribe, getBusy) }

export function useOperation() {
  const active = useOperationPending()
  const connection = useLive(s => s.connection)
  const activeGeneration = useLive(s => s.state?.generation)
  const [feedback, setFeedback] = useState<{ error: boolean; text: string; generation?: string } | null>(null)
  async function run(action: () => Promise<unknown>, text: string, generation: string, resets = false) {
    if (busy) return
    const now = liveStore.get()
    if (now.connection !== 'live' || now.state?.generation !== generation) {
      setFeedback({ error: true, text: 'The live context changed. Review the current state and try again.', generation: now.state?.generation })
      return
    }
    changeBusy(true)
    setFeedback(null)
    try {
      await action()
      const current = liveStore.get()
      if (current.connection !== 'live' || (!resets && current.state?.generation !== generation)) return
      setFeedback({ error: false, text, generation: current.state?.generation })
    } catch (error) {
      if (liveStore.get().state?.generation === generation) setFeedback({ error: true, text: message(error), generation })
    } finally { changeBusy(false) }
  }
  return { disabled: active || connection !== 'live', busy: active,
    feedback: feedback?.generation === activeGeneration ? feedback : null, run }
}
