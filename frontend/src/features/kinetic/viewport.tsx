/*
 * Project SENTINEL — KINETIC MATTER Interactive 3D Viewport
 */
import { Component, useEffect, useLayoutEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { Canvas, useFrame, useThree } from '@react-three/fiber'
import {
  ACESFilmicToneMapping, BufferGeometry, Material, MathUtils, Mesh, PCFShadowMap,
  PerspectiveCamera, SRGBColorSpace, Vector3, type Object3D,
} from 'three'
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js'
import { OrbitControls } from 'three/addons/controls/OrbitControls.js'
import { liveStore } from '../../live/store'
import { advanceSpindle, visualSpindleRate } from '../factory/bindings'
import { SUBJECTS, type CameraShot, type SubjectId } from './data'
import {
  createBlueprintMaterial, createProceduralTextures, enhanceKineticMaterials,
  type ProceduralTextures, type VisualMode,
} from './materials'
import { KineticStudio } from './studio'

// Module-level binary GLB cache so switching KSC-01 <-> S-01 avoids duplicate downloads
const glbBufferCache = new Map<string, ArrayBuffer>()

export interface KineticStats {
  fps: number
  frames: number
  calls: number
  triangles: number
  geometries: number
  textures: number
  assetKiB: number
  loadMs: number
  cached: boolean
  renderer: string
}

export interface ProjectedAnnotation {
  id: string
  tag: string
  title: string
  detail: string
  align: 'left' | 'right'
  x: number
  y: number
  visible: boolean
}

function disposeObject(obj: Object3D) {
  const geos = new Set<BufferGeometry>()
  const mats = new Set<Material>()
  obj.traverse(n => {
    if (!(n instanceof Mesh)) return
    geos.add(n.geometry)
    const list = Array.isArray(n.material) ? n.material : [n.material]
    list.forEach(m => mats.add(m))
  })
  geos.forEach(g => g.dispose())
  mats.forEach(m => m.dispose())
}

function useKineticAsset(assetPath: string, textures: ProceduralTextures) {
  const [state, setState] = useState<
    | { status: 'loading' }
    | { status: 'failed'; message: string }
    | { status: 'ready'; scene: Object3D; bytes: number; loadMs: number; cached: boolean }
  >({ status: 'loading' })

  useEffect(() => {
    const controller = new AbortController()
    const started = performance.now()
    let owned: Object3D | undefined
    setState({ status: 'loading' })

    void (async () => {
      try {
        const cachedBuf = glbBufferCache.get(assetPath)
        let buf: ArrayBuffer
        let cached = false
        if (cachedBuf) {
          // Pass a copy because GLTFLoader/parsers may inspect buffer views cleanly
          buf = cachedBuf.slice(0)
          cached = true
        } else {
          const url = import.meta.env.BASE_URL + assetPath
          const res = await fetch(url, { signal: controller.signal })
          if (!res.ok) throw new Error(`Asset returned HTTP ${res.status}.`)
          buf = await res.arrayBuffer()
          glbBufferCache.set(assetPath, buf.slice(0))
        }
        const gltf = await new GLTFLoader().parseAsync(buf, '')
        if (controller.signal.aborted) {
          disposeObject(gltf.scene)
          return
        }
        owned = gltf.scene
        enhanceKineticMaterials(owned, textures)
        setState({
          status: 'ready',
          scene: owned,
          bytes: buf.byteLength,
          loadMs: performance.now() - started,
          cached,
        })
      } catch (err) {
        if (!controller.signal.aborted) {
          setState({
            status: 'failed',
            message: err instanceof Error ? err.message : 'Unable to load the 3D asset.',
          })
        }
      }
    })()

    return () => {
      controller.abort()
      if (owned) disposeObject(owned)
    }
  }, [assetPath, textures])

  return state
}

interface RigProps {
  subject: SubjectId
  model: Object3D
  mode: VisualMode
  explode: number
  previewSpin: boolean
  reduced: boolean
  shot: CameraShot
  shotKey: number
  showAnnotations: boolean
  onAnnotations: (items: ProjectedAnnotation[]) => void
  onStats: (stats: KineticStats) => void
  profileTrigger: number
  assetBytes: number
  loadMs: number
  cached: boolean
  onFirstFrame: () => void
  onUserInteract?: () => void
  onFailure: (message: string) => void
  pointerRef: React.MutableRefObject<{ x: number; y: number }>
}

function KineticRig(props: RigProps) {
  const {
    subject, model, mode, explode, previewSpin, reduced, shot, shotKey,
    showAnnotations, onAnnotations, onStats, profileTrigger, assetBytes, loadMs, cached,
    onFirstFrame, onUserInteract, onFailure, pointerRef,
  } = props
  const { camera, gl, scene, size } = useThree()
  const spec = SUBJECTS[subject]

  // Store rest positions for every named assembly
  const restMap = useMemo(() => {
    const map = new Map<string, Vector3>()
    model.traverse(node => {
      if (node.name && node !== model && (node.name in spec.explodeOffsets || node.name === 'SpindleRotor')) {
        map.set(node.name, node.position.clone())
      }
    })
    return map
  }, [model, spec])

  // Cache original materials so we can seamlessly toggle Solid <-> Blueprint
  const originalMats = useMemo(() => {
    const map = new Map<Mesh, Material | Material[]>()
    model.traverse(node => {
      if (node instanceof Mesh) map.set(node, node.material)
    })
    return map
  }, [model])

  const blueprintMat = useMemo(() => createBlueprintMaterial(), [])
  useEffect(() => () => blueprintMat.dispose(), [blueprintMat])

  // OrbitControls + smooth camera transition state
  const orbitRef = useRef<OrbitControls | null>(null)
  const flightRef = useRef<{
    fromEye: Vector3; toEye: Vector3; fromTarget: Vector3; toTarget: Vector3
    fromFov: number; toFov: number; started: number; duration: number
  } | null>(null)
  const userMovedRef = useRef(false)
  const userInteractRef = useRef(onUserInteract)
  userInteractRef.current = onUserInteract

  useLayoutEffect(() => {
    if (!(camera instanceof PerspectiveCamera)) return
    const orbit = new OrbitControls(camera, gl.domElement)
    orbit.enableDamping = true
    orbit.dampingFactor = 0.06
    orbit.enablePan = false
    orbit.minDistance = subject === 'machine' ? 1.35 : 0.88
    orbit.maxDistance = subject === 'machine' ? 14 : 6.8
    orbit.maxPolarAngle = Math.PI * 0.56
    orbit.minPolarAngle = 0.12
    orbitRef.current = orbit

    const stopFlight = () => {
      flightRef.current = null
      userMovedRef.current = true
      userInteractRef.current?.()
    }
    gl.domElement.addEventListener('pointerdown', stopFlight, true)
    gl.domElement.addEventListener('wheel', stopFlight, { capture: true, passive: true })

    const onLost = (e: Event) => {
      e.preventDefault()
      onFailure('The WebGL graphics context was lost.')
    }
    gl.domElement.addEventListener('webglcontextlost', onLost)

    return () => {
      gl.domElement.removeEventListener('pointerdown', stopFlight, true)
      gl.domElement.removeEventListener('wheel', stopFlight, true)
      gl.domElement.removeEventListener('webglcontextlost', onLost)
      orbit.dispose()
      orbitRef.current = null
    }
  }, [camera, gl, subject, onFailure])

  // Trigger camera shot transition (with ~1.2s damped cinematic entrance settle on first mount)
  const hasInitRef = useRef(false)
  useLayoutEffect(() => {
    const orbit = orbitRef.current
    if (!orbit || !(camera instanceof PerspectiveCamera)) return
    const toEye = new Vector3(...shot.eye)
    const toTarget = new Vector3(...shot.target)
    userMovedRef.current = false
    if (reduced) {
      camera.position.copy(toEye)
      orbit.target.copy(toTarget)
      camera.fov = shot.fov
      camera.updateProjectionMatrix()
      orbit.update()
      flightRef.current = null
      hasInitRef.current = true
    } else if (!hasInitRef.current) {
      const startEye = toEye.clone().multiplyScalar(1.22)
      startEye.y += subject === 'machine' ? 0.55 : 0.34
      camera.position.copy(startEye)
      orbit.target.copy(toTarget)
      camera.fov = shot.fov + 4
      camera.updateProjectionMatrix()
      orbit.update()
      flightRef.current = {
        fromEye: startEye,
        toEye,
        fromTarget: toTarget.clone(),
        toTarget,
        fromFov: shot.fov + 4,
        toFov: shot.fov,
        started: performance.now(),
        duration: 1200,
      }
      hasInitRef.current = true
    } else {
      flightRef.current = {
        fromEye: camera.position.clone(),
        toEye,
        fromTarget: orbit.target.clone(),
        toTarget,
        fromFov: camera.fov,
        toFov: shot.fov,
        started: performance.now(),
        duration: 860,
      }
    }
  }, [camera, shot, shotKey, reduced, subject])

  // Reset init flag on subject change
  useLayoutEffect(() => {
    hasInitRef.current = false
  }, [subject])

  // Swap PBR <-> Blueprint Fresnel Shader
  useLayoutEffect(() => {
    model.traverse(node => {
      if (!(node instanceof Mesh)) return
      if (mode === 'blueprint') {
        node.material = blueprintMat
      } else {
        const orig = originalMats.get(node)
        if (orig) node.material = orig
      }
    })
  }, [model, mode, blueprintMat, originalMats])

  // Smooth spring values stored in refs (no React re-render per frame!)
  const animRef = useRef({
    explode: 0,
    cutaway: 0,
    ready: false,
    profileId: 0,
    profileStart: 0,
    profileFrames: 0,
    lastAnnotMs: 0,
  })
  const tmpVec = useMemo(() => new Vector3(), [])

  useFrame(({ clock }, rawDelta) => {
    const delta = Math.min(0.05, Math.max(0.001, rawDelta))
    const anim = animRef.current
    blueprintMat.uniforms.uTime!.value = clock.elapsedTime

    // 1. Smoothly damp explode factor & cutaway peel
    const smoothRate = reduced ? 1 : 1 - Math.exp(-delta * 6.5)
    anim.explode = MathUtils.lerp(anim.explode, explode, smoothRate)
    const cutawayTarget = mode === 'cutaway' ? 1 : 0
    anim.cutaway = MathUtils.lerp(anim.cutaway, cutawayTarget, smoothRate)

    // Apply assembly transforms
    const isCore = subject === 'core'
    for (const [name, rest] of restMap) {
      const node = model.getObjectByName(name)
      if (!node) continue
      const off = spec.explodeOffsets[name]
      let dx = off ? off[0] * anim.explode : 0
      const dy = off ? off[1] * anim.explode : 0
      let dz = off ? off[2] * anim.explode : 0

      // Cutaway smoothly slides front shell sectors cleanly clear of viewport
      if (isCore && (name === 'Core_CoolingJacketFront' || name === 'Core_HousingFront')) {
        const peel = anim.cutaway
        dx += peel * 0.68
        dz += peel * 1.12
        node.visible = peel < 0.72
      } else if (!isCore && name === 'AccessDoors') {
        const peel = anim.cutaway
        dz += peel * 1.15
        node.visible = peel < 0.72
      }
      node.position.set(rest.x + dx, rest.y + dy, rest.z + dz)
    }

    // 2. Drive SpindleRotor strictly from authoritative backend actual_rpm when live,
    //    or gentle clearly-labeled illustrative idle spin in standalone preview.
    const rotor = model.getObjectByName('SpindleRotor')
    if (rotor) {
      const live = liveStore.get()
      let rate = 0
      if (live.connection === 'live' && live.state) {
        const machine = live.state.machines[0]
        rate = visualSpindleRate(machine, live.connection, live.state.scheduler.playing, reduced, live.state.scheduler.speed)
      } else if (previewSpin && !reduced) {
        // Illustrative preview rotation (slow sculptural cadence, never reported as telemetry)
        rate = subject === 'core' ? 0.68 : 0.95
      }
      if (rate > 0) {
        rotor.rotation.y = advanceSpindle(rotor.rotation.y, rate, delta)
      }
    }

    // 3. Interruptible camera flight + subtle idle parallax
    const orbit = orbitRef.current
    if (orbit && camera instanceof PerspectiveCamera) {
      const flight = flightRef.current
      if (flight) {
        const p = Math.min(1, (performance.now() - flight.started) / flight.duration)
        // Smooth cubic ease-out
        const ease = 1 - Math.pow(1 - p, 3)
        camera.position.lerpVectors(flight.fromEye, flight.toEye, ease)
        orbit.target.lerpVectors(flight.fromTarget, flight.toTarget, ease)
        camera.fov = MathUtils.lerp(flight.fromFov, flight.toFov, ease)
        camera.updateProjectionMatrix()
        if (p >= 1) flightRef.current = null
      } else if (!userMovedRef.current && !reduced) {
        // Gentle pointer-reactive sculptural parallax around the active preset pose
        const px = pointerRef.current.x * (subject === 'machine' ? 0.28 : 0.14)
        const py = pointerRef.current.y * (subject === 'machine' ? 0.14 : 0.08)
        tmpVec.set(shot.eye[0] + px, shot.eye[1] + py, shot.eye[2])
        camera.position.lerp(tmpVec, delta * 2.2)
      }
      orbit.update()
    }

    // 4. First-frame ready signal & explicit render performance profiler
    if (!anim.ready) {
      anim.ready = true
      onFirstFrame()
    }
    if (profileTrigger !== anim.profileId && profileTrigger > 0) {
      anim.profileId = profileTrigger
      anim.profileStart = performance.now()
      anim.profileFrames = 0
    }
    if (anim.profileStart > 0) {
      anim.profileFrames++
      const elapsed = performance.now() - anim.profileStart
      if (elapsed >= 1800) {
        anim.profileStart = 0
        const ctx = gl.getContext()
        const dbg = ctx.getExtension('WEBGL_debug_renderer_info')
        onStats({
          fps: Math.round((anim.profileFrames * 1000) / elapsed),
          frames: anim.profileFrames,
          calls: gl.info.render.calls,
          triangles: gl.info.render.triangles,
          geometries: gl.info.memory.geometries,
          textures: gl.info.memory.textures,
          assetKiB: Math.round(assetBytes / 1024),
          loadMs: Math.round(loadMs),
          cached,
          renderer: String(ctx.getParameter(dbg?.UNMASKED_RENDERER_WEBGL ?? ctx.RENDERER)),
        })
      }
    }

    // 5. Project 3D engineering annotations (~30Hz max to stay silky)
    if (showAnnotations) {
      const now = performance.now()
      if (now - anim.lastAnnotMs > 32) {
        anim.lastAnnotMs = now
        const projected = spec.annotations.map(a => {
          tmpVec.set(
            a.position[0] + (a.explodeVec ? a.explodeVec[0] * anim.explode : 0),
            a.position[1] + (a.explodeVec ? a.explodeVec[1] * anim.explode : 0),
            a.position[2] + (a.explodeVec ? a.explodeVec[2] * anim.explode : 0),
          )
          tmpVec.project(camera)
          const sx = ((tmpVec.x + 1) / 2) * size.width
          const sy = ((-tmpVec.y + 1) / 2) * size.height
          const inSafeBand = sy >= 104 && sy <= size.height - 148 && sx >= 140 && sx <= size.width - 140
          return {
            id: a.id,
            tag: a.tag,
            title: a.title,
            detail: a.detail,
            align: a.align ?? 'right',
            x: sx,
            y: sy,
            visible: tmpVec.z > -1 && tmpVec.z < 1 && inSafeBand,
          }
        })
        onAnnotations(projected)
      }
    }

    void scene
  })

  return <primitive object={model} dispose={null} />
}

class KineticBoundary extends Component<{ children: ReactNode; onFailure: (msg: string) => void }, { failed: boolean }> {
  state = { failed: false }
  static getDerivedStateFromError() { return { failed: true } }
  componentDidCatch() { this.props.onFailure('Unable to initialize the 3D renderer on this device.') }
  render() { return this.state.failed ? null : this.props.children }
}

export function KineticViewport(props: {
  subject: SubjectId
  mode: VisualMode
  explode: number
  previewSpin: boolean
  compact: boolean
  reduced: boolean
  shot: CameraShot
  shotKey: number
  showAnnotations: boolean
  profileTrigger: number
  onAnnotations: (items: ProjectedAnnotation[]) => void
  onStats: (stats: KineticStats) => void
  onLoadState: (state: 'loading' | 'ready' | 'failed', message?: string) => void
  onUserInteract?: () => void
  onFailure: (message: string) => void
  pointerRef: React.MutableRefObject<{ x: number; y: number }>
}) {
  const textures = useMemo(() => createProceduralTextures(), [])
  useEffect(() => () => textures.dispose(), [textures])

  const asset = useKineticAsset(SUBJECTS[props.subject].assetPath, textures)

  useEffect(() => {
    if (asset.status === 'loading') props.onLoadState('loading')
    else if (asset.status === 'failed') props.onLoadState('failed', asset.message)
  }, [asset, props])

  return (
    <KineticBoundary onFailure={props.onFailure}>
      <Canvas
        role="group"
        aria-label={`Interactive 3D view of ${SUBJECTS[props.subject].name}`}
        dpr={props.compact ? 1 : [1, 2]}
        shadows={{ type: PCFShadowMap }}
        camera={{ near: 0.05, far: 100, fov: props.shot.fov, position: props.shot.eye }}
        gl={{ antialias: true, alpha: false, powerPreference: 'high-performance' }}
        onCreated={({ gl }) => {
          gl.toneMapping = ACESFilmicToneMapping
          gl.outputColorSpace = SRGBColorSpace
          gl.toneMappingExposure = 1.12
        }}
      >
        <color attach="background" args={['#091018']} />
        <fog attach="fog" args={['#0c151f', 14, 34]} />
        <KineticStudio compact={props.compact} isMachine={props.subject === 'machine'} reduced={props.reduced} textures={textures} />
        {asset.status === 'ready' && (
          <KineticRig
            subject={props.subject}
            model={asset.scene}
            mode={props.mode}
            explode={props.explode}
            previewSpin={props.previewSpin}
            reduced={props.reduced}
            shot={props.shot}
            shotKey={props.shotKey}
            showAnnotations={props.showAnnotations}
            onAnnotations={props.onAnnotations}
            onStats={props.onStats}
            profileTrigger={props.profileTrigger}
            assetBytes={asset.bytes}
            loadMs={asset.loadMs}
            cached={asset.cached}
            onFirstFrame={() => props.onLoadState('ready')}
            onUserInteract={props.onUserInteract}
            onFailure={props.onFailure}
            pointerRef={props.pointerRef}
          />
        )}
      </Canvas>
    </KineticBoundary>
  )
}
