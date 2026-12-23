/*
 * Project SENTINEL — KINETIC MATTER Procedural PBR & Shader Suite
 * Generates local, deterministic micro-surface maps and custom GLSL shaders:
 *   - Brushed directional titanium/tungsten bump & roughness maps (512x512)
 *   - Radial concentric lathe-turned steel texture
 *   - Mineral granite speckle bump & roughness maps
 *   - Custom GLSL atmospheric cyclorama dome shader (dithered, zero banding)
 *   - Custom GLSL Fresnel + world-elevation contour blueprint inspection shader
 */
import {
  BackSide, CanvasTexture, Color, DoubleSide, Material, Mesh, MeshPhysicalMaterial,
  MeshStandardMaterial, RepeatWrapping, ShaderMaterial, SRGBColorSpace, type Object3D,
} from 'three'

export type VisualMode = 'solid' | 'cutaway' | 'blueprint'

export interface ProceduralTextures {
  brushedBump: CanvasTexture
  brushedRough: CanvasTexture
  graniteBump: CanvasTexture
  plinthColor: CanvasTexture
  plinthRough: CanvasTexture
  dispose: () => void
}

function hash2d(x: number, y: number, seed = 1337) {
  let h = Math.imul(x, 374761393) ^ Math.imul(y, 668265263) ^ Math.imul(seed, 1442695041)
  h = Math.imul(h ^ (h >>> 13), 1274126177)
  return ((h ^ (h >>> 16)) >>> 0) / 4294967295
}

export function createProceduralTextures(): ProceduralTextures {
  const size = 512

  // 1. Directional Brushed Metal (micro-streaks for titanium & tungsten)
  const brushCanvas = document.createElement('canvas')
  brushCanvas.width = brushCanvas.height = size
  const bCtx = brushCanvas.getContext('2d')!
  const bImg = bCtx.createImageData(size, size)

  const roughCanvas = document.createElement('canvas')
  roughCanvas.width = roughCanvas.height = size
  const rCtx = roughCanvas.getContext('2d')!
  const rImg = rCtx.createImageData(size, size)

  for (let y = 0; y < size; y++) {
    const rowTone = hash2d(1, y, 91) * 0.5 + hash2d(2, y, 173) * 0.5
    const band = Math.sin(y * 0.24) * 0.14 + Math.sin(y * 0.93) * 0.08
    for (let x = 0; x < size; x++) {
      const fine = hash2d(x >> 2, y, 511)
      const micro = hash2d(x, y, 223)
      const h = Math.max(0, Math.min(1, 0.52 + (rowTone - 0.5) * 0.36 + (fine - 0.5) * 0.28 + (micro - 0.5) * 0.08 + band * 0.18))
      const i = (y * size + x) * 4
      const bv = Math.round(h * 255)
      bImg.data[i] = bImg.data[i + 1] = bImg.data[i + 2] = bv
      bImg.data[i + 3] = 255
      // Subtle roughness modulation around base
      const rv = Math.round((0.72 + (h - 0.5) * 0.42) * 255)
      rImg.data[i] = rImg.data[i + 1] = rImg.data[i + 2] = rv
      rImg.data[i + 3] = 255
    }
  }
  bCtx.putImageData(bImg, 0, 0)
  rCtx.putImageData(rImg, 0, 0)

  const brushedBump = new CanvasTexture(brushCanvas)
  brushedBump.wrapS = brushedBump.wrapT = RepeatWrapping
  brushedBump.repeat.set(2, 2)
  brushedBump.anisotropy = 4

  const brushedRough = new CanvasTexture(roughCanvas)
  brushedRough.wrapS = brushedRough.wrapT = RepeatWrapping
  brushedRough.repeat.set(2, 2)
  brushedRough.anisotropy = 4

  // 2. Bead-Blasted Mineral Granite (fine crystalline speckle)
  const granCanvas = document.createElement('canvas')
  granCanvas.width = granCanvas.height = 256
  const gCtx = granCanvas.getContext('2d')!
  const gImg = gCtx.createImageData(256, 256)
  for (let y = 0; y < 256; y++) {
    for (let x = 0; x < 256; x++) {
      const n1 = hash2d(x, y, 701)
      const n2 = hash2d(x >> 1, y >> 1, 907)
      const val = Math.round((0.35 + n1 * 0.42 + n2 * 0.23) * 255)
      const i = (y * 256 + x) * 4
      gImg.data[i] = gImg.data[i + 1] = gImg.data[i + 2] = val
      gImg.data[i + 3] = 255
    }
  }
  gCtx.putImageData(gImg, 0, 0)
  const graniteBump = new CanvasTexture(granCanvas)
  graniteBump.wrapS = graniteBump.wrapT = RepeatWrapping
  graniteBump.repeat.set(6, 6)

  // 3. Exhibition Pedestal Concentric Turned Surface Plate
  const pSize = 512
  const pCanvas = document.createElement('canvas')
  pCanvas.width = pCanvas.height = pSize
  const pCtx = pCanvas.getContext('2d')!
  const prCanvas = document.createElement('canvas')
  prCanvas.width = prCanvas.height = pSize
  const prCtx = prCanvas.getContext('2d')!

  const cx = pSize / 2, cy = pSize / 2
  const bg = pCtx.createRadialGradient(cx, cy, 10, cx, cy, pSize * 0.5)
  bg.addColorStop(0, '#2a3038')
  bg.addColorStop(0.55, '#192028')
  bg.addColorStop(0.88, '#121820')
  bg.addColorStop(1, '#0e1319')
  pCtx.fillStyle = bg
  pCtx.fillRect(0, 0, pSize, pSize)

  prCtx.fillStyle = '#5c5c5c'
  prCtx.fillRect(0, 0, pSize, pSize)

  // Fine lathe rings & subtle architectural degree index ticks
  for (let r = 24; r < pSize * 0.49; r += 3) {
    const shade = 0.02 + hash2d(r, 7, 303) * 0.035
    pCtx.strokeStyle = `rgba(218, 204, 184, ${shade})`
    pCtx.lineWidth = 1
    pCtx.beginPath()
    pCtx.arc(cx, cy, r, 0, Math.PI * 2)
    pCtx.stroke()

    const rg = Math.round(70 + hash2d(r, 11, 505) * 45)
    prCtx.strokeStyle = `rgb(${rg},${rg},${rg})`
    prCtx.beginPath()
    prCtx.arc(cx, cy, r, 0, Math.PI * 2)
    prCtx.stroke()
  }
  // Engraved cardinal datum rings
  for (const r of [145, 208, 240]) {
    pCtx.strokeStyle = 'rgba(208, 192, 170, 0.24)'
    pCtx.lineWidth = 1.2
    pCtx.beginPath()
    pCtx.arc(cx, cy, r, 0, Math.PI * 2)
    pCtx.stroke()
  }
  for (let i = 0; i < 72; i++) {
    const a = (i / 72) * Math.PI * 2
    const major = i % 6 === 0
    const r0 = major ? 212 : 224
    const r1 = 236
    pCtx.strokeStyle = major ? 'rgba(216, 194, 162, 0.42)' : 'rgba(190, 205, 218, 0.16)'
    pCtx.lineWidth = major ? 1.5 : 0.8
    pCtx.beginPath()
    pCtx.moveTo(cx + Math.cos(a) * r0, cy + Math.sin(a) * r0)
    pCtx.lineTo(cx + Math.cos(a) * r1, cy + Math.sin(a) * r1)
    pCtx.stroke()
  }

  const plinthColor = new CanvasTexture(pCanvas)
  plinthColor.colorSpace = SRGBColorSpace
  plinthColor.anisotropy = 4
  const plinthRough = new CanvasTexture(prCanvas)
  plinthRough.anisotropy = 4

  return {
    brushedBump, brushedRough, graniteBump, plinthColor, plinthRough,
    dispose() {
      brushedBump.dispose()
      brushedRough.dispose()
      graniteBump.dispose()
      plinthColor.dispose()
      plinthRough.dispose()
    },
  }
}

/** Generate simple box/planar UVs on merged geometry lacking UVs so micro-detail maps apply cleanly */
function ensureBoxUVs(mesh: Mesh) {
  const geo = mesh.geometry
  if (geo.attributes.uv) return
  const pos = geo.attributes.position
  const norm = geo.attributes.normal
  if (!pos || !norm) return
  const uvs = new Float32Array(pos.count * 2)
  const scale = 1.65
  for (let i = 0; i < pos.count; i++) {
    const x = pos.getX(i), y = pos.getY(i), z = pos.getZ(i)
    const nx = Math.abs(norm.getX(i)), ny = Math.abs(norm.getY(i)), nz = Math.abs(norm.getZ(i))
    if (ny >= nx && ny >= nz) {
      uvs[i * 2] = x * scale
      uvs[i * 2 + 1] = z * scale
    } else if (nx >= nz) {
      uvs[i * 2] = z * scale
      uvs[i * 2 + 1] = y * scale
    } else {
      uvs[i * 2] = x * scale
      uvs[i * 2 + 1] = y * scale
    }
  }
  geo.setAttribute('uv', {
    array: uvs, itemSize: 2, count: pos.count, isBufferAttribute: true,
    needsUpdate: true,
    getX(i: number) { return uvs[i * 2] ?? 0 },
    getY(i: number) { return uvs[i * 2 + 1] ?? 0 },
  } as never)
}

/** Properly assign Three.js BufferAttribute for UVs */
import { Float32BufferAttribute } from 'three'
export function attachProceduralUVs(model: Object3D) {
  model.traverse(obj => {
    if (!(obj instanceof Mesh)) return
    const geo = obj.geometry
    if (geo.attributes.uv) return
    const pos = geo.attributes.position
    const norm = geo.attributes.normal
    if (!pos || !norm) return
    const uvs = new Float32Array(pos.count * 2)
    const scale = 1.75
    for (let i = 0; i < pos.count; i++) {
      const x = pos.getX(i), y = pos.getY(i), z = pos.getZ(i)
      const nx = Math.abs(norm.getX(i)), ny = Math.abs(norm.getY(i)), nz = Math.abs(norm.getZ(i))
      if (ny >= nx && ny >= nz) {
        uvs[i * 2] = x * scale; uvs[i * 2 + 1] = z * scale
      } else if (nx >= nz) {
        uvs[i * 2] = z * scale; uvs[i * 2 + 1] = y * scale
      } else {
        uvs[i * 2] = x * scale; uvs[i * 2 + 1] = y * scale
      }
    }
    geo.setAttribute('uv', new Float32BufferAttribute(uvs, 2))
  })
}
void ensureBoxUVs

/** Upgrade imported GLB materials with micro-detail textures, physical iridescence, and shadows */
export function enhanceKineticMaterials(model: Object3D, textures: ProceduralTextures) {
  attachProceduralUVs(model)
  const visited = new Set<Material>()

  model.traverse(node => {
    if (!(node instanceof Mesh)) return
    const mat = node.material as MeshStandardMaterial | MeshPhysicalMaterial
    const name = mat.name || ''

    node.castShadow = !name.includes('sapphire')
    node.receiveShadow = true

    if (visited.has(mat)) return
    visited.add(mat)

    if (name.includes('champagne_titanium')) {
      mat.color.set('#d2c2aa')
      mat.metalness = 0.92
      mat.roughness = 0.25
      mat.bumpMap = textures.brushedBump
      mat.bumpScale = 0.0028
      mat.roughnessMap = textures.brushedRough
      mat.envMapIntensity = 1.35
      if (mat instanceof MeshPhysicalMaterial) {
        mat.clearcoat = 0.14
        mat.clearcoatRoughness = 0.26
        mat.iridescence = 0.12
        mat.iridescenceIOR = 1.6
      }
    } else if (name.includes('satin_titanium')) {
      mat.color.set('#b4a490')
      mat.metalness = 0.89
      mat.roughness = 0.34
      mat.bumpMap = textures.brushedBump
      mat.bumpScale = 0.0032
      mat.envMapIntensity = 1.25
    } else if (name.includes('brushed_tungsten')) {
      mat.color.set('#3c444e')
      mat.metalness = 0.88
      mat.roughness = 0.31
      mat.bumpMap = textures.brushedBump
      mat.bumpScale = 0.0035
      mat.roughnessMap = textures.brushedRough
      mat.envMapIntensity = 1.4
    } else if (name.includes('petrol_anodized')) {
      mat.color.set('#1f4959')
      mat.metalness = 0.86
      mat.roughness = 0.24
      mat.bumpMap = textures.brushedBump
      mat.bumpScale = 0.002
      mat.envMapIntensity = 1.45
      if (mat instanceof MeshPhysicalMaterial) {
        mat.clearcoat = 0.55
        mat.clearcoatRoughness = 0.18
        mat.iridescence = 0.28
        mat.iridescenceIOR = 1.7
      }
    } else if (name.includes('petrol_deep')) {
      mat.color.set('#16313d')
      mat.metalness = 0.82
      mat.roughness = 0.30
      mat.bumpMap = textures.brushedBump
      mat.bumpScale = 0.0022
      mat.envMapIntensity = 1.25
    } else if (name.includes('violet_pvd')) {
      mat.color.set('#5a4b70')
      mat.metalness = 0.90
      mat.roughness = 0.21
      mat.envMapIntensity = 1.55
      if (mat instanceof MeshPhysicalMaterial) {
        mat.iridescence = 0.85
        mat.iridescenceIOR = 1.95
        mat.clearcoat = 0.45
        mat.clearcoatRoughness = 0.15
      }
    } else if (name.includes('warm_copper')) {
      mat.color.set('#d18757')
      mat.metalness = 0.97
      mat.roughness = 0.20
      mat.envMapIntensity = 1.6
      if (mat instanceof MeshPhysicalMaterial) {
        mat.iridescence = 0.28
        mat.iridescenceIOR = 1.5
      }
    } else if (name.includes('machined_bronze')) {
      mat.color.set('#b48d59')
      mat.metalness = 0.93
      mat.roughness = 0.26
      mat.envMapIntensity = 1.4
    } else if (name.includes('mirror_steel')) {
      mat.color.set('#e6ebf0')
      mat.metalness = 0.98
      mat.roughness = 0.10
      mat.envMapIntensity = 1.55
    } else if (name.includes('ceramic_ball')) {
      mat.color.set('#d2dce3')
      mat.metalness = 0.20
      mat.roughness = 0.06
      mat.envMapIntensity = 1.65
      if (mat instanceof MeshPhysicalMaterial) {
        mat.clearcoat = 1.0
        mat.clearcoatRoughness = 0.03
        mat.iridescence = 0.65
        mat.iridescenceIOR = 1.9
      }
    } else if (name.includes('carbide_dlc')) {
      mat.color.set('#30363f')
      mat.metalness = 0.95
      mat.roughness = 0.17
      mat.envMapIntensity = 1.6
      if (mat instanceof MeshPhysicalMaterial) {
        mat.iridescence = 0.52
        mat.iridescenceIOR = 2.15
      }
    } else if (name.includes('mineral_granite')) {
      mat.color.set('#1e2228')
      mat.metalness = 0.06
      mat.roughness = 0.80
      mat.bumpMap = textures.graniteBump
      mat.bumpScale = 0.008
    } else if (name.includes('sapphire_glass')) {
      mat.color.set('#a8cbd9')
      mat.transparent = true
      mat.opacity = 0.20
      mat.roughness = 0.05
      mat.metalness = 0.08
      mat.depthWrite = false
      mat.side = DoubleSide
      if (mat instanceof MeshPhysicalMaterial) {
        mat.clearcoat = 1.0
        mat.clearcoatRoughness = 0.04
        mat.ior = 1.76
        mat.reflectivity = 0.95
      }
    }
    mat.needsUpdate = true
  })
}

/** Custom GLSL Atmospheric Cyclorama Infinity Dome with subtle film dithering (zero banding) */
export function createCycloramaMaterial() {
  return new ShaderMaterial({
    side: BackSide,
    depthWrite: false,
    uniforms: {
      uTopColor: { value: new Color('#0c121b') },
      uMidColor: { value: new Color('#13222e') },
      uHorizonColor: { value: new Color('#212a36') },
      uWarmGlow: { value: new Color('#5e4332') },
      uVioletHint: { value: new Color('#28223a') },
      uFloorColor: { value: new Color('#090d12') },
    },
    vertexShader: /* glsl */ `
      varying vec3 vWorldPos;
      void main() {
        vec4 wp = modelMatrix * vec4(position, 1.0);
        vWorldPos = wp.xyz;
        gl_Position = projectionMatrix * viewMatrix * wp;
      }
    `,
    fragmentShader: /* glsl */ `
      uniform vec3 uTopColor;
      uniform vec3 uMidColor;
      uniform vec3 uHorizonColor;
      uniform vec3 uWarmGlow;
      uniform vec3 uVioletHint;
      uniform vec3 uFloorColor;
      varying vec3 vWorldPos;

      float hash(vec2 p) {
        return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453123);
      }

      void main() {
        vec3 dir = normalize(vWorldPos);
        float y = dir.y;

        // Vertical architectural sweep
        vec3 col = mix(uFloorColor, uHorizonColor, smoothstep(-0.35, 0.04, y));
        col = mix(col, uMidColor, smoothstep(0.02, 0.36, y));
        col = mix(col, uTopColor, smoothstep(0.32, 0.85, y));

        // Subtle warm champagne-copper horizon bounce behind subject
        vec3 warmDir = normalize(vec3(0.45, 0.14, -0.88));
        float warmLobe = pow(max(dot(dir, warmDir), 0.0), 4.2);
        col += uWarmGlow * warmLobe * 0.42;

        // Subtle cool muted-violet optical wash upper left
        vec3 violetDir = normalize(vec3(-0.68, 0.42, -0.58));
        float violetLobe = pow(max(dot(dir, violetDir), 0.0), 3.0);
        col += uVioletHint * violetLobe * 0.55;

        // Per-pixel dithering kills 8-bit gradient banding
        col += (hash(gl_FragCoord.xy) - 0.5) * 0.008;

        gl_FragColor = vec4(col, 1.0);
      }
    `,
  })
}

/** Custom GLSL Technical Blueprint / X-Ray Fresnel + World-Space Elevation Contour Shader */
export function createBlueprintMaterial(accentHex = '#dcc3a0', baseHex = '#10212d') {
  return new ShaderMaterial({
    transparent: true,
    depthWrite: false,
    side: DoubleSide,
    uniforms: {
      uAccent: { value: new Color(accentHex) },
      uBase: { value: new Color(baseHex) },
      uEdge: { value: new Color('#a8d1e6') },
      uTime: { value: 0 },
    },
    vertexShader: /* glsl */ `
      varying vec3 vNormalW;
      varying vec3 vViewDirW;
      varying vec3 vWorldPos;
      void main() {
        vec4 wp = modelMatrix * vec4(position, 1.0);
        vWorldPos = wp.xyz;
        vNormalW = normalize(mat3(modelMatrix) * normal);
        vViewDirW = normalize(cameraPosition - wp.xyz);
        gl_Position = projectionMatrix * viewMatrix * wp;
      }
    `,
    fragmentShader: /* glsl */ `
      uniform vec3 uAccent;
      uniform vec3 uBase;
      uniform vec3 uEdge;
      uniform float uTime;
      varying vec3 vNormalW;
      varying vec3 vViewDirW;
      varying vec3 vWorldPos;

      void main() {
        float ndv = abs(dot(normalize(vNormalW), normalize(vViewDirW)));
        float fresnel = pow(1.0 - clamp(ndv, 0.0, 1.0), 2.35);

        // Crisp architectural elevation contour lines in world Y
        float contour = abs(fract(vWorldPos.y * 14.0) - 0.5);
        float line = 1.0 - smoothstep(0.0, 0.045, contour);

        // Subtle sweeping inspection scan highlight
        float scan = smoothstep(0.08, 0.0, abs(fract(vWorldPos.y * 0.42 - uTime * 0.08) - 0.5));

        vec3 col = mix(uBase, uEdge, fresnel * 0.92);
        col = mix(col, uAccent, line * 0.36 + scan * 0.38);

        float alpha = clamp(0.11 + fresnel * 0.78 + line * 0.22 + scan * 0.16, 0.0, 0.95);
        gl_FragColor = vec4(col, alpha);
      }
    `,
  })
}
