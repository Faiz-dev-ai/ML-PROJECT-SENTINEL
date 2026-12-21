import { useId, useLayoutEffect, useRef, type ReactNode } from 'react'
import { Activity, AlertCircle, ArrowUpRight, CircleDashed, X } from 'lucide-react'
import { title, value } from './format'

export function Badge({ label, tone = 'neutral' }: { label: string; tone?: string }) {
  return <span className={'badge ' + tone}><span aria-hidden="true" />{label}</span>
}
export function Lifecycle({ status }: { status: string }) {
  const tone = { RUNNING: 'ok', OFFLINE: 'neutral', STOPPING: 'warn', FAILED: 'danger', MAINTENANCE: 'info' }[status]
  return <Badge label={title(status)} tone={tone} />
}
export function Heading({ area, name, description, actions }: { area: string; name: string; description?: string; actions?: ReactNode }) {
  return <header className="page-heading">
    <div><p className="eyebrow">{area}</p><h1>{name}</h1>{description && <p className="description">{description}</p>}</div>
    {actions && <div className="actions heading-actions">{actions}</div>}
  </header>
}
export function Panel({ title: name, meta, children, className = '' }: { title: string; meta?: ReactNode; children: ReactNode; className?: string }) {
  const id = useId()
  return <section className={'panel ' + className} aria-labelledby={id}><header className="panel-heading"><h2 id={id}>{name}</h2>{meta}</header>{children}</section>
}
export function Empty({ children, error = false }: { children: ReactNode; error?: boolean }) {
  return <div className={'empty ' + (error ? 'error' : '')} role={error ? 'alert' : undefined}>
    {error ? <AlertCircle aria-hidden="true" size={18} /> : <CircleDashed aria-hidden="true" size={18} />}{children}
  </div>
}
export function Readout({ label, data, unit }: { label: string; data: number | null; unit: string }) {
  return <div className="readout"><dt>{label}</dt><dd>{value(data)}{data === null ? <span> unavailable</span> : <span> {unit}</span>}</dd></div>
}
export function Confirm({ heading, detail, action, onCancel, onConfirm }: {
  heading: string; detail: ReactNode; action: string; onCancel: () => void; onConfirm: () => void
}) {
  const ref = useRef<HTMLDialogElement>(null)
  const cancel = useRef<HTMLButtonElement>(null)
  useLayoutEffect(() => {
    const dialog = ref.current
    const previous = document.activeElement
    dialog?.showModal()
    cancel.current?.focus()
    return () => { dialog?.close(); if (previous instanceof HTMLElement) previous.focus() }
  }, [])
  return <dialog ref={ref} aria-labelledby="confirm-title" onCancel={e => { e.preventDefault(); onCancel() }}>
    <header><h2 id="confirm-title">{heading}</h2><button className="icon-button" aria-label="Close confirmation" onClick={onCancel}><X size={18} /></button></header>
    <div className="description">{detail}</div>
    <div className="actions"><button ref={cancel} onClick={onCancel}>Cancel</button><button className="danger-button" onClick={onConfirm}>{action}</button></div>
  </dialog>
}
export function ObservabilityLabel({ children }: { children: ReactNode }) {
  return <span className="caption chart-source"><Activity size={14} aria-hidden="true" />{children}</span>
}
export const ExternalArrow = () => <ArrowUpRight size={15} aria-hidden="true" />
