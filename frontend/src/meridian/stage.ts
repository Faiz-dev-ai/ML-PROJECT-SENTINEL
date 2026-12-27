import * as T from 'three'
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js'
import type { Asset, Shot } from './arc'

function paint(w: number, h: number, draw: (c: CanvasRenderingContext2D) => void) {
  const canvas = document.createElement('canvas')
  canvas.width = w
  canvas.height = h
  draw(canvas.getContext('2d')!)
  const map = new T.CanvasTexture(canvas)
  map.colorSpace = T.SRGBColorSpace
  return map
}

const surfaces: Record<string, [number, number, number]> = {
  EnameledCopper: [0xff8741, 0.83, 0.24],
  MachinedBronze: [0xd69a5c, 0.85, 0.27],
  GroundSteel: [0xe6edf1, 0.94, 0.19],
  BrushedTitanium: [0xabb4ba, 0.87, 0.32],
  CastGraphite: [0x455461, 0.61, 0.39],
  CastGraphiteDark: [0x2e3940, 0.5, 0.42],
  DarkMachinedAlloy: [0x4d585e, 0.81, 0.27],
  ToolSteel: [0x899299, 0.89, 0.24],
  Arch_PetrolWall: [0x172932, 0.12, 0.75],
  Arch_Concrete: [0x485358, 0.16, 0.78],
  Floor_BasaltConcrete: [0x364147, 0.29, 0.46],
  Floor_MetrologyPad: [0x404b50, 0.43, 0.4],
  Arch_SteelDark: [0x253139, 0.63, 0.46],
  Arch_Bronze: [0xa36236, 0.74, 0.3],
}
export async function stage(canvas: HTMLCanvasElement, asset: Asset) {
  const renderer = new T.WebGLRenderer({ canvas, antialias: true, powerPreference: 'high-performance' })
  renderer.toneMapping = T.ACESFilmicToneMapping
  renderer.toneMappingExposure = 1.02
  const scene = new T.Scene(),
    camera = new T.PerspectiveCamera(34, 1, 0.025, 65)
  const maps: T.Texture[] = []
  const materials = new Set<T.Material>(),
    geometry = new Set<T.BufferGeometry>()
  function dispose(releaseContext = false) {
    scene.traverse((o) => {
      if (o instanceof T.Mesh) {
        geometry.add(o.geometry)
        materials.add(o.material)
      }
    })
    geometry.forEach((g) => g.dispose())
    materials.forEach((m) => m.dispose())
    maps.forEach((m) => m.dispose())
    scene.traverse((o) => {
      if (o instanceof T.DirectionalLight) o.shadow.dispose()
    })
    renderer.dispose()
    if (releaseContext) renderer.forceContextLoss()
  }
  try {
    const t = performance.now()
    const res = await fetch(asset.url)
    if (!res.ok) throw Error('Asset unavailable')
    const bytes = await res.arrayBuffer(),
      fetched = performance.now()
    const { scene: model } = await new GLTFLoader().parseAsync(bytes, '/')
    const decoded = performance.now()
    scene.add(model)
    const rotors: T.Object3D[] = []
    model.traverse((o) => {
      if (o.name.endsWith(asset.rotorSuffix)) rotors.push(o)
      if (!(o instanceof T.Mesh)) return
      const m = o.material as T.MeshStandardMaterial
      const key = m.name.slice(4)
      const [color, metal, rough] = surfaces[key] ?? [0x9aa1a6, 0.82, 0.31]
      m.color.set(color)
      m.metalness = metal
      m.roughness = rough
      if (m instanceof T.MeshPhysicalMaterial) m.anisotropy = 0
      // Procedural stock texture in object space stays registered during rotation.
      const floor = key.startsWith('Floor')
      const brushed = /Steel|Titanium|Alloy|Copper|Bronze/.test(key)
      m.customProgramCacheKey = () => (floor ? 'slab' : brushed ? 'ground' : 'cast')
      m.onBeforeCompile = (shader) => {
        shader.vertexShader =
          'varying vec3 stock;\n' +
          shader.vertexShader.replace(
            '#include <begin_vertex>',
            '#include <begin_vertex>\n stock=position;',
          )
        shader.fragmentShader =
          'varying vec3 stock;\n' +
          shader.fragmentShader.replace(
            '#include <opaque_fragment>',
            `
          vec3 grainPos = floor(stock * ${brushed ? 'vec3(3200.,96.,96.)' : 'vec3(550.)'});
          vec3 seed = fract(grainPos * vec3(.1031,.1030,.0973));
          seed += dot(seed,seed.yzx+33.33);
          float tooth = fract((seed.x+seed.y)*seed.z);
          outgoingLight *= .93 + tooth*.14;
          ${
            floor
              ? `
            float stripe = stock.x + .55*stock.z;
            float gate = smoothstep(-1.8,-1.15,stripe)*(1.-smoothstep(.85,1.5,stripe));
            float mullion = smoothstep(.0,.09,abs(fract(stripe*1.6)-.5));
            float contact = smoothstep(.3,1.35,length(stock.xz*vec2(.37,1.)));
            outgoingLight *= .35+contact*(.65+gate*mullion*vec3(1.55,1.25,.85));
          `
              : ''
          }
          #include <opaque_fragment>`,
          )
      }
      m.side = T.FrontSide
      o.castShadow = !key.startsWith('Arch') && !key.startsWith('Floor')
      o.receiveShadow = true
      if (/Daylight|Skylight/.test(key)) m.emissive.setRGB(0.43, 0.51, 0.56)
      if (/Amber/.test(key)) m.emissive.setRGB(1, 0.24, 0.025)
      if (/Glass/.test(key)) {
        m.transparent = true
        m.opacity = 0.18
      }
    })
    const env = paint(1024, 512, (c) => {
      const g = c.createLinearGradient(0, 0, 0, 512)
      ;['#8e9ead', '#293744', '#10171e', '#52565a', '#17191b'].forEach((v, i) =>
        g.addColorStop(i / 4, v),
      )
      c.fillStyle = g
      c.fillRect(0, 0, 1024, 512)
      for (const x of [40, 245, 590, 865]) {
        c.fillStyle = x === 590 ? '#ffcc95' : '#fff8ed'
        c.fillRect(x, 92, 114, 105)
        c.fillRect(x, 204, 114, 8)
        c.fillRect(x, 312, 110, 10)
      }
      c.fillStyle = '#cee5ff'
      c.fillRect(0, 65, 1024, 15)
    })
    maps.push(env)
    env.mapping = T.EquirectangularReflectionMapping
    scene.environment = env
    scene.environmentIntensity = 1.65
    scene.background = new T.Color(0x182830)
    const sun = new T.DirectionalLight(0xffead2, 3.7)
    sun.position.set(-4, 5, -2)
    renderer.shadowMap.enabled = true
    renderer.shadowMap.autoUpdate = false
    renderer.shadowMap.needsUpdate = true
    sun.castShadow = true
    Object.assign(sun.shadow.camera, { left: -3, right: 3, top: 3, bottom: -3, near: 0.1, far: 14 })
    sun.shadow.camera.updateProjectionMatrix()
    sun.shadow.mapSize.set(1536, 1536)
    sun.shadow.normalBias = 0.003
    sun.shadow.bias = -0.00025
    sun.shadow.radius = 3
    const rim = new T.DirectionalLight(0xc1dfff, 4.6)
    rim.position.set(1, 3, 4)
    scene.add(sun, rim)
    const shade = paint(256, 256, (c) => {
      const g = c.createRadialGradient(128, 128, 0, 128, 128, 128)
      g.addColorStop(0, '#000')
      g.addColorStop(0.48, '#000b')
      g.addColorStop(1, '#0000')
      c.fillStyle = g
      c.fillRect(0, 0, 256, 256)
    })
    maps.push(shade)
    for (const [x, w, d] of [
      [0, 4.2, 1.55],
      [1.25, 1.3, 1.35],
      [-0.67, 1.6, 1.2],
    ] as const) {
      const shadow = new T.Mesh(
        new T.PlaneGeometry(w, d),
        new T.MeshBasicMaterial({ map: shade, transparent: true, depthWrite: false }),
      )
      shadow.rotation.x = -Math.PI / 2
      shadow.position.set(x, 0.032, 0)
      scene.add(shadow)
    }

    const type = paint(3072, 512, (c) => {
      c.fillStyle = '#f2ede1'
      c.font = '900 450px "Manrope Variable",Arial'
      const text = 'MERIDIAN',
        m = c.measureText(text)
      c.scale(3040 / m.width, 490 / m.actualBoundingBoxAscent)
      c.fillText(text, 8, m.actualBoundingBoxAscent + 6)
    })
    maps.push(type)
    const title = new T.Mesh(
      new T.PlaneGeometry(1, 1),
      new T.MeshBasicMaterial({ map: type, transparent: true, toneMapped: false, depthWrite: false }),
    )
    scene.add(title)
    const stats = {
      bytes: bytes.byteLength,
      fetchMs: fetched - t,
      decodeMs: decoded - fetched,
      firstMs: 0,
      calls: 0,
      triangles: 0,
      dpr: 1,
    }
    function resize(limit: number) {
      stats.dpr = Math.min(devicePixelRatio, limit)
      renderer.setPixelRatio(stats.dpr)
      renderer.setSize(canvas.clientWidth, canvas.clientHeight, false)
      camera.aspect = canvas.clientWidth / canvas.clientHeight
    }
    resize(1.5)
    function draw(shot: Shot, opacity: number, angle: number, anchor?: number) {
      const [x, y, z, a, b, c, f] = shot
      camera.position.set(x, y, z)
      camera.lookAt(a, b, c)
      camera.fov =
        (2 *
          Math.atan(
            Math.tan((f * Math.PI) / 360) *
              Math.max(1, (camera.aspect < 0.85 ? 0.52 : 1.53) / camera.aspect),
          ) *
          180) /
        Math.PI
      camera.updateProjectionMatrix()
      rotors.forEach((o) => (o.rotation.x = angle))
      title.visible = opacity > 0.001
      title.material.opacity = opacity
      if (title.visible) {
        const depth = camera.position.length() + 1.18
        const height = 2 * Math.tan((camera.fov * Math.PI) / 360) * depth
        title.quaternion.copy(camera.quaternion)
        title.position.copy(camera.position)
        title.translateZ(-depth)
        title.translateY(height * (camera.aspect < 0.85 ? 0.216 : 0.246))
        title.scale.set(
          height * camera.aspect * 0.845,
          height * Math.min(0.197, camera.aspect * 0.26),
          1,
        )
      }
      renderer.render(scene, camera)
      stats.calls = renderer.info.render.calls
      stats.triangles = renderer.info.render.triangles
      if (!stats.firstMs) stats.firstMs = performance.now() - t
      if (anchor !== undefined) {
        const v = new T.Vector3(anchor, 1.2, -0.11).project(camera)
        return [((1 + v.x) * innerWidth) / 2, ((1 - v.y) * innerHeight) / 2] as const
      }
    }
    return { draw, stats, resize, dispose }
  } catch (e) {
    dispose()
    throw e
  }
}
