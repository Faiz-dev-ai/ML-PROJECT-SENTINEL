const formatter = new Intl.NumberFormat('en', { maximumFractionDigits: 2 })
export const value = (n: number | null | undefined) => n == null ? '—' : formatter.format(n)
export const seconds = (n: number | undefined) => n === undefined ? '—' : value(n) + ' s'
export function clock(n: number | undefined) {
  if (n === undefined) return '—'
  const whole = Math.floor(n)
  return [Math.floor(whole / 3600), Math.floor(whole / 60) % 60, whole % 60]
    .map(part => String(part).padStart(2, '0')).join(':')
}
export const title = (word: string) => word.toLowerCase().replaceAll('_', ' ').replace(/^./, x => x.toUpperCase())
export const machineLabel = (id: string) => title(id)
export const provenanceLabel = (source: string) => source === 'test_fixture' ? 'Test fixture' : 'External service'
export const message = (error: unknown) => error instanceof Error ? error.message : 'The request failed.'
export function numeric(text: FormDataEntryValue | null) {
  return typeof text === 'string' && text.trim() !== '' ? Number(text) : NaN
}
