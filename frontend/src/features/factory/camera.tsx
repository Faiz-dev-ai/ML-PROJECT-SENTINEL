import { useLayoutEffect, useRef } from 'react'
import { useFrame, useThree } from '@react-three/fiber'
import { Box3, MathUtils, PerspectiveCamera, Vector3 } from 'three'
import { OrbitControls } from 'three/addons/controls/OrbitControls.js'
import { cameraEase, cameraObstacles, cameraPathBlocked, cameraTransition, cameraCeiling, cameraPreset, cameraWallFraction, hallRear, minimumPolarAngle, type InspectionView, type placeMachines } from './bindings'

type Preset = ReturnType<typeof cameraPreset>
type Slots = ReturnType<typeof placeMachines>
type Pose = { eye: Vector3; target: Vector3; fov: number }
type Flight = { from: Pose; to: Pose; started: number; raised: boolean; preset: Preset; detail: boolean }

export function ViewRig({ view, slots, selected, revision, reduced, envelope }: {
  view: InspectionView; slots: Slots; selected?: string; revision: number; reduced: boolean; envelope: Box3
}) {
  const { camera, gl, size, invalidate } = useThree()
  const aspect = size.width / Math.max(1, size.height)
  const rig = useRef<{
    set: (preset: Preset, detail: boolean, jump: boolean) => void
    frame: () => void
    rear: number
    obstacles: Box3[]
  } | null>(null)

  useLayoutEffect(() => {
    if (!(camera instanceof PerspectiveCamera)) return
    const orbit = new OrbitControls(camera, gl.domElement)
    orbit.enablePan = false
    orbit.zoomSpeed = .75
    let flight: Flight | null = null
    let initialized = false
    let correcting = false
    const safeEye = camera.position.clone()
    function constrain(preset: Preset, detail: boolean) {
      const offset = camera.position.clone().sub(orbit.target)
      const bearing = Math.atan2(offset.x, offset.z)
      orbit.minDistance = Math.min(preset.min, offset.length())
      orbit.maxDistance = Math.max(preset.max, offset.length())
      orbit.minAzimuthAngle = bearing - (detail ? .28 : .85)
      orbit.maxAzimuthAngle = bearing + (detail ? .28 : .85)
      orbit.maxPolarAngle = detail ? Math.PI * .501 : Math.PI * .485
      orbit.minPolarAngle = minimumPolarAngle(orbit.target.y, offset.length())
      safeEye.copy(camera.position)
      orbit.enabled = true
      orbit.update()
    }
    const apply = (pose: Pose) => {
      camera.position.copy(pose.eye)
      safeEye.copy(pose.eye)
      orbit.target.copy(pose.target)
      camera.fov = pose.fov
      camera.updateProjectionMatrix()
      camera.lookAt(orbit.target)
    }
    const render = () => {
      const fraction = cameraWallFraction(camera.position.x, camera.position.z, orbit.target.x, orbit.target.z, rig.current?.rear ?? -14)
      orbit.minPolarAngle = minimumPolarAngle(orbit.target.y, orbit.getDistance())
      if (!correcting) {
        correcting = true
        if (fraction < 1) camera.position.lerp(orbit.target, 1 - fraction)
        camera.position.y = Math.min(cameraCeiling, camera.position.y)
        const blocked = cameraPathBlocked(safeEye, camera.position, rig.current?.obstacles ?? [])
        if (blocked) camera.position.copy(safeEye)
        if (fraction < 1 || blocked || camera.position.y === cameraCeiling) {
          // Preserve the resolved eye through OrbitControls' spherical constraints.
          camera.lookAt(orbit.target)
        }
        safeEye.copy(camera.position)
        correcting = false
      }
      invalidate()
    }
    const interrupt = () => {
      if (!flight) return
      const current = flight
      flight = null
      constrain(current.preset, current.detail)
      invalidate()
    }
    gl.domElement.addEventListener('pointerdown', interrupt, true)
    gl.domElement.addEventListener('wheel', interrupt, { capture: true, passive: true })
    orbit.addEventListener('change', render)
    rig.current = {
      rear: -14,
      obstacles: [],
      set(preset, detail, jump) {
        const to = { eye: new Vector3(...preset.eye), target: new Vector3(...preset.target), fov: preset.fov }
        if (jump || !initialized || cameraPathBlocked(camera.position, camera.position, rig.current?.obstacles ?? [])) {
          flight = null
          apply(to)
          constrain(preset, detail)
          initialized = true
        } else {
          const from = { eye: camera.position.clone(), target: orbit.target.clone(), fov: camera.fov }
          flight = { from, to, started: performance.now(), preset, detail,
            raised: from.eye.distanceTo(to.eye) > 6 || cameraPathBlocked(from.eye, to.eye, rig.current?.obstacles ?? []) }
          orbit.enabled = false
        }
        invalidate()
      },
      frame() {
        if (!flight) return
        const { from, to, started, preset, detail } = flight
        const progress = Math.min(1, (performance.now() - started) / 650)
        if (progress === 1) {
          flight = null
          apply(to)
          constrain(preset, detail)
        } else {
          const t = cameraEase(progress)
          apply({ eye: cameraTransition(from.eye, to.eye, progress, flight.raised), target: from.target.clone().lerp(to.target, t),
            fov: MathUtils.lerp(from.fov, to.fov, t) })
          invalidate()
        }
      },
    }
    return () => {
      gl.domElement.removeEventListener('pointerdown', interrupt, true)
      gl.domElement.removeEventListener('wheel', interrupt, true)
      orbit.removeEventListener('change', render)
      orbit.dispose()
      rig.current = null
    }
  }, [camera, gl, invalidate])
  useLayoutEffect(() => {
    if (!rig.current) return
    rig.current.rear = hallRear(slots.map(slot => slot.position))
    rig.current.obstacles = cameraObstacles(slots, envelope)
    rig.current.set(cameraPreset(view, slots, aspect, selected), view === 'spindle' || view === 'mechanical', reduced)
  }, [view, slots, aspect, selected, revision, reduced, envelope])
  useFrame(() => rig.current?.frame())
  return null
}
