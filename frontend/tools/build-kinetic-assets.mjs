/*
 * Original Project SENTINEL — Stage 1 KINETIC MATTER 3D Assets
 * Reproducible procedural GLB generator for:
 *   1. public/kinetic/sentinel-spindle-core.glb   (KSC-01 Kinetic Spindle Cartridge)
 *   2. public/kinetic/sentinel-s01-machine.glb    (S-01 Monolith 5-Axis Machining Center)
 *
 * Units: illustrative metres (scaled for architectural studio inspection).
 * License: Original work authored in-repo for Project SENTINEL. Zero external assets.
 *
 * Note: Internal components (bearings, stator coils, labyrinth seals, helical flutes)
 * are illustrative mechanical geometry for visual inspection, not independently
 * simulated by the physics backend. Only SpindleRotor orientation binds to actual_rpm.
 */
import { mkdir, writeFile } from 'node:fs/promises'
import {
  BufferAttribute, BufferGeometry, CatmullRomCurve3, CylinderGeometry,
  ExtrudeGeometry, Group, LatheGeometry, MathUtils, Mesh, MeshPhysicalMaterial,
  MeshStandardMaterial, Path, Shape, SphereGeometry, TorusGeometry, TubeGeometry,
  Vector2, Vector3,
} from 'three'
import { mergeGeometries, mergeVertices } from 'three/addons/utils/BufferGeometryUtils.js'
import { GLTFExporter } from 'three/addons/exporters/GLTFExporter.js'

// Polyfill FileReader for Node.js GLTFExporter binary assembly.
globalThis.FileReader ??= class {
  readAsArrayBuffer(blob) {
    blob.arrayBuffer().then(result => { this.result = result; this.onloadend?.() })
  }
}

/* -------------------------------------------------------------------------- */
/*  Shared Material Library (semantic names matched by runtime PBR enhancer)  */
/* -------------------------------------------------------------------------- */
function makeMaterials() {
  const std = (name, color, metalness, roughness, extra = {}) => {
    const mat = new MeshStandardMaterial({ name, color, metalness, roughness, ...extra })
    return mat
  }
  const phys = (name, color, metalness, roughness, extra = {}) => {
    const mat = new MeshPhysicalMaterial({ name, color, metalness, roughness, ...extra })
    return mat
  }
  return {
    titanium: phys('mat_champagne_titanium', '#cbb9a1', 0.91, 0.24, { clearcoat: 0.12, clearcoatRoughness: 0.28 }),
    titaniumSat: phys('mat_satin_titanium', '#afa08e', 0.88, 0.34),
    tungsten: phys('mat_brushed_tungsten', '#373e47', 0.87, 0.30, { clearcoat: 0.08, clearcoatRoughness: 0.35 }),
    gunmetal: std('mat_dark_gunmetal', '#20252c', 0.78, 0.40),
    petrol: phys('mat_petrol_anodized', '#214554', 0.84, 0.25, { clearcoat: 0.42, clearcoatRoughness: 0.20 }),
    petrolDark: phys('mat_petrol_deep', '#162d38', 0.80, 0.32, { clearcoat: 0.28, clearcoatRoughness: 0.25 }),
    violetPvd: phys('mat_violet_pvd', '#524466', 0.89, 0.22, { iridescence: 0.72, iridescenceIOR: 1.9, clearcoat: 0.35 }),
    copper: phys('mat_warm_copper', '#c88052', 0.96, 0.21, { iridescence: 0.22, iridescenceIOR: 1.55 }),
    bronze: phys('mat_machined_bronze', '#a98556', 0.92, 0.27),
    chrome: phys('mat_mirror_steel', '#e0e4e9', 0.98, 0.11),
    steelSat: phys('mat_ground_steel', '#a8b3bc', 0.92, 0.22),
    ceramic: phys('mat_ceramic_ball', '#c9d2d8', 0.18, 0.07, { clearcoat: 1.0, clearcoatRoughness: 0.04, iridescence: 0.55, iridescenceIOR: 1.85 }),
    granite: std('mat_mineral_granite', '#1d2025', 0.08, 0.78),
    rubber: std('mat_elastomer', '#13161b', 0.04, 0.82),
    carbide: phys('mat_carbide_dlc', '#2d323a', 0.94, 0.18, { iridescence: 0.45, iridescenceIOR: 2.1 }),
    sapphire: phys('mat_sapphire_glass', '#8fb2c2', 0.05, 0.05, { transparent: true, opacity: 0.22, roughness: 0.05, metalness: 0.08, depthWrite: false, clearcoat: 1.0 }),
    hmiGlass: phys('mat_hmi_glass', '#111a21', 0.18, 0.09, { clearcoat: 1.0, clearcoatRoughness: 0.06 }),
    hmiAccent: std('mat_hmi_ink', '#dfd0b8', 0.10, 0.55, { emissive: '#cfb792', emissiveIntensity: 0.85 }),
    taskLight: std('mat_task_light', '#f6ead8', 0.05, 0.35, { emissive: '#ffe7c4', emissiveIntensity: 1.6 }),
    laminate: std('mat_silicon_steel', '#2c333b', 0.72, 0.46),
  }
}

/* -------------------------------------------------------------------------- */
/*  Geometry Helpers                                                          */
/* -------------------------------------------------------------------------- */
function place(parent, geometry, material, x = 0, y = 0, z = 0, rx = 0, ry = 0, rz = 0) {
  const mesh = new Mesh(geometry, material)
  mesh.position.set(x, y, z)
  mesh.rotation.set(rx, ry, rz)
  parent.add(mesh)
  return mesh
}

function makeGroup(parent, name, x = 0, y = 0, z = 0) {
  const g = new Group()
  g.name = name
  g.position.set(x, y, z)
  parent.add(g)
  return g
}

function latheProfile(points, segments = 64, phiStart = 0, phiLength = Math.PI * 2) {
  const vecs = points.map(([r, y]) => new Vector2(r, y))
  const geo = new LatheGeometry(vecs, segments, phiStart, phiLength)
  geo.computeVertexNormals()
  return geo
}

function bevelPlate(w, h, d, cornerR = 0.03, bevel = 0.008, curveSegments = 6) {
  const hw = w / 2, hh = h / 2
  const r = Math.min(cornerR, hw * 0.8, hh * 0.8)
  const s = new Shape()
  s.moveTo(-hw + r, -hh)
  s.lineTo(hw - r, -hh)
  s.absarc(hw - r, -hh + r, r, -Math.PI / 2, 0, false)
  s.lineTo(hw, hh - r)
  s.absarc(hw - r, hh - r, r, 0, Math.PI / 2, false)
  s.lineTo(-hw + r, hh)
  s.absarc(-hw + r, hh - r, r, Math.PI / 2, Math.PI, false)
  s.lineTo(-hw, -hh + r)
  s.absarc(-hw + r, -hh + r, r, Math.PI, Math.PI * 1.5, false)
  const depth = Math.max(0.002, d - 2 * bevel)
  const geo = new ExtrudeGeometry(s, {
    depth, bevelEnabled: bevel > 0, bevelThickness: bevel, bevelSize: bevel,
    bevelSegments: 3, curveSegments, steps: 1,
  })
  geo.translate(0, 0, -depth / 2)
  geo.computeVertexNormals()
  return geo
}

function roundedProfileExtrude(pts, depth, bevel = 0.015, bevelSegments = 4, curveSegments = 12) {
  const shape = new Shape()
  shape.moveTo(pts[0][0], pts[0][1])
  for (let i = 1; i < pts.length; i++) shape.lineTo(pts[i][0], pts[i][1])
  shape.closePath()
  const geo = new ExtrudeGeometry(shape, {
    depth: Math.max(0.004, depth - 2 * bevel),
    bevelEnabled: bevel > 0, bevelThickness: bevel, bevelSize: bevel,
    bevelSegments, curveSegments, steps: 1,
  })
  geo.translate(0, 0, -Math.max(0.004, depth - 2 * bevel) / 2)
  geo.computeVertexNormals()
  return geo
}

/** Socket-head cap screw with chamfered collar and recessed hex bore illusion */
function addSocketBolt(parent, matHead, matRecess, x, y, z, rx = 0, ry = 0, rz = 0, scale = 1) {
  const g = new Group()
  g.position.set(x, y, z)
  g.rotation.set(rx, ry, rz)
  g.scale.setScalar(scale)
  // Washer flange
  place(g, new CylinderGeometry(0.022, 0.024, 0.006, 18), matRecess, 0, 0.003, 0)
  // Knurled/beveled cap head
  const cap = latheProfile([
    [0.0, 0.006], [0.017, 0.006], [0.018, 0.009], [0.018, 0.022],
    [0.015, 0.026], [0.009, 0.026], [0.009, 0.017], [0.0, 0.017],
  ], 18)
  place(g, cap, matHead, 0, 0, 0)
  // Hex socket plug bottom
  place(g, new CylinderGeometry(0.0092, 0.0092, 0.004, 6), matRecess, 0, 0.018, 0)
  parent.add(g)
}

/** Flattened bolt group straight into parent for safe baking */
function bakeBoltTo(parent, matHead, matRecess, x, y, z, rx = 0, ry = 0, rz = 0, scale = 1) {
  const g = new Group()
  addSocketBolt(g, matHead, matRecess, 0, 0, 0, 0, 0, 0, 1)
  const temp = new Group()
  temp.position.set(x, y, z)
  temp.rotation.set(rx, ry, rz)
  temp.scale.setScalar(scale)
  temp.add(g.children[0])
  temp.updateMatrixWorld(true)
  for (const child of [...temp.children[0].children]) {
    child.updateMatrixWorld(true)
    const geo = child.geometry.clone()
    geo.applyMatrix4(child.matrixWorld)
    const m = new Mesh(geo, child.material)
    parent.add(m)
  }
}

/** Angular-contact hybrid bearing assembly (outer race, inner race, cage, ceramic balls) */
function addBearing(parent, m, { y = 0, rInner = 0.145, rOuter = 0.275, height = 0.088, balls = 16 }) {
  const rMid = (rInner + rOuter) / 2
  const rBall = (rOuter - rInner) * 0.285
  const h2 = height / 2
  const lip = 0.012

  // Outer grooved race
  const outerPts = [
    [rOuter, -h2 + 0.008], [rOuter - 0.008, -h2], [rMid + rBall * 0.65, -h2],
    [rMid + rBall * 0.65, -h2 + lip], [rMid + rBall * 1.02, -rBall * 0.22],
    [rMid + rBall * 1.02, rBall * 0.22], [rMid + rBall * 0.65, h2 - lip],
    [rMid + rBall * 0.65, h2], [rOuter - 0.008, h2], [rOuter, h2 - 0.008],
    [rOuter, -h2 + 0.008],
  ]
  place(parent, latheProfile(outerPts, 56), m.chrome, 0, y, 0)

  // Inner grooved race
  const innerPts = [
    [rInner, -h2 + 0.008], [rInner + 0.008, -h2], [rMid - rBall * 0.65, -h2],
    [rMid - rBall * 0.65, -h2 + lip], [rMid - rBall * 1.02, -rBall * 0.22],
    [rMid - rBall * 1.02, rBall * 0.22], [rMid - rBall * 0.65, h2 - lip],
    [rMid - rBall * 0.65, h2], [rInner + 0.008, h2], [rInner, h2 - 0.008],
    [rInner, -h2 + 0.008],
  ]
  place(parent, latheProfile(innerPts, 56), m.chrome, 0, y, 0)

  // Machined bronze retainer cage rings + bridge bars
  for (const cy of [-rBall * 0.68, rBall * 0.68]) {
    place(parent, new TorusGeometry(rMid, 0.0085, 8, 56), m.bronze, 0, y + cy, 0, Math.PI / 2)
  }
  const ballGeo = new SphereGeometry(rBall, 20, 14)
  for (let i = 0; i < balls; i++) {
    const a = (i / balls) * Math.PI * 2
    place(parent, ballGeo, m.ceramic, Math.cos(a) * rMid, y, Math.sin(a) * rMid)
    const am = a + Math.PI / balls
    place(parent, new CylinderGeometry(0.0055, 0.0055, rBall * 1.32, 6), m.bronze, Math.cos(am) * rMid, y, Math.sin(am) * rMid)
  }
}

/** True 4-flute swept helical carbide end mill geometry */
function makeHelicalEndMill({ radius = 0.068, length = 0.36, shankLen = 0.09, flutes = 4, turns = 0.82 }) {
  const segU = 64, segV = 48
  const positions = []
  const indices = []

  // Cross-section polar radius with sharp cutting land + smooth gullet scoop
  function fluteRadius(theta, t) {
    const phase = ((theta + t * turns * Math.PI * 2) * flutes) % (Math.PI * 2)
    const p = phase < 0 ? phase + Math.PI * 2 : phase
    const norm = p / (Math.PI * 2)
    // Smooth helical blend: shank stays round, flute depth ramps in smoothly
    const fluteMask = MathUtils.smoothstep(t, 0.0, 0.14)
    const depth = norm < 0.22
      ? 0.0
      : norm < 0.72
        ? Math.sin(((norm - 0.22) / 0.50) * Math.PI) * 0.34
        : 0.0
    const endTaper = t > 0.94 ? MathUtils.lerp(1.0, 0.78, (t - 0.94) / 0.06) : 1.0
    return radius * endTaper * (1.0 - depth * fluteMask)
  }

  for (let iv = 0; iv <= segV; iv++) {
    const v = iv / segV
    const y = -v * length
    for (let iu = 0; iu <= segU; iu++) {
      const u = iu / segU
      const theta = u * Math.PI * 2
      const r = fluteRadius(theta, v)
      positions.push(Math.cos(theta) * r, y, Math.sin(theta) * r)
    }
  }
  const stride = segU + 1
  for (let iv = 0; iv < segV; iv++) {
    for (let iu = 0; iu < segU; iu++) {
      const a = iv * stride + iu
      const b = a + 1
      const c = a + stride
      const d = c + 1
      indices.push(a, c, b, b, c, d)
    }
  }
  // Bottom cap center
  const tipCenterIdx = positions.length / 3
  positions.push(0, -length - 0.012, 0)
  const lastRow = segV * stride
  for (let iu = 0; iu < segU; iu++) {
    indices.push(lastRow + iu, tipCenterIdx, lastRow + iu + 1)
  }
  // Top shank cap
  const topCenterIdx = positions.length / 3
  positions.push(0, shankLen, 0)
  const topRow = positions.length / 3
  for (let iu = 0; iu <= segU; iu++) {
    const theta = (iu / segU) * Math.PI * 2
    positions.push(Math.cos(theta) * radius, shankLen, Math.sin(theta) * radius)
  }
  for (let iu = 0; iu < segU; iu++) {
    indices.push(topRow + iu, topRow + iu + 1, topCenterIdx)
    indices.push(topRow + iu, iu, topRow + iu + 1)
    indices.push(topRow + iu + 1, iu, iu + 1)
  }

  const geo = new BufferGeometry()
  geo.setAttribute('position', new BufferAttribute(new Float32Array(positions), 3))
  geo.setIndex(indices)
  geo.computeVertexNormals()
  return geo
}

/** Bake children of a single group by material, keeping transforms intact */
function bakeGroup(node) {
  node.updateMatrixWorld(true)
  const byMat = new Map()
  const stack = [...node.children]
  for (const child of stack) node.remove(child)

  function collect(obj) {
    if (obj.isMesh) {
      obj.updateMatrixWorld(true)
      const g = obj.geometry.index ? obj.geometry.toNonIndexed() : obj.geometry.clone()
      if (!g.attributes.normal) g.computeVertexNormals()
      // Normalize every vertex normal to avoid GLTFExporter warnings.
      const nAttr = g.attributes.normal
      const v = new Vector3()
      for (let i = 0; i < nAttr.count; i++) {
        v.fromBufferAttribute(nAttr, i)
        if (v.lengthSq() > 1e-10) v.normalize()
        else v.set(0, 1, 0)
        nAttr.setXYZ(i, v.x, v.y, v.z)
      }
      // Drop UVs for clean uniform baking; runtime attaches triplanar / procedural detail maps
      g.deleteAttribute('uv')
      // Compute matrix relative to `node`
      const rel = node.matrixWorld.clone().invert().multiply(obj.matrixWorld)
      g.applyMatrix4(rel)
      const mat = obj.material
      if (!byMat.has(mat)) byMat.set(mat, [])
      byMat.get(mat).push(g)
      return
    }
    for (const c of obj.children) collect(c)
  }
  for (const obj of stack) collect(obj)

  for (const [mat, geos] of byMat) {
    const merged = mergeGeometries(geos, false)
    if (!merged) continue
    // Re-index vertices while preserving distinct sharp normals on machined creases.
    const indexed = mergeVertices(merged, 1e-4)
    merged.dispose()
    const mesh = new Mesh(indexed, mat)
    mesh.name = `${node.name}_${mat.name}`
    node.add(mesh)
    geos.forEach(g => g.dispose())
  }
}

/* -------------------------------------------------------------------------- */
/*  ASSET 1: KSC-01 KINETIC SPINDLE CARTRIDGE (HERO SCULPTURE)                */
/* -------------------------------------------------------------------------- */
function buildSpindleCore() {
  const m = makeMaterials()
  const root = new Group()
  root.name = 'Sentinel_KSC01_Core'

  // 1. Sculpted Upper Crown & Mounting Flange
  const crown = makeGroup(root, 'Core_OuterCrown')
  const crownLathe = latheProfile([
    [0.145, 0.96], [0.22, 0.96], [0.24, 0.99], [0.295, 1.02],
    [0.34, 1.08], [0.355, 1.15], [0.37, 1.17], [0.465, 1.17],
    [0.482, 1.15], [0.482, 1.075], [0.468, 1.06], [0.388, 1.06],
    [0.388, 0.92], [0.37, 0.90], [0.32, 0.90], [0.31, 0.92],
    [0.31, 0.97], [0.20, 0.97], [0.16, 1.04], [0.145, 1.04],
  ], 64)
  place(crown, crownLathe, m.titanium, 0, 0, 0)

  // Upper stepped violet PVD cap collar
  const pvdCap = latheProfile([
    [0.14, 1.05], [0.22, 1.05], [0.235, 1.075], [0.235, 1.145],
    [0.21, 1.175], [0.155, 1.175], [0.14, 1.155],
  ], 48)
  place(crown, pvdCap, m.violetPvd, 0, 0, 0)

  // Hydraulic/air drawbar top dome
  place(crown, latheProfile([
    [0.0, 1.29], [0.065, 1.29], [0.088, 1.275], [0.095, 1.24],
    [0.12, 1.22], [0.135, 1.18], [0.135, 1.15], [0.0, 1.15],
  ], 40), m.tungsten, 0, 0, 0)

  // 12 radial lightening scallops / machined ribs tucked cleanly into upper shoulder
  for (let i = 0; i < 12; i++) {
    const a = (i / 12) * Math.PI * 2
    bakeBoltTo(crown, m.chrome, m.gunmetal, Math.cos(a) * 0.425, 1.168, Math.sin(a) * 0.425, 0, 0, 0, 1.0)
    // Tucked chamfered gusset rib bridging flange to barrel shoulder
    const fin = bevelPlate(0.018, 0.14, 0.058, 0.004, 0.003, 3)
    place(crown, fin, m.tungsten, Math.cos(a + Math.PI / 12) * 0.348, 0.995, Math.sin(a + Math.PI / 12) * 0.348, 0, -(a + Math.PI / 12) + Math.PI / 2, 0)
  }
  // Dual stepped coolant bulkhead connectors
  for (const side of [-1, 1]) {
    const bx = side * 0.30, bz = -0.18
    place(crown, new CylinderGeometry(0.042, 0.048, 0.095, 6), m.bronze, bx, 1.20, bz)
    place(crown, new CylinderGeometry(0.028, 0.028, 0.075, 24), m.copper, bx, 1.26, bz)
    place(crown, new TorusGeometry(0.036, 0.007, 8, 24), m.chrome, bx, 1.23, bz, Math.PI / 2)
  }

  // 2. Helical / Radial Finned Cooling Jacket — Split into Rear & Front Cutaway Sectors!
  // Three.js LatheGeometry phi=0 points along +Z; front viewer looks from +Z/+X.
  const frontHalfAngle = 0.88 // ~100° sweeping cutaway window opening straight toward camera
  const frontStart = -frontHalfAngle * 0.65
  const frontArc = frontHalfAngle * 2.0
  const rearStart = frontStart + frontArc
  const rearArc = Math.PI * 2 - frontArc

  const jacketRear = makeGroup(root, 'Core_CoolingJacket')
  const jacketFront = makeGroup(root, 'Core_CoolingJacketFront')
  const finCount = 22
  const finStart = -0.10, finEnd = 0.84
  for (let i = 0; i < finCount; i++) {
    const t = i / (finCount - 1)
    const y = MathUtils.lerp(finStart, finEnd, t)
    // Sculpted barrel waist silhouette — wider at motor center, gracefully tapered at ends
    const profile = 0.372 + 0.056 * Math.sin(t * Math.PI)
    const thick = (i % 5 === 0) ? 0.020 : 0.013
    const finPts = [
      [0.322, y - thick * 0.5],
      [profile - 0.014, y - thick * 0.5],
      [profile, y - thick * 0.28],
      [profile, y + thick * 0.28],
      [profile - 0.014, y + thick * 0.5],
      [0.322, y + thick * 0.5],
      [0.322, y - thick * 0.5],
    ]
    const mat = (i === 0 || i === finCount - 1 || i === 10 || i === 11)
      ? m.titanium
      : (i % 3 === 0 ? m.petrol : m.tungsten)
    place(jacketRear, latheProfile(finPts, 42, rearStart, rearArc), mat, 0, 0, 0)
    place(jacketFront, latheProfile(finPts, 22, frontStart, frontArc), mat, 0, 0, 0)
  }
  // Copper precision cutaway seam caps along the split edge
  for (const angle of [frontStart, frontStart + frontArc]) {
    place(jacketFront, bevelPlate(0.012, 0.96, 0.075, 0.002, 0.002, 2), m.copper, Math.sin(angle) * 0.365, 0.37, Math.cos(angle) * 0.365, 0, angle, 0)
  }
  // Axial tie-bars sculpted outside the fins (2 on rear, 2 framing front cutaway)
  for (let i = 0; i < 4; i++) {
    const a = (i / 4) * Math.PI * 2 + Math.PI / 4 + 0.35
    const r = 0.432
    const targetGroup = (a > 0 && a < Math.PI * 0.55) ? jacketFront : jacketRear
    place(targetGroup, bevelPlate(0.036, 0.99, 0.055, 0.008, 0.004, 4), m.titaniumSat, Math.sin(a) * r, 0.37, Math.cos(a) * r, 0, a, 0)
    bakeBoltTo(targetGroup, m.chrome, m.gunmetal, Math.sin(a) * (r + 0.024), 0.80, Math.cos(a) * (r + 0.024), Math.PI / 2, 0, -a, 0.72)
    bakeBoltTo(targetGroup, m.chrome, m.gunmetal, Math.sin(a) * (r + 0.024), -0.06, Math.cos(a) * (r + 0.024), Math.PI / 2, 0, -a, 0.72)
  }
  // Twin curved copper oil/coolant feed capillaries sweeping around the jacket rear flanks
  for (const s of [-1, 1]) {
    const curve = new CatmullRomCurve3([
      new Vector3(s * 0.30, 0.90, -0.18),
      new Vector3(s * 0.44, 0.78, -0.26),
      new Vector3(s * 0.48, 0.42, -0.15),
      new Vector3(s * 0.45, 0.06, 0.08),
      new Vector3(s * 0.36, -0.14, 0.14),
    ])
    place(jacketRear, new TubeGeometry(curve, 36, 0.014, 12, false), m.copper, 0, 0, 0)
    for (const pt of [curve.getPoint(0.25), curve.getPoint(0.55), curve.getPoint(0.82)]) {
      place(jacketRear, new SphereGeometry(0.022, 12, 10), m.bronze, pt.x, pt.y, pt.z)
    }
  }

  // 3. Structural Inner Sleeve Split for Cutaway (exact same window as cooling jacket!)
  const housingRear = makeGroup(root, 'Core_HousingRear')
  const housingFront = makeGroup(root, 'Core_HousingFront')

  const sleeveProfile = [
    [0.292, -0.14], [0.330, -0.14], [0.334, -0.12], [0.334, 0.87],
    [0.330, 0.89], [0.292, 0.89], [0.290, 0.87], [0.290, -0.12],
    [0.292, -0.14],
  ]
  place(housingRear, latheProfile(sleeveProfile, 40, rearStart, rearArc), m.gunmetal, 0, 0, 0)
  place(housingFront, latheProfile(sleeveProfile, 22, frontStart, frontArc), m.petrolDark, 0, 0, 0)
  for (const angle of [frontStart, frontStart + frontArc]) {
    place(housingFront, bevelPlate(0.012, 1.01, 0.044, 0.002, 0.002, 2), m.copper, Math.sin(angle) * 0.312, 0.375, Math.cos(angle) * 0.312, 0, angle, 0)
  }

  // 4. 12-Pole Precision Copper Stator Core & Exposed Winding Pack
  const stator = makeGroup(root, 'Core_StatorWindings')
  const toothShape = new Shape()
  toothShape.absarc(0, 0, 0.258, 0, Math.PI * 2, false)
  const slots = 12
  const innerHole = new Path()
  for (let i = 0; i < slots * 4; i++) {
    const a = (i / (slots * 4)) * Math.PI * 2
    const phase = i % 4
    const r = (phase === 1 || phase === 2) ? 0.232 : 0.188
    if (i === 0) innerHole.moveTo(Math.cos(a) * r, Math.sin(a) * r)
    else innerHole.lineTo(Math.cos(a) * r, Math.sin(a) * r)
  }
  innerHole.closePath()
  toothShape.holes.push(innerHole)
  const stackGeo = new ExtrudeGeometry(toothShape, { depth: 0.48, bevelEnabled: true, bevelThickness: 0.006, bevelSize: 0.005, bevelSegments: 2, curveSegments: 64 })
  stackGeo.rotateX(Math.PI / 2)
  stackGeo.translate(0, 0.62, 0)
  place(stator, stackGeo, m.laminate, 0, 0, 0)

  // Precision laminated steel ring grooves + smooth outer retaining bands
  for (let i = 0; i < 11; i++) {
    place(stator, new TorusGeometry(0.260, 0.0038, 6, 64), m.tungsten, 0, 0.16 + i * 0.044, 0, Math.PI / 2)
  }

  // 12 Exposed Sculpted Copper Stator Coil Packs wrapping visibly around the core!
  for (let i = 0; i < slots; i++) {
    const a = (i / slots) * Math.PI * 2 + Math.PI / slots
    const cx = Math.cos(a) * 0.258, cz = Math.sin(a) * 0.258
    // Visible outer copper coil bar seated in axial slot
    place(stator, bevelPlate(0.056, 0.46, 0.046, 0.018, 0.008, 4), m.copper, cx, 0.38, cz, 0, -a + Math.PI / 2, 0)
    // Fine horizontal copper wire wrap rings over each coil bar
    for (let k = -2; k <= 2; k++) {
      place(stator, new TorusGeometry(0.025, 0.005, 6, 16), m.bronze, Math.cos(a) * 0.250, 0.38 + k * 0.095, Math.sin(a) * 0.250, Math.PI / 2)
    }
    // End-turn crowns top and bottom
    place(stator, new TorusGeometry(0.030, 0.020, 12, 20), m.copper, Math.cos(a) * 0.236, 0.65, Math.sin(a) * 0.236, 0, -a, 0)
    place(stator, new TorusGeometry(0.030, 0.020, 12, 20), m.copper, Math.cos(a) * 0.236, 0.11, Math.sin(a) * 0.236, 0, -a, 0)
  }
  // Copper bus-rings & violet PVD optical encoder ring
  place(stator, new TorusGeometry(0.246, 0.016, 12, 64), m.bronze, 0, 0.695, 0, Math.PI / 2)
  place(stator, new TorusGeometry(0.246, 0.016, 12, 64), m.bronze, 0, 0.068, 0, Math.PI / 2)
  place(stator, latheProfile([
    [0.205, 0.72], [0.272, 0.72], [0.278, 0.735], [0.278, 0.785], [0.272, 0.798], [0.205, 0.798], [0.205, 0.72],
  ], 64), m.violetPvd, 0, 0, 0)

  // 5. Upper Hybrid Angular-Contact Bearing (14 ceramic balls)
  const bearingUpper = makeGroup(root, 'Core_BearingUpper')
  addBearing(bearingUpper, m, { y: 0.85, rInner: 0.132, rOuter: 0.278, height: 0.088, balls: 14 })

  // 6. Lower Tandem Duplex Hybrid Bearing Pair + Preload Collar (2 x 16 ceramic balls)
  const bearingLower = makeGroup(root, 'Core_BearingLower')
  addBearing(bearingLower, m, { y: -0.04, rInner: 0.136, rOuter: 0.282, height: 0.088, balls: 16 })
  // Precision petrol-blue preload spacer ring between tandem bearings
  place(bearingLower, latheProfile([
    [0.146, -0.108], [0.270, -0.108], [0.276, -0.098], [0.276, -0.082], [0.146, -0.082],
  ], 56), m.petrol, 0, 0, 0)
  addBearing(bearingLower, m, { y: -0.155, rInner: 0.136, rOuter: 0.282, height: 0.088, balls: 16 })

  // 7. Telemetry Sensor Collar (Illustrative hardware pods — NOT independent simulation)
  const sensorRing = makeGroup(root, 'Core_TelemetryRing')
  place(sensorRing, latheProfile([
    [0.315, -0.255], [0.395, -0.255], [0.408, -0.242], [0.408, -0.195],
    [0.395, -0.180], [0.315, -0.180], [0.315, -0.255],
  ], 64), m.titaniumSat, 0, 0, 0)
  // 3 precision sensor pods spaced 120° apart
  for (let i = 0; i < 3; i++) {
    const a = (i / 3) * Math.PI * 2 + 0.52
    place(sensorRing, bevelPlate(0.056, 0.042, 0.042, 0.008, 0.004, 3), m.gunmetal, Math.cos(a) * 0.415, -0.218, Math.sin(a) * 0.415, 0, -a + Math.PI / 2, 0)
    place(sensorRing, new CylinderGeometry(0.011, 0.011, 0.018, 16), m.copper, Math.cos(a) * 0.438, -0.218, Math.sin(a) * 0.438, 0, -a + Math.PI / 2, Math.PI / 2)
  }

  // 8. Sculpted Machined Spindle Nose Flange & Air-Purge Labyrinth Cap
  const nose = makeGroup(root, 'Core_NoseFlange')
  place(nose, latheProfile([
    [0.145, -0.255], [0.388, -0.255], [0.404, -0.270], [0.404, -0.340],
    [0.365, -0.375], [0.345, -0.440], [0.310, -0.468], [0.220, -0.468],
    [0.205, -0.448], [0.205, -0.385], [0.165, -0.360], [0.145, -0.320],
    [0.145, -0.255],
  ], 64), m.titanium, 0, 0, 0)
  // Machined petrol-blue radial labyrinth ring on underside
  place(nose, latheProfile([
    [0.205, -0.478], [0.285, -0.478], [0.295, -0.468], [0.205, -0.468], [0.205, -0.478],
  ], 56), m.petrol, 0, 0, 0)
  // 12 counterbored nose flange cap screws seated flush on outer bevel step
  for (let i = 0; i < 12; i++) {
    const a = (i / 12) * Math.PI * 2
    bakeBoltTo(nose, m.chrome, m.gunmetal, Math.cos(a) * 0.372, -0.360, Math.sin(a) * 0.372, Math.PI, 0, 0, 0.85)
  }
  // 2 directional copper coolant/air-purge nozzles
  for (const s of [-1, 1]) {
    const nozCurve = new CatmullRomCurve3([
      new Vector3(s * 0.295, -0.455, 0.09),
      new Vector3(s * 0.265, -0.535, 0.08),
      new Vector3(s * 0.195, -0.605, 0.05),
    ])
    place(nose, new TubeGeometry(nozCurve, 18, 0.015, 10, false), m.tungsten, 0, 0, 0)
    place(nose, new CylinderGeometry(0.011, 0.019, 0.045, 16), m.copper, s * 0.180, -0.622, 0.042, 0.25, 0, s * 0.72)
  }

  // 9. ROTATING ASSEMBLY — SpindleRotor (bound to real backend actual_rpm!)
  const rotor = makeGroup(root, 'SpindleRotor')
  // Stepped precision-ground shaft running continuously through the entire cartridge
  const shaftProfile = [
    [0.0, 1.08], [0.092, 1.08], [0.098, 1.06], [0.098, 0.94],
    [0.128, 0.92], [0.130, 0.78], [0.145, 0.76], [0.145, 0.64],
    [0.168, 0.62], [0.168, 0.14], [0.142, 0.12], [0.142, 0.02],
    [0.134, 0.01], [0.134, -0.22], [0.155, -0.24], [0.155, -0.35],
    [0.185, -0.38], [0.185, -0.48], [0.135, -0.48], [0.0, -0.48],
  ]
  place(rotor, latheProfile(shaftProfile, 56), m.chrome, 0, 0, 0)

  // Rotor skew copper bars (squirrel-cage motor illusion)
  for (let i = 0; i < 16; i++) {
    const a0 = (i / 16) * Math.PI * 2
    const curve = new CatmullRomCurve3(Array.from({ length: 8 }, (_, k) => {
      const t = k / 7
      const a = a0 + t * 0.42
      return new Vector3(Math.cos(a) * 0.169, 0.15 + t * 0.46, Math.sin(a) * 0.169)
    }))
    place(rotor, new TubeGeometry(curve, 12, 0.0085, 6, false), m.copper, 0, 0, 0)
  }
  // Copper end-shorting rings on rotor
  place(rotor, new TorusGeometry(0.166, 0.014, 10, 40), m.copper, 0, 0.615, 0, Math.PI / 2)
  place(rotor, new TorusGeometry(0.166, 0.014, 10, 40), m.copper, 0, 0.145, 0, Math.PI / 2)
  // Top stepped locknut collar
  place(rotor, new CylinderGeometry(0.132, 0.132, 0.042, 12), m.petrol, 0, 0.96, 0)
  // Shaft relief groove dark rings
  for (const gy of [0.76, 0.01, -0.23]) {
    place(rotor, new TorusGeometry(0.138, 0.005, 6, 36), m.gunmetal, 0, gy, 0, Math.PI / 2)
  }

  // 10. HSK-A63 Toolholder, ER32 Castellated Nut & 4-Flute Helical Carbide End Mill
  const tooling = makeGroup(rotor, 'Core_ColletAndTool')
  const hskProfile = [
    [0.0, -0.46], [0.195, -0.46], [0.205, -0.47], [0.205, -0.505],
    [0.168, -0.525], [0.205, -0.545], [0.205, -0.578], [0.192, -0.592],
    [0.156, -0.592], [0.132, -0.680], [0.122, -0.700], [0.122, -0.770],
    [0.100, -0.790], [0.0, -0.790],
  ]
  place(tooling, latheProfile(hskProfile, 56), m.chrome, 0, 0, 0)
  // PVD violet gripper accent band inside HSK V-groove
  place(tooling, new TorusGeometry(0.180, 0.010, 8, 48), m.violetPvd, 0, -0.525, 0, Math.PI / 2)
  // Drive keyway lugs on toolholder flange
  for (const side of [-1, 1]) {
    place(tooling, bevelPlate(0.036, 0.044, 0.028, 0.003, 0.002, 2), m.tungsten, side * 0.200, -0.488, 0)
  }
  // ER32 Castellated clamping nut with 6 spanner slots
  place(tooling, latheProfile([
    [0.072, -0.705], [0.130, -0.705], [0.136, -0.715], [0.136, -0.785],
    [0.116, -0.822], [0.076, -0.822], [0.072, -0.812],
  ], 48), m.tungsten, 0, 0, 0)
  for (let i = 0; i < 6; i++) {
    const a = (i / 6) * Math.PI * 2
    place(tooling, bevelPlate(0.024, 0.056, 0.018, 0.002, 0.002, 2), m.gunmetal, Math.cos(a) * 0.132, -0.752, Math.sin(a) * 0.132, 0, -a + Math.PI / 2, 0)
  }
  // Copper precision balance ring on collet nose
  place(tooling, new TorusGeometry(0.100, 0.008, 8, 40), m.copper, 0, -0.818, 0, Math.PI / 2)
  // True 4-flute swept helical carbide end mill
  const mill = makeHelicalEndMill({ radius: 0.068, length: 0.36, shankLen: 0.06, flutes: 4, turns: 0.85 })
  place(tooling, mill, m.carbide, 0, -0.82, 0)

  // Bake each static sub-assembly while keeping SpindleRotor and Core_ColletAndTool cleanly nested
  for (const child of [...root.children]) {
    if (child.name === 'SpindleRotor') {
      // Keep Core_ColletAndTool as separate named child inside SpindleRotor so it explodes independently!
      const toolChild = child.getObjectByName('Core_ColletAndTool')
      if (toolChild) {
        bakeGroup(toolChild)
        child.remove(toolChild)
        bakeGroup(child)
        child.add(toolChild)
      } else {
        bakeGroup(child)
      }
    } else {
      bakeGroup(child)
    }
  }
  return root
}

/* -------------------------------------------------------------------------- */
/*  ASSET 2: S-01 MONOLITH 5-AXIS MACHINING CENTER                            */
/* -------------------------------------------------------------------------- */
function buildMonolithMachine() {
  const m = makeMaterials()
  const root = new Group()
  root.name = 'Sentinel_S01_Monolith'

  // 1. Damped Mineral-Cast Monolith Base & Datum Plinth
  const base = makeGroup(root, 'Machine_Base')
  // Sculpted chamfered lower bed (profile extruded sideways for angled architectural silhouette)
  const bedShape = [
    [-1.42, 0.0], [1.46, 0.0], [1.54, 0.14], [1.54, 0.56],
    [1.36, 0.72], [-1.30, 0.72], [-1.42, 0.52],
  ]
  const bedGeo = roundedProfileExtrude(bedShape, 3.30, 0.045, 4, 12)
  bedGeo.rotateY(-Math.PI / 2) // shape +X maps to +Z (front!)
  place(base, bedGeo, m.granite, 0, 0.08, -0.10)

  // Champagne-titanium floating plinth trim collar around waist
  place(base, bevelPlate(3.26, 0.068, 2.74, 0.06, 0.012, 6), m.titanium, 0, 0.44, -0.02)
  // Recessed dark toe-kick shadow channel
  place(base, bevelPlate(3.02, 0.11, 2.52, 0.05, 0.008, 4), m.rubber, 0, 0.11, -0.04)
  // 4 Machined stainless datum leveling pads
  for (const x of [-1.28, 1.28]) for (const z of [-1.18, 0.96]) {
    place(base, latheProfile([[0, 0], [0.15, 0], [0.14, 0.04], [0.09, 0.06], [0.09, 0.12], [0, 0.12]], 24), m.tungsten, x, 0, z)
    place(base, new TorusGeometry(0.115, 0.010, 8, 24), m.copper, x, 0.052, z, Math.PI / 2)
  }

  // Front recessed chip-collection basin trim
  place(base, bevelPlate(2.15, 0.18, 0.10, 0.02, 0.01, 4), m.petrolDark, -0.12, 0.62, 1.32)
  for (let i = 0; i < 6; i++) {
    place(base, bevelPlate(0.28, 0.022, 0.02, 0.004, 0.002, 2), m.tungsten, -0.92 + i * 0.32, 0.62, 1.37)
  }

  // 2. Sculpted Swept C-Frame Spine Column + Dual Linear Guideways
  // Note: rotateY(-Math.PI / 2) maps shape -X to -Z (REAR spine!) and +X to +Z (FORWARD overhang!)
  const frame = makeGroup(root, 'Machine_Column')
  const cFrameShape = [
    [-1.42, 0.72], [-0.48, 0.72], [-0.48, 1.18], [-0.62, 2.08],
    [-0.46, 2.86], [0.12, 3.04], [0.56, 2.98], [0.60, 2.48],
    [0.10, 2.42], [-0.58, 2.42], [-0.74, 2.18], [-0.74, 1.16],
    [-0.68, 0.90], [-1.38, 0.90],
  ]
  const colGeo = roundedProfileExtrude(cFrameShape, 1.38, 0.055, 4, 14)
  colGeo.rotateY(-Math.PI / 2)
  place(frame, colGeo, m.tungsten, -0.12, 0.0, 0.0)
  // Sculpted champagne-titanium side armor plates flanking the C-column
  for (const s of [-1, 1]) {
    const flankGeo = roundedProfileExtrude([
      [-1.34, 0.86], [-0.56, 0.86], [-0.56, 2.48], [-0.44, 2.84],
      [0.44, 2.88], [0.44, 2.54], [-0.64, 2.50], [-0.78, 2.24],
      [-0.78, 1.18], [-1.32, 1.18],
    ], 0.09, 0.02, 3, 10)
    flankGeo.rotateY(-Math.PI / 2)
    place(frame, flankGeo, m.titanium, -0.12 + s * 0.73, 0.0, 0.0)
  }

  // Dual exposed precision linear guide rails + central ballscrew + pleated way cover
  for (const x of [-0.52, 0.28]) {
    place(frame, bevelPlate(0.068, 1.56, 0.068, 0.008, 0.005, 3), m.chrome, x, 1.66, -0.58)
    // Linear carriage bearing blocks
    for (const cy of [1.28, 1.88]) {
      place(frame, bevelPlate(0.118, 0.19, 0.088, 0.012, 0.006, 3), m.petrol, x, cy, -0.52)
    }
  }
  // Central precision ball screw
  place(frame, new CylinderGeometry(0.036, 0.036, 1.52, 24), m.chrome, -0.12, 1.66, -0.56)
  for (let i = 0; i < 22; i++) {
    place(frame, new TorusGeometry(0.038, 0.005, 6, 24), m.gunmetal, -0.12, 0.96 + i * 0.066, -0.56, Math.PI / 2)
  }
  // Exposed copper lubrication lines descending down column flank
  for (const s of [-1, 1]) {
    const lubCurve = new CatmullRomCurve3([
      new Vector3(-0.12 + s * 0.66, 2.75, -0.32),
      new Vector3(-0.12 + s * 0.74, 2.38, -0.05),
      new Vector3(-0.12 + s * 0.74, 1.72, -0.42),
      new Vector3(-0.12 + s * 0.64, 1.15, -0.52),
    ])
    place(frame, new TubeGeometry(lubCurve, 28, 0.015, 10, false), m.copper, 0, 0, 0)
  }

  // 3. Sculpted Floating Wrap-Around Architectural Canopy Shell (swept open FORWARD!)
  const canopy = makeGroup(root, 'Machine_Canopy')
  for (const s of [-1, 1]) {
    const wallX = s * 1.56
    const sideArch = roundedProfileExtrude([
      [-1.40, 0.72], [1.06, 0.72], [1.18, 1.10], [1.18, 2.38],
      [0.92, 2.94], [0.22, 3.24], [-1.22, 3.24], [-1.42, 2.96],
    ], 0.16, 0.038, 4, 14)
    sideArch.rotateY(-Math.PI / 2)
    place(canopy, sideArch, m.titanium, wallX, 0, -0.08)
    // Recessed petrol-anodized architectural louver inset with crisp bezel & corner bolts
    place(canopy, bevelPlate(0.055, 1.52, 1.28, 0.045, 0.01, 4), m.petrolDark, wallX + s * 0.085, 1.88, -0.34)
    for (let i = 0; i < 8; i++) {
      place(canopy, bevelPlate(0.032, 0.028, 0.98, 0.005, 0.002, 2), m.tungsten, wallX + s * 0.115, 1.42 + i * 0.13, -0.34)
    }
    for (const bz of [-0.88, 0.20]) for (const by of [1.22, 2.54]) {
      bakeBoltTo(canopy, m.chrome, m.gunmetal, wallX + s * 0.118, by, bz, 0, 0, -s * Math.PI / 2, 0.72)
    }
  }
  // Curved overhead roof hood joining left and right arches (open in front!)
  const roofGeo = roundedProfileExtrude([
    [-1.42, 2.92], [-1.18, 3.24], [0.28, 3.24], [0.88, 2.98],
    [1.14, 2.66], [0.98, 2.62], [0.68, 2.86], [0.16, 3.06],
    [-1.24, 3.06], [-1.36, 2.86],
  ], 3.28, 0.035, 4, 14)
  roofGeo.rotateY(-Math.PI / 2)
  place(canopy, roofGeo, m.titanium, 0, 0, -0.08)
  // Upper sculpted acoustic shroud crown in brushed tungsten
  place(canopy, bevelPlate(2.58, 0.16, 1.32, 0.09, 0.028, 6), m.tungsten, 0, 3.31, -0.46)
  // Rear brushed tungsten architectural bulkhead wall
  place(canopy, bevelPlate(3.02, 2.36, 0.18, 0.04, 0.02, 4), m.gunmetal, 0, 1.94, -1.36)
  // Recessed warm architectural task-light strip inside roof brow
  place(canopy, bevelPlate(2.40, 0.042, 0.085, 0.01, 0.004, 3), m.taskLight, -0.10, 2.96, 0.62)

  // 4. Frameless Sapphire Inspection Doors (glides away in Cutaway / Explode!)
  const doors = makeGroup(root, 'AccessDoors')
  for (const s of [-1, 1]) {
    const dx = -0.14 + s * 0.72
    // Minimal thin anodized top & bottom edge rails
    place(doors, bevelPlate(1.36, 0.14, 0.075, 0.018, 0.008, 4), m.tungsten, dx, 0.80, 1.12)
    place(doors, bevelPlate(1.36, 0.12, 0.075, 0.018, 0.008, 4), m.tungsten, dx, 2.74, 1.12)
    // Ultra-clear chamfered sapphire glass leaf
    place(doors, bevelPlate(1.34, 1.82, 0.024, 0.014, 0.004, 3), m.sapphire, dx, 1.77, 1.12)
    // Machined vertical champagne-titanium pull blade
    const pullX = -0.14 + s * 0.14
    place(doors, bevelPlate(0.036, 0.62, 0.068, 0.012, 0.006, 3), m.titanium, pullX, 1.62, 1.21)
    // Copper latch accent inlay
    place(doors, bevelPlate(0.012, 0.16, 0.012, 0.002, 0.001, 2), m.copper, pullX, 1.62, 1.248)
  }

  // 5. 5-Axis Trunnion Rotary Cradle, Precision Platter & Sculpted Titanium Impeller Billet
  const trunnion = makeGroup(root, 'Machine_Trunnion')
  // Side harmonic-drive trunnion stanchions
  for (const s of [-1, 1]) {
    const tx = -0.12 + s * 0.76
    place(trunnion, bevelPlate(0.24, 0.56, 0.64, 0.06, 0.018, 5), m.tungsten, tx, 1.00, 0.12)
    // Circular harmonic drive cap
    place(trunnion, latheProfile([[0, 0], [0.22, 0], [0.22, 0.08], [0.18, 0.12], [0.06, 0.12], [0.06, 0.15], [0, 0.15]], 40), m.petrol, tx + s * 0.14, 1.12, 0.12, 0, 0, -s * Math.PI / 2)
    place(trunnion, new TorusGeometry(0.20, 0.012, 8, 40), m.copper, tx + s * 0.18, 1.12, 0.12, 0, Math.PI / 2, 0)
  }
  // U-shaped cradle bridge
  place(trunnion, bevelPlate(1.36, 0.16, 0.74, 0.05, 0.016, 4), m.tungsten, -0.12, 0.90, 0.12)
  // Precision rotary platter with radial machined grooves
  place(trunnion, latheProfile([
    [0.0, 0.98], [0.46, 0.98], [0.48, 1.00], [0.48, 1.11],
    [0.45, 1.135], [0.0, 1.135],
  ], 64), m.chrome, -0.12, 0, 0.12)
  for (const r of [0.16, 0.28, 0.39]) {
    place(trunnion, new TorusGeometry(r, 0.005, 6, 48), m.gunmetal, -0.12, 1.134, 0.12, Math.PI / 2)
  }
  // Sculpted Titanium Aerospace Impeller Billet fixture (NOT a cylinder!)
  const hubLathe = latheProfile([
    [0.0, 1.14], [0.24, 1.14], [0.24, 1.19], [0.19, 1.24],
    [0.12, 1.38], [0.075, 1.46], [0.0, 1.46],
  ], 48)
  place(trunnion, hubLathe, m.titanium, -0.12, 0, 0.12)
  // 11 swept curved turbine impeller blades!
  for (let i = 0; i < 11; i++) {
    const a = (i / 11) * Math.PI * 2
    const blade = new CatmullRomCurve3([
      new Vector3(Math.cos(a) * 0.22, 1.18, Math.sin(a) * 0.22),
      new Vector3(Math.cos(a + 0.34) * 0.165, 1.29, Math.sin(a + 0.34) * 0.165),
      new Vector3(Math.cos(a + 0.62) * 0.092, 1.43, Math.sin(a + 0.62) * 0.092),
    ])
    place(trunnion, new TubeGeometry(blade, 14, 0.014, 6, false), m.steelSat, -0.12, 0, 0.12)
  }
  // 4 Precision low-profile fixture toe clamps around platter
  for (let i = 0; i < 4; i++) {
    const a = (i / 4) * Math.PI * 2 + Math.PI / 4
    place(trunnion, bevelPlate(0.11, 0.048, 0.055, 0.008, 0.004, 3), m.petrol, -0.12 + Math.cos(a) * 0.31, 1.16, 0.12 + Math.sin(a) * 0.31, 0, -a, 0)
    bakeBoltTo(trunnion, m.chrome, m.gunmetal, -0.12 + Math.cos(a) * 0.34, 1.185, 0.12 + Math.sin(a) * 0.34, 0, 0, 0, 0.68)
  }

  // 6. Cantilevered Ultra-Thin Operator Blade Pendant (nested in local rotated group!)
  const pendant = makeGroup(root, 'Machine_Pendant')
  const armCurve = new CatmullRomCurve3([
    new Vector3(1.56, 2.34, 0.56),
    new Vector3(1.88, 2.28, 0.98),
    new Vector3(1.88, 1.98, 1.24),
  ])
  place(pendant, new TubeGeometry(armCurve, 22, 0.042, 14, false), m.tungsten, 0, 0, 0)
  // Local rotated blade assembly guarantees every glass pane, line, dial & stop sits flush!
  const blade = new Group()
  blade.position.set(1.88, 1.72, 1.28)
  blade.rotation.set(0, -0.26, 0)
  pendant.add(blade)
  place(blade, bevelPlate(0.68, 0.96, 0.088, 0.055, 0.016, 5), m.titanium, 0, 0, 0)
  place(blade, bevelPlate(0.58, 0.54, 0.018, 0.024, 0.004, 4), m.hmiGlass, 0, 0.14, 0.048)
  for (let i = 0; i < 4; i++) {
    const lw = 0.34 - i * 0.05
    place(blade, bevelPlate(lw, 0.010, 0.006, 0.001, 0, 1), m.hmiAccent, -0.20 + lw / 2, 0.28 - i * 0.06, 0.060)
  }
  place(blade, new CylinderGeometry(0.082, 0.088, 0.040, 36), m.tungsten, -0.11, -0.28, 0.058, Math.PI / 2)
  place(blade, new TorusGeometry(0.084, 0.008, 8, 36), m.copper, -0.11, -0.28, 0.078)
  place(blade, new CylinderGeometry(0.044, 0.044, 0.026, 24), m.gunmetal, 0.16, -0.28, 0.052, Math.PI / 2)
  place(blade, new CylinderGeometry(0.034, 0.030, 0.040, 24), m.copper, 0.16, -0.28, 0.070, Math.PI / 2)

  // 7. Mounted Precision Spindle Head & Actual-RPM Rotating SpindleRotor!
  const spindleHead = makeGroup(root, 'Machine_SpindleHead')
  // Sculpted spindle carrier housing sliding on the dual guideways
  place(spindleHead, bevelPlate(0.68, 0.62, 0.78, 0.06, 0.022, 5), m.tungsten, -0.12, 2.48, -0.12)
  place(spindleHead, bevelPlate(0.56, 0.20, 0.22, 0.025, 0.01, 4), m.titanium, -0.12, 2.66, 0.24)
  // Compact finned spindle cartridge jacket
  for (let i = 0; i < 8; i++) {
    place(spindleHead, latheProfile([[0.17, 1.94 + i * 0.048], [0.24, 1.94 + i * 0.048], [0.24, 1.964 + i * 0.048], [0.17, 1.964 + i * 0.048]], 48), i % 3 === 0 ? m.petrol : m.titaniumSat, -0.12, 0, 0.12)
  }
  place(spindleHead, latheProfile([[0.14, 1.88], [0.22, 1.88], [0.23, 1.90], [0.23, 1.94], [0.14, 1.94]], 48), m.titanium, -0.12, 0, 0.12)
  // Dual copper coolant nozzles aimed at the impeller
  for (const s of [-1, 1]) {
    place(spindleHead, new CylinderGeometry(0.012, 0.018, 0.14, 12), m.copper, -0.12 + s * 0.18, 1.84, 0.24, 0.35, 0, s * 0.45)
  }

  // Exact SpindleRotor pivot aligned directly above the impeller center (-0.12, 1.88, 0.12)!
  const rotor = makeGroup(root, 'SpindleRotor', -0.12, 1.88, 0.12)
  place(rotor, latheProfile([
    [0, 0.02], [0.135, 0.02], [0.135, -0.06], [0.112, -0.08],
    [0.135, -0.10], [0.135, -0.13], [0.095, -0.18], [0.082, -0.26], [0, -0.26],
  ], 48), m.chrome, 0, 0, 0)
  place(rotor, new TorusGeometry(0.118, 0.008, 8, 40), m.violetPvd, 0, -0.08, 0, Math.PI / 2)
  place(rotor, new CylinderGeometry(0.086, 0.072, 0.085, 24), m.tungsten, 0, -0.23, 0)
  place(rotor, makeHelicalEndMill({ radius: 0.042, length: 0.22, shankLen: 0.04, flutes: 4, turns: 0.8 }), m.carbide, 0, -0.26, 0)

  for (const child of [...root.children]) {
    bakeGroup(child)
  }
  return root
}

/* -------------------------------------------------------------------------- */
/*  Export Both Assets & Report Exact Geometry Statistics                     */
/* -------------------------------------------------------------------------- */
async function exportAsset(root, fileName) {
  const exporter = new GLTFExporter()
  const blob = await exporter.parseAsync(root, { binary: true })
  const outUrl = new URL(`../public/kinetic/${fileName}`, import.meta.url)
  await mkdir(new URL('.', outUrl), { recursive: true })
  await writeFile(outUrl, Buffer.from(blob))
  let meshes = 0, triangles = 0
  const groups = []
  root.traverse(obj => {
    if (obj.isGroup && obj !== root) groups.push(obj.name)
    if (obj.isMesh) {
      meshes++
      const count = obj.geometry.index ? obj.geometry.index.count : obj.geometry.attributes.position.count
      triangles += count / 3
    }
  })
  console.log(`Built ${fileName}:`, {
    KiB: Math.round(blob.byteLength / 1024),
    meshes,
    triangles: Math.round(triangles),
    assemblies: groups,
  })
}

await exportAsset(buildSpindleCore(), 'sentinel-spindle-core.glb')
await exportAsset(buildMonolithMachine(), 'sentinel-s01-machine.glb')
