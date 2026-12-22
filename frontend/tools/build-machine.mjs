/* Original SENTINEL vertical machining center. Dimensions are illustrative metres. */
import { mkdir, writeFile } from 'node:fs/promises'
import {
  BoxGeometry, CylinderGeometry, ExtrudeGeometry, Group, Mesh, MeshStandardMaterial,
  Shape, TorusGeometry, Vector3, CatmullRomCurve3, TubeGeometry,
} from 'three'
import { mergeGeometries, mergeVertices } from 'three/addons/utils/BufferGeometryUtils.js'
import { GLTFExporter } from 'three/addons/exporters/GLTFExporter.js'

// GLTFExporter uses FileReader to assemble binary buffers. No browser or image inputs.
globalThis.FileReader ??= class {
  readAsArrayBuffer(blob) {
    blob.arrayBuffer().then(result => { this.result = result; this.onloadend?.() })
  }
}

const root = new Group()
root.name = 'Sentinel_VMC'
const group = (name, x = 0, y = 0, z = 0) => {
  const node = new Group()
  node.name = name
  node.position.set(x, y, z)
  root.add(node)
  return node
}
const chassis = group('FixedAssembly')
const doors = group('AccessDoors')
const rotor = group('SpindleRotor', -.25, 2.11, .22)
const material = (name, color, metalness, roughness, extra = {}) => {
  const value = new MeshStandardMaterial({ color, metalness, roughness, ...extra })
  value.name = name
  return value
}
const m = {
  enamel: material('Warm powder coat', '#babdbb', .19, .32),
  panel: material('Silk gray powder coat', '#8f999d', .22, .42),
  dark: material('Graphite enamel', '#29313a', .30, .49),
  rubber: material('Elastomer gasket', '#10141a', .04, .78),
  steel: material('Tool steel', '#9daebc', .82, .34),
  chrome: material('Polished tool holder', '#d2d9de', .89, .22),
  interior: material('Chamber liner', '#53606a', .48, .39),
  glass: material('Inspection glazing', '#6a858c', .20, .29, { transparent: true, opacity: .22, depthWrite: false }),
  panelGlass: material('HMI antiglare', '#1a3038', .22, .33),
  display: material('HMI annunciator ink', '#9cbeb3', .05, .75, { emissive: '#385648', emissiveIntensity: .44 }),
  amber: material('Safety ochre', '#d3a353', .12, .47),
  red: material('Emergency stop polymer', '#bb4539', .1, .46),
  white: material('Engineering label stock', '#ccc9be', .06, .73),
  workLight: material('Chamber task-light diffuser', '#ddd3bf', .03, .51, { emissive: '#b9a17c', emissiveIntensity: .85 }),
}
const bevels = new Map()
function beveled(w, h, d, radius) {
  const key = [w, h, d, radius].join('/')
  if (bevels.has(key)) return bevels.get(key)
  const x = w / 2 - radius, y = h / 2 - radius
  const s = new Shape()
  s.moveTo(-x, -y); s.lineTo(x, -y); s.lineTo(x, y); s.lineTo(-x, y); s.closePath()
  const geometry = new ExtrudeGeometry(s, { depth: d - 2 * radius, bevelThickness: radius, bevelSize: radius, bevelSegments: 2, steps: 1, curveSegments: 1 })
  geometry.translate(0, 0, -(d - 2 * radius) / 2)
  bevels.set(key, geometry)
  return geometry
}
function place(g, geometry, mat, x, y, z, rx = 0, ry = 0, rz = 0) {
  const mesh = new Mesh(geometry, mat)
  mesh.position.set(x, y, z); mesh.rotation.set(rx, ry, rz)
  g.add(mesh)
  return mesh
}
function plate(g, mat, x, y, z, w, h, d, r = .012, rx = 0, ry = 0, rz = 0) {
  const radius = Math.min(r, w / 4, h / 4, d / 4)
  return place(g, r === 0 ? bevels.get('box') : beveled(w, h, d, radius),
    mat, x, y, z, rx, ry, rz).scale.set(r === 0 ? w : 1, r === 0 ? h : 1, r === 0 ? d : 1)
}
bevels.set('box', new BoxGeometry(1, 1, 1))
function cylinder(g, mat, x, y, z, top, bottom, length, sides = 24, rx = 0, rz = 0) {
  place(g, new CylinderGeometry(top, bottom, length, sides), mat, x, y, z, rx, 0, rz)
}
function bolt(g, x, y, z, rotated = false) {
  cylinder(g, m.steel, x, y, z, .023, .023, .013, 6, rotated ? 0 : Math.PI / 2, rotated ? Math.PI / 2 : 0)
}
const p = (mat, x, y, z, w, h, d, radius, rx, ry, rz) => plate(chassis, mat, x, y, z, w, h, d, radius, rx, ry, rz)
const d = (mat, x, y, z, w, h, depth, radius) => plate(doors, mat, x, y, z, w, h, depth, radius)

// Leveling shoes and cast base
for (const x of [-1.51, 1.51]) for (const z of [-.99, 1.02]) {
  cylinder(chassis, m.rubber, x, .062, z, .145, .17, .12)
  cylinder(chassis, m.steel, x, .13, z, .08, .08, .10, 12)
}
p(m.dark, 0, .39, 0, 3.62, .54, 2.60, .065)
p(m.rubber, 0, .23, 1.28, 3.34, .11, .10)
p(m.dark, 0, .73, -.01, 3.55, .16, 2.49, .03)
p(m.enamel, -.005, .58, 1.29, 3.37, .36, .12, .039)
p(m.dark, -1.03, .58, 1.355, 1.03, .20, .030)
p(m.panel, -1.03, .58, 1.377, .98, .15, .015)
for (const x of [-1.5, -.56, .1, 1.49]) bolt(chassis, x, .58, 1.389)

// Two-piece roof cowling, bent enclosure and vertical uprights
p(m.enamel, .01, 2.94, -.03, 3.71, .28, 2.61, .055)
p(m.dark, 0, 3.105, -.24, 3.43, .068, 2.20, .02)
p(m.panel, .91, 3.18, -.67, 1.40, .15, .91, .037)
for (let k = 0; k < 8; k++) p(m.rubber, .45 + k * .127, 3.256, -.67, .05, .014, .66, 0)
p(m.enamel, -1.69, 1.80, -.05, .23, 1.97, 2.49, .046)
p(m.enamel, 1.68, 1.80, -.07, .27, 1.97, 2.44, .046)
p(m.panel, 0, 1.83, -1.23, 3.37, 2.13, .18, .037)
for (const side of [-1, 1]) {
  p(m.dark, side * 1.81, 1.81, -.34, .045, 1.55, 1.29, .018)
  p(m.panel, side * 1.837, 1.81, -.34, .048, 1.49, 1.22, .015)
  for (const z of [-.88, .2]) for (const y of [1.15, 2.47]) bolt(chassis, side * 1.869, y, z, true)
  for (let i = 0; i < 10; i++) p(m.rubber, side * 1.865, 2.16 - i * .070, -.38, .017, .028, .73, .002)
  p(m.dark, side * 1.863, 1.24, -.16, .028, .082, .25, .006)
}
p(m.rubber, -.15, 2.833, 1.275, 3.15, .041, .035, 0)
p(m.enamel, -1.53, 1.80, 1.22, .35, 2.01, .32, .049)
p(m.enamel, 1.405, 1.80, 1.20, .70, 2.01, .31, .045)
p(m.dark, -.18, .87, 1.21, 2.39, .23, .22, .026)
p(m.steel, -.18, .95, 1.335, 2.36, .046, .12)

// Chamber, tool head, sheet liner, bellows and T-slot bed
p(m.interior, -.24, 1.78, -1.11, 2.72, 1.88, .075, .02)
for (const x of [-1.44, 1.27]) p(m.interior, x, 1.80, -.04, .065, 1.82, 2.16, .018)
p(m.dark, -.67, 2.718, .67, 1.15, .070, .16, .018)
p(m.workLight, -.67, 2.672, .67, .94, .043, .082, .009)
for (const x of [-.82, .31]) p(m.steel, x, 1.82, -.99, .11, 1.67, .14)
p(m.dark, -.25, 1.90, -.91, .85, 1.64, .12)
for (let i = 0; i < 17; i++) p(m.rubber, -.25, 1.07 + i * .097, -.82, .82, .041, .13)
p(m.panel, -.25, 2.49, -.18, .83, .46, 1.00, .08)
p(m.dark, -.25, 2.28, .21, .63, .21, .56, .041)
p(m.steel, -.25, 2.444, .353, .44, .14, .065)
p(m.amber, -.25, 2.444, .391, .24, .033, .015)
cylinder(chassis, m.steel, -.25, 2.145, .22, .245, .225, .14, 40)
for (let i = 0; i < 6; i++) {
  const a = i * Math.PI / 3
  cylinder(chassis, m.dark, -.25 + .196 * Math.cos(a), 2.066, .22 + .196 * Math.sin(a), .021, .021, .017, 6)
}
place(chassis, new TubeGeometry(new CatmullRomCurve3([
  new Vector3(.81, 2.57, -.54), new Vector3(.64, 2.34, .16), new Vector3(.38, 2.24, .43), new Vector3(.19, 2.08, .47),
]), 18, .034, 8, false), m.dark, 0, 0, 0)
cylinder(chassis, m.amber, .19, 2.064, .47, .047, .031, .089, 12, .31)

cylinder(rotor, m.chrome, 0, -.085, 0, .153, .153, .17, 40)
cylinder(rotor, m.chrome, 0, -.224, 0, .15, .108, .11, 32)
cylinder(rotor, m.dark, 0, -.284, 0, .103, .103, .039, 24)
cylinder(rotor, m.steel, 0, -.366, 0, .07, .07, .137, 28)
for (let i = 0; i < 4; i++) {
  const curve = new CatmullRomCurve3(Array.from({ length: 8 }, (_, j) => {
    const t = j / 7, a = i * Math.PI / 2 + t * 1.18
    return new Vector3(.062 * Math.cos(a), -.310 - t * .111, .062 * Math.sin(a))
  }))
  place(rotor, new TubeGeometry(curve, 10, .012, 6, false), m.dark, 0, 0, 0)
}

p(m.dark, -.2, .99, -.04, 2.63, .20, 2.18, .036)
p(m.interior, -.2, 1.11, -.04, 2.38, .14, 1.65, .032)
for (let i = 0; i < 7; i++) {
  p(m.steel, -.2, 1.204, -.703 + i * .217, 2.27, .054, .173, .006)
  p(m.rubber, -.2, 1.221, -.805 + i * .217, 2.18, .011, .021, 0)
}
p(m.dark, -.25, 1.289, .20, 1.31, .123, .80, .032)
p(m.interior, -.25, 1.363, .20, 1.05, .10, .64, .021)
for (const x of [-.66, .16]) {
  p(m.steel, x, 1.47, .22, .24, .20, .53, .026)
  for (let k = 0; k < 6; k++) p(m.dark, x, 1.574, .019 + k * .076, .18, .015, .017, 0)
}
cylinder(chassis, m.chrome, -.25, 1.51, .22, .29, .30, .25, 48)
for (const y of [1.411, 1.439, 1.468, 1.497]) {
  place(chassis, new TorusGeometry(.298, .0035, 4, 36), m.dark, -.25, y, .22, Math.PI / 2)
}
for (const x of [-.86, .36]) for (const z of [-.111, .54]) {
  cylinder(chassis, m.chrome, x, 1.36, z, .047, .047, .028, 8)
}

// Pair of heavy sliding access doors. Detail camera can remove their entire branch.
for (const x of [-.83, .35]) {
  // Window opening, no backing plate across its center.
  for (const dx of [-.533, .533]) d(m.dark, x + dx, 1.846, 1.337, .094, 1.81, .103)
  d(m.enamel, x, 1.14, 1.36, 1.147, .39, .106, .023)
  d(m.enamel, x, 2.64, 1.36, 1.147, .30, .106, .018)
  d(m.rubber, x, 2.47, 1.398, 1.05, .037, .041)
  d(m.rubber, x, 1.351, 1.398, 1.05, .037, .041)
  d(m.glass, x, 1.91, 1.365, 1.04, 1.10, .021, .003)
}
for (const x of [-.333, -.145]) {
  for (const y of [1.513, 1.817]) d(m.steel, x, y, 1.483, .042, .060, .141, .012)
  d(m.dark, x, 1.665, 1.551, .055, .35, .062, .016)
}
d(m.amber, -.83, 1.14, 1.42, .24, .058, .014, .003)
d(m.dark, .35, 1.14, 1.421, .67, .023, .011, .002)

// Operator HMI, pedestal, stop switch, mode selector and hardware keypad.
p(m.dark, 1.42, 1.46, 1.34, .14, .48, .33, .02)
p(m.dark, 1.43, 1.91, 1.52, .70, .82, .23, .074)
p(m.panel, 1.43, 1.91, 1.64, .63, .76, .048, .013)
p(m.rubber, 1.43, 2.09, 1.67, .545, .338, .039)
p(m.panelGlass, 1.43, 2.09, 1.692, .500, .285, .016)
for (let i = 0; i < 4; i++) {
  p(m.display, 1.30, 2.166 - i * .041, 1.702, .16 - i * .016, .009, .006, 0)
  p(m.display, 1.54, 2.166 - i * .041, 1.702, .10, .009, .006, 0)
}
p(m.display, 1.42, 1.976, 1.702, .413, .009, .006, 0)
for (let i = 0; i < 5; i++) for (let j = 0; j < 3; j++) p(i === 4 && j === 0 ? m.amber : m.dark,
  1.203 + i * .064, 1.845 - j * .046, 1.675, .045, .031, .037, .004)
cylinder(chassis, m.amber, 1.626, 1.748, 1.68, .081, .081, .031, 20, Math.PI / 2)
cylinder(chassis, m.red, 1.626, 1.748, 1.717, .067, .05, .065, 24, Math.PI / 2)
cylinder(chassis, m.steel, 1.618, 1.858, 1.676, .043, .043, .037, 20, Math.PI / 2)
p(m.white, 1.50, .93, 1.362, .19, .074, .012, .004)
for (let k = 0; k < 5; k++) p(m.dark, 1.448 + k * .024, .931, 1.371, .008, .042, .006, 0)

// Unlit stack-light lenses, ornamental only until an approved state mapping exists.
cylinder(chassis, m.dark, 1.45, 3.13, -.47, .056, .075, .13)
cylinder(chassis, m.steel, 1.45, 3.26, -.47, .031, .031, .22)
for (const [index, color] of [m.white, m.amber, m.red].entries()) {
  cylinder(chassis, color, 1.45, 3.412 + index * .094, -.47, .062, .062, .086)
}
cylinder(chassis, m.dark, 1.45, 3.655, -.47, .064, .064, .040)

// Bake each independent assembly by material. Preserve GLTF node pivots and
// share the same vertex buffers across every cloned scene instance.
function bake(node) {
  const byMaterial = new Map()
  for (const mesh of [...node.children]) {
    mesh.updateMatrix()
    const source = mesh.geometry.index ? mesh.geometry.toNonIndexed() : mesh.geometry.clone()
    source.deleteAttribute('uv')
    source.applyMatrix4(mesh.matrix)
    if (!byMaterial.has(mesh.material)) byMaterial.set(mesh.material, [])
    byMaterial.get(mesh.material).push(source)
    node.remove(mesh)
  }
  for (const [mat, geometries] of byMaterial) {
    const merged = mergeGeometries(geometries)
    const mesh = new Mesh(mergeVertices(merged), mat)
    mesh.name = mat.name
    node.add(mesh)
    merged.dispose()
    geometries.forEach(geometry => geometry.dispose())
  }
}
for (const node of root.children) bake(node)
const blob = await new GLTFExporter().parseAsync(root, { binary: true })
const output = new URL('../public/factory/sentinel-vmc.glb', import.meta.url)
await mkdir(new URL('.', output), { recursive: true })
await writeFile(output, Buffer.from(blob))
let meshes = 0, triangles = 0
root.traverse(node => {
  if (node.isMesh) { meshes++; triangles += node.geometry.index.count / 3 }
})
console.log('Sentinel VMC', { bytes: blob.byteLength, meshes, triangles })
