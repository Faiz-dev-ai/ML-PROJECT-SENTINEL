import { Component, useEffect, useLayoutEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { Canvas, useFrame, useThree } from '@react-three/fiber'
import { ACESFilmicToneMapping, Box3, Mesh, PCFShadowMap, SRGBColorSpace, type Object3D } from 'three'
import { liveStore } from '../../live/store'
import { advanceSpindle, visualSpindleRate, type InspectionView, type placeMachines } from './bindings'
import { ViewRig } from './camera'
import { FactoryLighting, Hall } from './hall'

type Slots = ReturnType<typeof placeMachines>
export type RenderStats = { fps: number; frames: number; calls: number; triangles: number; geometries: number; textures: number; renderer: string }

type Rotors = Map<string, Object3D>

function MachineAsset({ model, cutaway, id, rotors }: { model: Object3D; cutaway: boolean; id: string; rotors: Rotors }) {
  const instance = useMemo(() => model.clone(true), [model])
  const invalidate = useThree(s => s.invalidate)
  useLayoutEffect(() => {
    const rotor = instance.getObjectByName('SpindleRotor')
    if (!rotor) return
    const angle = rotor.rotation.y
    rotors.set(id, rotor)
    return () => {
      rotor.rotation.y = angle
      if (rotors.get(id) === rotor) rotors.delete(id)
    }
  }, [instance, id, rotors])
  useLayoutEffect(() => {
    const doors = instance.getObjectByName('AccessDoors')
    if (doors) doors.visible = !cutaway
    instance.traverse(node => {
      if (node instanceof Mesh) node.frustumCulled = true
    })
    invalidate()
  }, [cutaway, instance, invalidate])
  return <primitive object={instance} dispose={null} />
}

function Spindles({ rotors, timeline, reduced }: { rotors: Rotors; timeline: string; reduced: boolean }) {
  const invalidate = useThree(s => s.invalidate)
  const endpoint = useRef<{ state: string; deadline: number } | null>(null)
  useEffect(() => liveStore.subscribe(invalidate), [invalidate])
  useEffect(() => { invalidate() }, [reduced, invalidate])
  useFrame((_, delta) => {
    const { state, connection } = liveStore.get()
    if (!state || timeline !== state.run_id + ':' + state.generation || !state.scheduler.playing || connection !== 'live' || reduced) {
      endpoint.current = null
      return
    }
    const { speed, step_seconds } = state.scheduler
    const now = performance.now()
    const current = [timeline, state.simulation_time, speed, step_seconds].join(':')
    if (endpoint.current?.state !== current) {
      endpoint.current = { state: current, deadline: now + (step_seconds / speed) * 1000 + 350 }
    }
    // A late endpoint may hold its last phase. This is a visual budget, never a connection timeout.
    if (now > endpoint.current.deadline) return
    let moving = false
    for (const machine of state.machines) {
      const rotor = rotors.get(machine.machine_id)
      const rate = visualSpindleRate(machine, connection, state.scheduler.playing, reduced, speed)
      if (!rotor || !rate) continue
      rotor.rotation.y = advanceSpindle(rotor.rotation.y, rate, delta)
      moving = true
    }
    if (moving) invalidate()
  })
  return null
}

function RenderMonitor({ profile, profileMs, onStats, onReady, onFailure }: {
  profile: number; profileMs: number; onStats: (data: RenderStats) => void; onReady: () => void; onFailure: (message: string) => void
}) {
  const { gl, invalidate } = useThree()
  const measured = useRef(profile)
  const start = useRef(0)
  const frames = useRef(0)
  const ready = useRef(false)
  useLayoutEffect(() => {
    const canvas = gl.domElement
    const reset = (event: Event) => { event.preventDefault(); onFailure('The graphics context was lost.') }
    canvas.addEventListener('webglcontextlost', reset)
    return () => canvas.removeEventListener('webglcontextlost', reset)
  }, [gl, onFailure])
  useEffect(() => { invalidate() }, [profile, invalidate])
  useFrame(({ gl, scene, camera }) => {
    if (gl.getContext().isContextLost()) return
    gl.render(scene, camera)
    if (!ready.current) { ready.current = true; onReady() }
    if (measured.current !== profile) {
      measured.current = profile
      start.current = performance.now()
      frames.current = 0
    }
    if (!start.current) return
    const elapsed = performance.now() - start.current
    if (elapsed < profileMs) {
      frames.current++
      invalidate()
      return
    }
    start.current = 0
    const context = gl.getContext()
    const info = context.getExtension('WEBGL_debug_renderer_info')
    onStats({ fps: Math.round(frames.current * 1000 / elapsed), frames: frames.current,
      calls: gl.info.render.calls, triangles: gl.info.render.triangles,
      geometries: gl.info.memory.geometries, textures: gl.info.memory.textures,
      renderer: String(context.getParameter(info?.UNMASKED_RENDERER_WEBGL ?? context.RENDERER)) })
  }, 1)
  return null
}

class GraphicsBoundary extends Component<{ children: ReactNode; onFailure: (message: string) => void }, { error: boolean }> {
  state = { error: false }
  static getDerivedStateFromError() { return { error: true } }
  componentDidCatch() { this.props.onFailure('The renderer could not initialize on this device.') }
  render() { return this.state.error ? null : this.props.children }
}

export default function Viewport({ model, slots, timeline, view, revision, compact, reduced, selected, hovered, profile, profileMs, onSelect, onHover, onStats, onReady, onFailure }: {
  model: Object3D; slots: Slots; timeline: string; view: InspectionView; revision: number; compact: boolean; reduced: boolean
  selected: string | null; hovered: string | null; profile: number; profileMs: number
  onSelect: (id: string | null) => void; onHover: (id: string | null) => void
  onStats: (data: RenderStats) => void; onReady: () => void; onFailure: (message: string) => void
}) {
  const positions = useMemo(() => slots.map(slot => slot.position), [slots])
  const envelope = useMemo(() => new Box3().setFromObject(model), [model])
  const [rotors] = useState<Rotors>(() => new Map())
  return <GraphicsBoundary onFailure={onFailure}>
    <Canvas role="group" aria-label="Interactive three-dimensional view of the machining hall" frameloop="demand"
      onPointerMissed={event => { if (event.button === 0) onSelect(null) }}
      dpr={compact ? 1 : [1, 1.5]} shadows={{ type: PCFShadowMap }}
      camera={{ near: .07, far: 94 }}
      gl={{ antialias: !compact, alpha: false, powerPreference: 'high-performance' }}
      onCreated={({ gl }) => { gl.toneMapping = ACESFilmicToneMapping; gl.outputColorSpace = SRGBColorSpace; gl.toneMappingExposure = 1.06 }}>
      <color attach="background" args={['#171b20']} />
      <fog attach="fog" args={['#24292f', 17, 52]} />
      <FactoryLighting compact={compact} />
      <Hall slots={positions} />
      {slots.map(slot => <group key={timeline + ':' + slot.id} name={slot.id} position={slot.position}
        onPointerOver={event => { event.stopPropagation(); onHover(slot.id) }}
        onPointerOut={() => onHover(null)}
        onClick={event => { if (event.delta <= 4) { event.stopPropagation(); onSelect(slot.id) } }}>
        <MachineAsset model={model} id={slot.id} rotors={rotors}
          cutaway={selected === slot.id && (view === 'mechanical' || view === 'spindle')} />
        {(slot.id === selected || slot.id === hovered) && <mesh rotation={[-Math.PI / 2, 0, 0]}
          position={[0, .035, 0]} scale={[1.18, 1, 1]} raycast={() => undefined}>
          <ringGeometry args={[2.09, 2.135, 4, 1, Math.PI / 4]} />
          <meshBasicMaterial color={slot.id === selected ? '#d8ba92' : '#b4bfc7'} />
        </mesh>}
        {slot.id === selected && view !== 'wide' && view !== 'overview' &&
          <pointLight position={[-.72, 2.58, .63]} color="#ffe5c1" intensity={6} distance={2.6} />}
      </group>)}
      <Spindles key={timeline} rotors={rotors} timeline={timeline} reduced={reduced} />
      <ViewRig view={view} slots={slots} selected={selected ?? undefined} revision={revision} reduced={reduced} envelope={envelope} />
      <RenderMonitor profile={profile} profileMs={profileMs} onStats={onStats} onReady={onReady} onFailure={onFailure} />
    </Canvas>
  </GraphicsBoundary>
}
