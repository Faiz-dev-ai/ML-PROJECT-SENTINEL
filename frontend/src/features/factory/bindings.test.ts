import { BoxGeometry, Group, Mesh, MeshStandardMaterial } from 'three'
import { expect, it, vi } from 'vitest'
import { advanceSpindle, machineSelection, visualAngularLimit, visualSpindleRate, cameraCeiling, cameraPreset, cameraWallFraction, minimumPolarAngle, placeMachines, spindleRadiansPerSecond } from './bindings'
import { disposeModel } from './assets'

it('maps discovery order to stable unique bays without a hardcoded population', () => {
  const ids = Array.from({ length: 20 }, (_, i) => ({ machine_id: 'machine_' + String(i).padStart(3, '0') }))
  const expected = placeMachines(ids)
  expect(placeMachines([...ids].reverse())).toEqual(expected)
  expect(placeMachines([...ids, ids[0]!])).toEqual(expected)
  expect(new Set(expected.map(m => m.position.join(','))).size).toBe(ids.length)
  expect(expected.at(-1)?.id).toBe('machine_019')
})

it('leaves bays empty when discovery is missing and keeps a valid camera', () => {
  expect(placeMachines([])).toEqual([])
  const wide = cameraPreset('wide', [], .7)
  expect(wide.eye[1]).toBeGreaterThan(0)
  expect(wide.fov).toBeGreaterThan(0)
})

it('keeps wide and operational cameras inside the hall even for a full roster', () => {
  const populated = placeMachines(Array.from({ length: 20 }, (_, i) => ({ machine_id: 'machine-' + i })))
  for (const aspect of [.65, 1.6]) for (const view of ['wide', 'overview', 'exterior', 'mechanical', 'spindle'] as const) {
    const preset = cameraPreset(view, populated, aspect)
    const top = preset.target[1] + preset.max * Math.cos(minimumPolarAngle(preset.target[1], preset.max))
    expect(preset.eye[1]).toBeLessThan(cameraCeiling)
    expect(top).toBeLessThanOrEqual(cameraCeiling + .0001)
  }
})

it('pulls an extreme orbit back to the side or rear walls without clipping the open approach', () => {
  expect(cameraWallFraction(4, 22, 0, 0, -14)).toBe(1)
  expect(cameraWallFraction(-26, 12, 0, 0, -14)).toBe(.5)
  expect(cameraWallFraction(22, -30, 0, 0, -14)).toBeCloseTo(13.35 / 30)
})

it('derives only the backend actual speed and stills stale, paused, offline and reduced-motion states', () => {
  const running = { lifecycle: 'RUNNING', actual_rpm: 120, commanded_rpm: 3000 } as const
  expect(spindleRadiansPerSecond(running, 'live', true, false)).toBe(4 * Math.PI)
  expect(spindleRadiansPerSecond({ ...running, lifecycle: 'STOPPING' }, 'live', true, false)).toBe(4 * Math.PI)
  expect(spindleRadiansPerSecond(running, 'stale', true, false)).toBe(0)
  expect(spindleRadiansPerSecond(running, 'live', false, false)).toBe(0)
  expect(spindleRadiansPerSecond(running, 'live', true, true)).toBe(0)
  expect(spindleRadiansPerSecond({ ...running, lifecycle: 'OFFLINE' }, 'live', true, false)).toBe(0)
  expect(spindleRadiansPerSecond(undefined, 'live', true, false)).toBe(0)
})

it('disposes shared model resources once after the asset owner releases them', () => {
  const geometry = new BoxGeometry()
  const material = new MeshStandardMaterial()
  const g = vi.spyOn(geometry, 'dispose')
  const m = vi.spyOn(material, 'dispose')
  const assembly = new Group()
  assembly.add(new Mesh(geometry, material), new Mesh(geometry, material))
  disposeModel(assembly)
  expect(g).toHaveBeenCalledOnce()
  expect(m).toHaveBeenCalledOnce()
})

it('scales low RPM by playback speed and preserves speed ordering under compression', () => {
  const state = { lifecycle: 'RUNNING', actual_rpm: 15 } as const
  expect(visualSpindleRate(state, 'live', true, false, 2)).toBe(Math.PI)
  const fast = visualSpindleRate({ ...state, actual_rpm: 1500 }, 'live', true, false, 1)
  const faster = visualSpindleRate({ ...state, actual_rpm: 2200 }, 'live', true, false, 1)
  expect(faster).toBeGreaterThan(fast)
  expect(faster).toBeLessThan(visualAngularLimit)
  for (const lifecycle of ['FAILED', 'MAINTENANCE'] as const) {
    expect(visualSpindleRate({ ...state, lifecycle }, 'live', true, false, 1)).toBe(0)
  }
  expect(advanceSpindle(1.5, 0, 3)).toBe(1.5)
  expect(advanceSpindle(0, Math.PI, .016)).toBeCloseTo(Math.PI * .016)
  expect(advanceSpindle(0, Math.PI, 3)).toBeCloseTo(Math.PI * .05)
})

it('focuses the requested bay and invalidates a removed machine selection', () => {
  const slots = placeMachines([{ machine_id: 'a' }, { machine_id: 'b' }, { machine_id: 'c' }])
  expect(cameraPreset('mechanical', slots, 1.5, 'c').target[2]).toBeCloseTo(-6.69)
  expect(machineSelection('c', slots)).toBe('c')
  expect(machineSelection('c', slots.slice(0, 2))).toBeNull()
})
