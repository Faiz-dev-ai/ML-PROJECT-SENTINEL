import { useEffect, useLayoutEffect, useMemo, useRef } from 'react'
import { useThree } from '@react-three/fiber'
import {
  BackSide, BoxGeometry, CanvasTexture, Color, InstancedMesh, Matrix4, Mesh, MeshBasicMaterial,
  PMREMGenerator, RepeatWrapping, Scene, SRGBColorSpace,
} from 'three'
import { hallRear, type Position } from './bindings'

type Part = readonly [x: number, y: number, z: number, width: number, height: number, depth: number]
type Finish = 'steel' | 'panel' | 'seam' | 'concrete' | 'glass' | 'warm' | 'chalk' | 'safety' | 'black' | 'aluminum'
const finishes: Record<Finish, { color: string; roughness: number; metalness: number; glow?: string }> = {
  steel: { color: '#313841', roughness: .56, metalness: .48 },
  panel: { color: '#4b5157', roughness: .76, metalness: .23 },
  seam: { color: '#232a31', roughness: .76, metalness: .29 },
  concrete: { color: '#676566', roughness: .91, metalness: .02 },
  glass: { color: '#6d818d', roughness: .52, metalness: .28, glow: '#263a48' },
  warm: { color: '#d7cbb8', roughness: .46, metalness: .03, glow: '#ffe0ad' },
  chalk: { color: '#a3a49b', roughness: .86, metalness: .05 },
  safety: { color: '#aa8143', roughness: .77, metalness: .06 },
  black: { color: '#252522', roughness: .88, metalness: .05 },
  aluminum: { color: '#72767a', roughness: .39, metalness: .54 },
}

function Blocks({ parts, finish }: { parts: readonly Part[]; finish: Finish }) {
  const ref = useRef<InstancedMesh>(null)
  const invalidate = useThree(s => s.invalidate)
  useLayoutEffect(() => {
    const mesh = ref.current
    if (!mesh) return
    const matrix = new Matrix4()
    parts.forEach(([x, y, z, w, h, d], i) => mesh.setMatrixAt(i, matrix.makeScale(w, h, d).setPosition(x, y, z)))
    mesh.instanceMatrix.needsUpdate = true
    mesh.computeBoundingSphere()
    invalidate()
  }, [parts, invalidate])
  const mat = finishes[finish]
  return <instancedMesh key={parts.length} ref={ref} args={[undefined, undefined, parts.length]} receiveShadow>
    <boxGeometry />
    <meshStandardMaterial color={mat.color} roughness={mat.roughness} metalness={mat.metalness}
      emissive={mat.glow ?? '#000000'} emissiveIntensity={finish === 'warm' ? 2.25 : .56} />
  </instancedMesh>
}

function tiledGrain(x: number, y: number, cell: number) {
  const period = 256 / cell
  const sample = (i: number, j: number) => {
    const seed = Math.imul(i % period + 101, 31183) ^ Math.imul(j % period + 47, 73856093)
    return (Math.imul(seed ^ (seed >>> 12), 0x45d9f3b) >>> 24) / 255
  }
  const gx = Math.floor(x / cell), gy = Math.floor(y / cell)
  const fx = (x % cell) / cell, fy = (y % cell) / cell
  const sx = fx * fx * (3 - 2 * fx), sy = fy * fy * (3 - 2 * fy)
  const a = sample(gx, gy) * (1 - sx) + sample(gx + 1, gy) * sx
  const b = sample(gx, gy + 1) * (1 - sx) + sample(gx + 1, gy + 1) * sx
  return a * (1 - sy) + b * sy
}

function mapTexture(kind: 'concrete' | 'contact') {
  const canvas = document.createElement('canvas')
  canvas.width = canvas.height = 256
  const ctx = canvas.getContext('2d')
  if (!ctx) return null
  if (kind === 'contact') {
    const gradient = ctx.createRadialGradient(128, 128, 22, 128, 128, 128)
    gradient.addColorStop(0, 'rgba(6,8,10,.55)')
    gradient.addColorStop(.36, 'rgba(6,8,10,.38)')
    gradient.addColorStop(.70, 'rgba(6,8,10,.14)')
    gradient.addColorStop(1, 'rgba(6,8,10,0)')
    ctx.fillStyle = gradient
    ctx.fillRect(0, 0, 256, 256)
  } else {
    const pixels = ctx.createImageData(256, 256)
    for (let y = 0; y < 256; y++) for (let x = 0; x < 256; x++) {
      const i = (y * 256 + x) * 4
      const noise = ((Math.imul(x + 743, y + 2141) ^ Math.imul(x + y * 256, 2654435761)) >>> 24) / 255
      const tint = 118 + 9 * noise + 15 * tiledGrain(x, y, 64) + 5 * tiledGrain(x, y, 16)
      pixels.data[i] = tint; pixels.data[i + 1] = tint - 1; pixels.data[i + 2] = tint - 3; pixels.data[i + 3] = 255
    }
    ctx.putImageData(pixels, 0, 0)
    ctx.fillStyle = 'rgba(33,36,42,.32)'
    ctx.fillRect(0, 0, 2, 256); ctx.fillRect(0, 0, 256, 2)
    ctx.fillStyle = 'rgba(215,214,208,.22)'
    ctx.fillRect(2, 0, 1, 256); ctx.fillRect(0, 2, 256, 1)
  }
  const texture = new CanvasTexture(canvas)
  texture.colorSpace = SRGBColorSpace
  if (kind === 'concrete') { texture.wrapS = texture.wrapT = RepeatWrapping; texture.anisotropy = 4 }
  return texture
}

function Floor({ rear, slots }: { rear: number; slots: readonly Position[] }) {
  const textures = useMemo(() => ({ concrete: mapTexture('concrete'), contact: mapTexture('contact') }), [])
  useLayoutEffect(() => { textures.concrete?.repeat.set(7, (16 - rear) / 4) }, [textures, rear])
  useEffect(() => () => { textures.concrete?.dispose(); textures.contact?.dispose() }, [textures])
  return <>
    <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, -.008, (16 + rear) / 2]} receiveShadow>
      <planeGeometry args={[28, 16 - rear]} />
      <meshStandardMaterial color="#a2a0a0" map={textures.concrete} roughness={.67} metalness={.09} />
    </mesh>
    {slots.map(([x, , z]) => <mesh key={x + ':' + z} rotation={[-Math.PI / 2, 0, 0]} position={[x, .005, z]}>
      <planeGeometry args={[5.3, 3.9]} />
      <meshBasicMaterial map={textures.contact} transparent depthWrite={false} opacity={.86} />
    </mesh>)}
  </>
}

function sections(rear: number, slots: readonly Position[]) {
  const blocks = Object.fromEntries(Object.keys(finishes).map(key => [key, [] as Part[]])) as Record<Finish, Part[]>
  const add = (finish: Finish, ...part: Part) => blocks[finish].push(part)
  // Corrugated roof deck, steel trusses and illuminated strip housings.
  add('seam', 0, 7.74, (rear + 18) / 2, 28.4, .14, 18 - rear)
  for (let x = -13.8; x < 14; x += .62) add('steel', x, 7.57, (rear + 18) / 2, .078, .115, 18 - rear)
  for (let z = rear + 1; z < 16; z += 4.75) {
    add('steel', 0, 7.36, z, 28, .44, .24)
    add('steel', 0, 6.94, z, 28, .13, .17)
    for (let x = -12; x <= 12; x += 2) add('seam', x, 7.15, z, .12, .46, .15)
    for (const x of [-8.2, -2.72, 2.72, 8.2]) {
      add('seam', x, 6.68, z, 3.62, .13, .27)
      add('warm', x, 6.60, z, 3.42, .025, .12)
      add('aluminum', x, 6.83, z, .065, .25, .07)
    }
    for (const side of [-1, 1]) {
      add('steel', side * 13.46, 3.60, z, .42, 7.20, .48)
      add('aluminum', side * 13.46, .10, z, .72, .19, .69)
    }
  }
  // A continuous service wall, clerestory window mullions and lower concrete kick wall.
  for (const side of [-1, 1]) {
    const x = side * 14
    add('concrete', x, .62, (rear + 15) / 2, .30, 1.24, 15 - rear)
    add('panel', x, 3.31, (rear + 15) / 2, .28, 4.12, 15 - rear)
    add('panel', x, 7.22, (rear + 15) / 2, .28, .94, 15 - rear)
    for (let z = rear + .3; z < 15; z += .57) add('seam', x - side * .178, 3.26, z, .048, 3.96, .027)
    for (let z = rear + 1.17; z < 14; z += 1.92) {
      add('steel', x - side * .12, 6.02, z, .21, 1.41, 1.92)
      add('glass', x - side * .24, 6.04, z, .07, 1.14, 1.69)
      add('aluminum', x - side * .29, 6.04, z, .035, 1.14, .048)
    }
    for (const y of [1.3, 5.39, 6.71]) add('steel', x - side * .25, y, (rear + 15) / 2, .17, .16, 15 - rear)
  }
  add('panel', 0, 3.75, rear, 28, 7.5, .31)
  add('concrete', 0, .59, rear + .16, 28, 1.18, .20)
  for (let x = -13.7; x < 14; x += .74) add('seam', x, 3.95, rear + .19, .029, 5.75, .035)
  for (const x of [-10.2, 0, 10.2]) {
    add('steel', x, 2.11, rear + .27, 3.65, 4.21, .23)
    add('panel', x, 1.97, rear + .415, 3.24, 3.79, .08)
    for (let i = 0; i < 21; i++) add('seam', x, .2 + i * .175, rear + .475, 3.20, .016, .022)
    add('warm', x, 4.55, rear + .36, 1.31, .08, .13)
  }
  // Floor markings follow the same bay layout as the discovered roster.
  for (const [x, , z] of slots) {
    for (const side of [-1, 1]) {
      add('chalk', x + side * 2.15, .004, z, .034, .006, 3.42)
      add('chalk', x + side * 1.83, .004, z + 1.69, .65, .006, .034)
    }
    for (let i = 0; i < 7; i++) add(i % 2 === 0 ? 'safety' : 'black', x - .63 + i * .21, .004, z + 1.91, .20, .006, .084)
  }
  for (const x of [-10.1, 10.1]) add('safety', x, .004, (rear + 15) / 2, .061, .006, 15 - rear)
  for (let x = -8; x < 9; x += .84) add('chalk', x, .004, 5.65, .46, .006, .047)
  return blocks
}

export function Hall({ slots }: { slots: readonly Position[] }) {
  const rear = hallRear(slots)
  const blocks = useMemo(() => sections(rear, slots), [rear, slots])
  return <>
    <Floor rear={rear} slots={slots} />
    {(Object.keys(blocks) as Finish[]).map(finish => <Blocks key={finish} parts={blocks[finish]} finish={finish} />)}
  </>
}

export function FactoryLighting({ compact }: { compact: boolean }) {
  const { gl, scene, invalidate } = useThree()
  useLayoutEffect(() => {
    // Local reflection studio. Linear-light rectangles stand in for overhead fixtures and glazing.
    const studio = new Scene()
    studio.background = new Color('#242930')
    const geometry = new BoxGeometry(1, 1, 1)
    const room = new Mesh(geometry, new MeshBasicMaterial({ color: new Color('#46505a').multiplyScalar(.65), side: BackSide }))
    room.scale.setScalar(19)
    studio.add(room)
    for (const [x, y, z, w, h, d, color, strength] of [
      [-3, 6, 2, 6, .12, 2.6, '#fff0d6', 3.9],
      [4, 5.5, -4, 5.1, .12, 2.3, '#ffe2b7', 3.7],
      [-8, 2.5, 1, .12, 4.1, 8, '#a5bfd8', 2.7],
      [2, 3.5, 8, 6.8, 3.3, .12, '#eff3f7', 1.4],
    ] as const) {
      const panel = new Mesh(geometry, new MeshBasicMaterial({ color: new Color(color).multiplyScalar(strength) }))
      panel.position.set(x, y, z); panel.scale.set(w, h, d); studio.add(panel)
    }
    const generator = new PMREMGenerator(gl)
    const target = generator.fromScene(studio, .045, .1, 60, { size: compact ? 96 : 128 })
    const old = scene.environment
    scene.environment = target.texture
    invalidate()
    geometry.dispose()
    studio.children.forEach(node => { if (node instanceof Mesh) node.material.dispose() })
    generator.dispose()
    return () => { scene.environment = old; target.dispose() }
  }, [gl, scene, compact, invalidate])

  return <>
    <hemisphereLight args={['#d4dfea', '#51453c', .79]} />
    <directionalLight position={[3, 8, 6]} color="#ffdfbd" intensity={1.86} castShadow
      shadow-mapSize={compact ? [512, 512] : [1024, 1024]}
      shadow-camera-left={-12} shadow-camera-right={12} shadow-camera-top={12}
      shadow-camera-bottom={-10} shadow-camera-near={.5} shadow-camera-far={30}
      shadow-bias={-.00027} shadow-normalBias={.025} />
    <directionalLight position={[-8, 5, 2.2]} color="#b4cce6" intensity={.88} />
    <spotLight position={[-3.1, 5.7, 1.9]} angle={.65} penumbra={.88} intensity={57} distance={15} color="#ffdeb0" />
    <spotLight position={[4, 6.5, -3]} angle={.70} penumbra={.92} intensity={48} distance={17} color="#fff0d0" />
  </>
}
