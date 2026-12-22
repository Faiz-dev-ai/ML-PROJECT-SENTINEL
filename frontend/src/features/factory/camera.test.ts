import { Box3, Vector3 } from 'three'
import { expect, it } from 'vitest'
import { cameraCeiling, cameraEase, cameraObstacles, cameraPathBlocked, cameraPreset, cameraTransition, placeMachines } from './bindings'

it('uses eased endpoints and keeps the elevated path within the hall', () => {
  const from = new Vector3(-6, 3, 10)
  const to = new Vector3(8, 2.4, -20)
  expect(cameraEase(-1)).toBe(0)
  expect(cameraEase(2)).toBe(1)
  expect(cameraTransition(from, to, 0, true).toArray()).toEqual(from.toArray())
  expect(cameraTransition(from, to, 1, true).distanceTo(to)).toBeLessThan(1e-10)
  const halfway = cameraTransition(from, to, .5, true)
  expect(halfway.y).toBeGreaterThan(4)
  expect(halfway.y).toBeLessThan(cameraCeiling)
  expect(cameraTransition(halfway, from, 0, true).toArray()).toEqual(halfway.toArray())
})

it('keeps inspection endpoints clear for populations 1–20 and checks full-factory flights', () => {
  const slots = placeMachines(Array.from({ length: 20 }, (_, i) => ({ machine_id: 'bay-' + String(i).padStart(2, '0') })))
  // Conservative bounds of the checked-in Stage A GLB.
  const bounds = new Box3(new Vector3(-1.88, 0, -1.35), new Vector3(1.88, 3.68, 1.75))
  const obstacles = cameraObstacles(slots, bounds)
  // The former rear-row exterior eye landed in the preceding row's adjacent cabinet.
  const oldEye = new Vector3(...slots[6]!.position).add(new Vector3(3.48, 2.69, 5.3))
  expect(cameraPathBlocked(oldEye, oldEye, obstacles)).toBe(true)
  for (let count = 1; count <= slots.length; count++) {
    const roster = slots.slice(0, count)
    const cabinets = cameraObstacles(roster, bounds)
    for (const aspect of [.67, 1.1, 1.55]) for (const view of ['wide', 'overview', 'exterior', 'mechanical', 'spindle'] as const) {
      const eyes = roster.map(({ id }) => new Vector3(...cameraPreset(view, roster, aspect, id).eye))
      for (const [index, eye] of eyes.entries()) {
        expect(cameraPathBlocked(eye, eye, cabinets), view + ' ' + index + '/' + count).toBe(false)
        if (count !== slots.length) continue
        const next = eyes[eyes.length - index - 1]!
        const raised = eye.distanceTo(next) > 6 || cameraPathBlocked(eye, next, obstacles)
        let previous = eye
        for (let tick = 1; tick <= 50; tick++) {
          const sample = cameraTransition(eye, next, tick / 50, raised)
          expect(cameraPathBlocked(previous, sample, obstacles)).toBe(false)
          expect(sample.y).toBeLessThanOrEqual(cameraCeiling)
          previous = sample
        }
      }
    }
  }
})
