import { expect, it } from 'vitest'
import { parseSeedInputs } from './setup'

it('preserves unsigned 64-bit seed precision and distinguishes generated seeds', () => {
  expect(parseSeedInputs('')).toBeUndefined()
  expect(parseSeedInputs('7, 18446744073709551615')).toEqual(['7', '18446744073709551615'])
})

it('rejects malformed, repeated and overflowing seeds before submission', () => {
  for (const value of ['01', '-3', '4,,5', '18446744073709551616', '1e6', '7, 7']) {
    expect(() => parseSeedInputs(value)).toThrow()
  }
})
