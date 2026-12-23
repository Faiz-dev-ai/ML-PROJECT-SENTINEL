/*
 * Project SENTINEL — Stage 1 Asset Definitions, Inspection Views & Engineering Annotations
 *
 * Notice: Internal geometry annotations describe illustrative mechanical architecture
 * authored for visual inspection. Only SpindleRotor angular speed maps to live backend
 * `actual_rpm` when a live simulation stream is connected.
 */
import type { VisualMode } from './materials'

export type SubjectId = 'core' | 'machine'

export interface CameraShot {
  id: string
  label: string
  eye: readonly [number, number, number]
  target: readonly [number, number, number]
  fov: number
  mode?: VisualMode
  explode?: number
}

export interface AnnotationSpec {
  id: string
  title: string
  detail: string
  tag: string
  align?: 'left' | 'right'
  position: readonly [number, number, number]
  /** Optional exploded offset multiplier matching its parent assembly */
  explodeVec?: readonly [number, number, number]
}

export const SUBJECTS: Record<SubjectId, {
  id: SubjectId
  code: string
  name: string
  subtitle: string
  assetPath: string
  specLine: string
  defaultMode: VisualMode
  shots: readonly CameraShot[]
  explodeOffsets: Readonly<Record<string, readonly [number, number, number]>>
  annotations: readonly AnnotationSpec[]
}> = {
  core: {
    id: 'core',
    code: 'KSC-01',
    name: 'Kinetic Core',
    subtitle: 'High-speed angular-contact cartridge spindle sculpture',
    assetPath: 'kinetic/sentinel-spindle-core.glb',
    specLine: '12-POLE STATOR · HYBRID CERAMIC BEARINGS · HSK-A63',
    defaultMode: 'solid',
    shots: [
      { id: 'hero', label: 'Hero', eye: [3.25, 0.56, 3.85], target: [-0.36, -0.02, 0.0], fov: 33, mode: 'solid', explode: 0 },
      { id: 'cutaway', label: 'Stator Core', eye: [1.65, 0.42, 1.85], target: [-0.08, 0.34, 0.0], fov: 34, mode: 'cutaway', explode: 0 },
      { id: 'bearing', label: 'Macro Bearing', eye: [1.05, 0.14, 1.25], target: [-0.02, -0.18, 0.0], fov: 32, mode: 'solid', explode: 0.72 },
      { id: 'tooling', label: 'Tooling', eye: [1.22, -0.78, 1.38], target: [-0.02, -0.72, 0.0], fov: 32, mode: 'solid', explode: 0.12 },
      { id: 'rear', label: 'Rear Profile', eye: [-2.65, 0.65, -2.75], target: [0.0, 0.12, 0.0], fov: 35, mode: 'solid', explode: 0 },
    ],
    explodeOffsets: {
      Core_OuterCrown: [0, 0.76, 0],
      Core_BearingUpper: [0, 0.46, 0],
      Core_CoolingJacket: [-0.22, 0.10, -0.48],
      Core_CoolingJacketFront: [0.54, 0.10, 0.72],
      Core_HousingRear: [-0.10, 0.06, -0.24],
      Core_HousingFront: [0.34, 0.06, 0.48],
      Core_StatorWindings: [0, 0.14, 0],
      Core_BearingLower: [0, -0.32, 0],
      Core_TelemetryRing: [0, -0.52, 0],
      Core_NoseFlange: [0, -0.74, 0],
      Core_ColletAndTool: [0, -0.36, 0],
    },
    annotations: [
      {
        id: 'crown',
        tag: '01 · CROWN',
        title: 'Drawbar Mount Flange',
        detail: 'Champagne-anodized titanium crown with 12 counterbored cap screws & coolant ports.',
        align: 'right',
        position: [0.38, 1.12, 0.12],
        explodeVec: [0, 0.76, 0],
      },
      {
        id: 'stator',
        tag: '02 · MOTOR',
        title: '12-Pole Copper Stator',
        detail: 'Laminated core with exposed copper coils & PVD encoder ring. Illustrative interior.',
        align: 'left',
        position: [-0.26, 0.46, 0.24],
        explodeVec: [0, 0.14, 0],
      },
      {
        id: 'bearing',
        tag: '03 · BEARING',
        title: 'Tandem Hybrid Duplex',
        detail: 'Ceramic silicon-nitride spheres seated in chrome angular-contact races.',
        align: 'right',
        position: [0.28, -0.09, 0.18],
        explodeVec: [0, -0.32, 0],
      },
      {
        id: 'tooling',
        tag: '04 · TOOLING',
        title: 'HSK-A63 & Helical Mill',
        detail: 'SpindleRotor binds to live actual_rpm; swept 4-flute DLC carbide end mill.',
        align: 'left',
        position: [-0.20, -0.58, 0.14],
        explodeVec: [0, -0.26, 0],
      },
    ],
  },
  machine: {
    id: 'machine',
    code: 'S-01',
    name: 'Monolith 5X',
    subtitle: 'Architectural mineral-cast 5-axis machining center concept',
    assetPath: 'kinetic/sentinel-s01-machine.glb',
    specLine: 'MINERAL-CAST BASE · SWEPT C-FRAME · TRUNNION CRADLE',
    defaultMode: 'solid',
    shots: [
      { id: 'hero', label: 'Hero', eye: [6.45, 2.85, 7.25], target: [-0.32, 1.50, 0.0], fov: 34, mode: 'solid', explode: 0 },
      { id: 'interior', label: 'Chamber', eye: [1.95, 2.05, 3.65], target: [-0.12, 1.56, 0.05], fov: 38, mode: 'cutaway', explode: 0 },
      { id: 'trunnion', label: 'Impeller', eye: [1.18, 1.85, 1.88], target: [-0.12, 1.28, 0.12], fov: 34, mode: 'cutaway', explode: 0 },
      { id: 'pendant', label: 'Pendant', eye: [3.25, 2.05, 2.95], target: [1.75, 1.72, 1.22], fov: 34, mode: 'solid', explode: 0 },
      { id: 'rear', label: 'Spine', eye: [-5.15, 2.95, -5.25], target: [-0.10, 1.60, -0.15], fov: 36, mode: 'solid', explode: 0 },
    ],
    explodeOffsets: {
      Machine_Canopy: [0, 0.95, -0.45],
      AccessDoors: [0, 0, 1.05],
      Machine_Pendant: [0.85, 0.15, 0.55],
      Machine_SpindleHead: [0, 0.42, 0.25],
      SpindleRotor: [0, 0.42, 0.25],
      Machine_Trunnion: [0, 0.05, 0.65],
    },
    annotations: [
      {
        id: 'canopy',
        tag: '01 · SHROUD',
        title: 'Sculpted Titanium Canopy',
        detail: 'Swept floating acoustic enclosure with recessed petrol-anodized louver bays.',
        align: 'left',
        position: [-1.45, 2.65, 0.42],
        explodeVec: [0, 0.95, -0.45],
      },
      {
        id: 'guideways',
        tag: '02 · COLUMN',
        title: 'Linear Guideways & Screw',
        detail: 'Cantilevered C-frame spine carrying twin chrome rails, petrol carriages and ballscrew.',
        align: 'right',
        position: [0.28, 1.72, -0.42],
      },
      {
        id: 'trunnion',
        tag: '03 · WORKPIECE',
        title: '5-Axis Trunnion & Impeller',
        detail: 'Harmonic-drive rotary cradle displaying an illustrative titanium turbine billet.',
        align: 'left',
        position: [-0.45, 1.32, 0.28],
        explodeVec: [0, 0.05, 0.65],
      },
      {
        id: 'pendant',
        tag: '04 · CONTROL',
        title: 'Swivel Blade Pendant',
        detail: 'Minimal anodized operator blade with knurled jog wheel and anti-glare sapphire pane.',
        align: 'right',
        position: [1.92, 1.92, 1.42],
        explodeVec: [0.85, 0.15, 0.55],
      },
    ],
  },
}
