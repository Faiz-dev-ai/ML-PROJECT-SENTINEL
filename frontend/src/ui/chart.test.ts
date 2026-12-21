import { expect, it } from 'vitest'
import { plotScales } from './chart'

it('keeps scales finite for the largest numeric readings allowed by the wire schema', () => {
  const scale = plotScales(0, Number.MAX_VALUE, 300, Number.MAX_VALUE)
  expect(scale.high).toBe(Number.MAX_VALUE)
  expect(scale.positionY(Number.MAX_VALUE)).toBe(1)
  expect(scale.positionX(Number.MAX_VALUE)).toBe(1)
  expect(scale.positionY(300)).toBe(0)
})

it('positions a single real timestamp without inventing an interval', () => {
  const scale = plotScales(1500, 1500, 0, 0)
  expect(scale.positionX(1500)).toBe(.5)
  expect(scale.positionY(0)).toBe(0)
})
