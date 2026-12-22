import { Box3, MathUtils, Ray, Vector3 } from 'three'
import type { Machine } from '../../api/contracts'
import type { Connection } from '../../live/store'

export type Position = readonly [number, number, number]
export type InspectionView = 'wide' | 'overview' | 'exterior' | 'mechanical' | 'spindle'
export const cameraCeiling = 6.30

export function hallRear(positions: readonly Position[]) {
  return Math.min(-14, ...positions.map(slot => slot[2] - 9))
}

export function cameraWallFraction(eyeX: number, eyeZ: number, targetX: number, targetZ: number, rear: number) {
  const x = eyeX < -13 ? (-13 - targetX) / (eyeX - targetX)
    : eyeX > 13 ? (13 - targetX) / (eyeX - targetX) : 1
  const z = eyeZ < rear + .65 ? (rear + .65 - targetZ) / (eyeZ - targetZ) : 1
  return Math.min(x, z)
}

export function minimumPolarAngle(targetY: number, radius: number) {
  return Math.max(.32, Math.acos(Math.min(1, (cameraCeiling - targetY) / radius)))
}

export function placeMachines(roster: readonly Pick<Machine, 'machine_id'>[]) {
  return [...new Set(roster.map(m => m.machine_id))].sort().map((id, index) => {
    if (index < 2) return { id, position: [(index - .5) * 5.25, 0, .3 - index * 2.6] as Position }
    const row = Math.floor((index - 2) / 4)
    const column = (index - 2) % 4
    return { id, position: [(column - 1.5) * 5.25, 0, -7 - row * 5.7] as Position }
  })
}

export function spindleRadiansPerSecond(machine: Pick<Machine, 'lifecycle' | 'actual_rpm'> | undefined,
  connection: Connection, playing: boolean, reducedMotion: boolean) {
  if (connection !== 'live' || !playing || reducedMotion || !machine ||
    (machine.lifecycle !== 'RUNNING' && machine.lifecycle !== 'STOPPING') ||
    !Number.isFinite(machine.actual_rpm) || machine.actual_rpm <= 0) return 0
  return machine.actual_rpm / 60 * (2 * Math.PI)
}

export function cameraPreset(view: InspectionView, slots: ReturnType<typeof placeMachines>, aspect: number, selected?: string) {
  const focus = slots.find(slot => slot.id === selected)?.position ?? slots[0]?.position ?? [0, 0, 0]
  const compact = aspect < 1.15
  const portrait = aspect < .8
  const depth = slots.length > 2 ? Math.abs(slots.at(-1)?.position[2] ?? 0) : 0
  const add = (x: number, y: number, z: number): Position => [focus[0] + x, y, focus[2] + z]
  switch (view) {
    case 'wide': return { eye: [compact ? 4.6 : -5.7, compact ? 4.8 : 3.7, portrait ? 17.8 : compact ? 14.7 : 10.7] as Position,
      target: [0, 1.58, -.7] as Position, fov: portrait ? 47 : 43, min: 7.5, max: 23 }
    case 'overview': return { eye: [compact ? 3.2 : 6.5, 6.05, (portrait ? 18 : 11.5) + depth * .27] as Position,
      target: [0, .95, -Math.max(1.2, depth * .43)] as Position, fov: compact ? 49 : 45, min: 8, max: 44 }
    case 'exterior': return { eye: focus[2] < -5
      ? add(2.34, 2.69, 3.78)
      : add(compact ? 2.32 : 3.48, 2.69, compact ? 6.5 : 5.3),
      target: add(.06, 1.74, .05), fov: focus[2] < -5 ? (portrait ? 69 : compact ? 56 : 50) : 41, min: 3.7, max: 11 }
    case 'mechanical': return { eye: add(.84, 2.44, focus[2] < -5 ? 3.05 : 4.25), target: add(-.17, 1.43, .31), fov: 41, min: 2.65, max: 6.5 }
    case 'spindle': return { eye: add(.48, 2.04, 3.00), target: add(-.24, 1.77, .24), fov: 37, min: 1.85, max: 5.5 }
  }
}

export function isDetail(view: InspectionView) { return view !== 'wide' && view !== 'overview' }

// Preserve low rates. Compress fast rates monotonically to avoid severe temporal aliasing.
export const visualAngularLimit = 2.5 * 2 * Math.PI
export function visualSpindleRate(machine: Pick<Machine, 'lifecycle' | 'actual_rpm'> | undefined,
  connection: Connection, playing: boolean, reducedMotion: boolean, playbackSpeed: number) {
  const rate = spindleRadiansPerSecond(machine, connection, playing, reducedMotion) * playbackSpeed
  const onset = 2 * Math.PI
  const span = visualAngularLimit - onset
  const excess = Math.max(0, rate - onset)
  return Math.min(rate, onset) + span * (excess / (span + excess))
}

export function advanceSpindle(angle: number, rate: number, elapsedSeconds: number) {
  // An idle demand loop or a hidden tab may return with a large frame delta.
  return (angle + rate * Math.min(.05, Math.max(0, elapsedSeconds))) % (2 * Math.PI)
}

export function machineSelection(selected: string | null, slots: ReturnType<typeof placeMachines>) {
  return slots.some(slot => slot.id === selected) ? selected : null
}

export function cameraEase(progress: number) {
  const t = MathUtils.clamp(progress, 0, 1)
  return t * t * (3 - 2 * t)
}

export function cameraObstacles(slots: ReturnType<typeof placeMachines>, envelope: Box3) {
  // Allow for the camera near plane as well as the cabinet surface.
  return slots.map(({ position }) => envelope.clone().expandByScalar(.16).translate(new Vector3(...position)))
}

export function cameraPathBlocked(from: Vector3, to: Vector3, obstacles: readonly Box3[]) {
  const direction = to.clone().sub(from)
  const distance = direction.length()
  if (distance === 0) return obstacles.some(box => box.containsPoint(to))
  const ray = new Ray(from, direction.divideScalar(distance))
  const hit = new Vector3()
  return obstacles.some(box => box.containsPoint(from) ||
    (ray.intersectBox(box, hit) !== null && hit.distanceToSquared(from) <= distance * distance))
}

export function cameraTransition(from: Vector3, to: Vector3, progress: number, raised: boolean) {
  const t = cameraEase(progress)
  if (!raised) return from.clone().lerp(to, t)
  // A vertical lift and descent keep the view out of the enclosures on long or blocked moves.
  const aisleClearance = 4.35
  if (t < .25) {
    const eye = from.clone()
    eye.y = MathUtils.lerp(from.y, Math.max(aisleClearance, from.y), cameraEase(t / .25))
    return eye
  }
  if (t > .75) {
    const eye = to.clone()
    eye.y = MathUtils.lerp(Math.max(aisleClearance, to.y), to.y, cameraEase((t - .75) / .25))
    return eye
  }
  const raisedFrom = from.clone().setY(Math.max(aisleClearance, from.y))
  const raisedTo = to.clone().setY(Math.max(aisleClearance, to.y))
  return raisedFrom.lerp(raisedTo, cameraEase((t - .25) / .5))
}
