/*
 * Project SENTINEL — Architectural Exhibition Studio & Softbox PMREM Lighting
 */
import { useEffect, useLayoutEffect, useMemo } from 'react'
import { useThree } from '@react-three/fiber'
import {
  BackSide, BoxGeometry, CanvasTexture, Color, Mesh, MeshBasicMaterial,
  PMREMGenerator, Scene, SRGBColorSpace,
} from 'three'
import { createCycloramaMaterial, type ProceduralTextures } from './materials'

/** Soft radial studio contact shadow placed beneath hero or machine */
function createContactShadowTexture() {
  const c = document.createElement('canvas')
  c.width = c.height = 512
  const ctx = c.getContext('2d')!
  const g = ctx.createRadialGradient(256, 256, 18, 256, 256, 248)
  g.addColorStop(0, 'rgba(2, 4, 8, 0.78)')
  g.addColorStop(0.32, 'rgba(4, 7, 12, 0.52)')
  g.addColorStop(0.65, 'rgba(6, 10, 16, 0.18)')
  g.addColorStop(1, 'rgba(6, 10, 16, 0.0)')
  ctx.fillStyle = g
  ctx.fillRect(0, 0, 512, 512)
  const tex = new CanvasTexture(c)
  tex.colorSpace = SRGBColorSpace
  return tex
}

export function KineticStudio({ compact, isMachine, textures }: {
  compact: boolean
  isMachine: boolean
  textures: ProceduralTextures
}) {
  const { gl, scene, invalidate } = useThree()
  const cycloramaMat = useMemo(() => createCycloramaMaterial(), [])
  const contactTex = useMemo(() => createContactShadowTexture(), [])

  useEffect(() => () => {
    cycloramaMat.dispose()
    contactTex.dispose()
  }, [cycloramaMat, contactTex])

  // Custom architectural PMREM softbox reflection environment
  useLayoutEffect(() => {
    const studio = new Scene()
    studio.background = new Color('#141c26')
    const box = new BoxGeometry(1, 1, 1)

    const shell = new Mesh(
      box,
      new MeshBasicMaterial({ color: new Color('#1a2430').multiplyScalar(0.9), side: BackSide }),
    )
    shell.scale.setScalar(22)
    studio.add(shell)

    // Large architectural softboxes creating dramatic directional metallic reflections
    const panels: ReadonlyArray<readonly [number, number, number, number, number, number, string, number]> = [
      // Overhead main warm-ivory diffused silk
      [1.8, 7.5, 2.2, 8.2, 0.14, 3.6, '#fff0da', 5.2],
      // Left tall cool-sky architectural strip kicker
      [-8.5, 2.6, 1.4, 0.16, 6.2, 5.8, '#b4d5ee', 4.6],
      // Right crisp warm-champagne / copper rim bounce
      [8.2, 1.8, -2.5, 0.16, 4.8, 4.8, '#e8a878', 4.2],
      // Subtle muted-violet zenith optical fill (triggers thin-film iridescence!)
      [-3.5, 7.2, -5.2, 5.8, 0.16, 3.4, '#8d7ec2', 3.1],
      // Front-low subtle fill card so deep gunmetal creases keep readable detail
      [1.0, -1.2, 9.5, 7.5, 2.8, 0.16, '#dbe5ee', 1.65],
      // Narrow vertical razor highlight strip for crisp chrome cylinder streaks
      [3.8, 3.2, 7.5, 0.42, 6.5, 0.12, '#ffffff', 6.4],
      [-4.2, 2.5, -7.0, 0.48, 5.6, 0.12, '#ffdcb5', 5.8],
    ]

    for (const [x, y, z, w, h, d, color, intensity] of panels) {
      const m = new Mesh(box, new MeshBasicMaterial({ color: new Color(color).multiplyScalar(intensity) }))
      m.position.set(x, y, z)
      m.scale.set(w, h, d)
      studio.add(m)
    }

    const generator = new PMREMGenerator(gl)
    const target = generator.fromScene(studio, 0.035, 0.1, 60, { size: compact ? 128 : 256 })
    const previous = scene.environment
    scene.environment = target.texture
    invalidate()

    box.dispose()
    studio.children.forEach(c => {
      if (c instanceof Mesh && c.material instanceof MeshBasicMaterial) c.material.dispose()
    })
    generator.dispose()

    return () => {
      scene.environment = previous
      target.dispose()
    }
  }, [gl, scene, compact, invalidate])

  const plinthY = isMachine ? -0.025 : -1.30
  const plinthRadius = isMachine ? 3.15 : 1.02

  return <>
    {/* Atmospheric Gradient Cyclorama Infinity Dome */}
    <mesh material={cycloramaMat} scale={[38, 38, 38]} frustumCulled={false}>
      <sphereGeometry args={[1, 48, 32]} />
    </mesh>

    {/* Soft Architectural Exhibition Lighting Rig */}
    <hemisphereLight args={['#c8daec', '#3c3028', 0.58]} />

    {/* Primary Warm Key Light (champagne-ivory) */}
    <directionalLight
      position={[4.8, 7.2, 5.6]}
      color="#ffe7ca"
      intensity={2.45}
      castShadow
      shadow-mapSize={[1024, 1024]}
      shadow-camera-left={isMachine ? -4.5 : -2.4}
      shadow-camera-right={isMachine ? 4.5 : 2.4}
      shadow-camera-top={isMachine ? 5.2 : 3.2}
      shadow-camera-bottom={isMachine ? -2.0 : -2.0}
      shadow-camera-near={0.5}
      shadow-camera-far={24}
      shadow-bias={-0.0002}
      shadow-normalBias={0.02}
    />

    {/* Cool Petrol/Sky Rim Light from left-rear */}
    <directionalLight position={[-6.5, 4.2, -2.5]} color="#9ec4e6" intensity={1.45} />

    {/* Warm Copper Edge Kicker (pulled back to avoid hot specular blowout on canopy) */}
    <pointLight position={[5.6, 2.2, -4.4]} color="#e3a072" intensity={14} distance={15} decay={2} />

    {/* Subtle Violet Top Fill Accent catching chamfered edges */}
    <pointLight position={[-2.6, 4.2, -2.2]} color="#8b7cb8" intensity={10} distance={11} decay={2} />

    {/* Precision Metrology Exhibition Plinth / Surface Plate */}
    <group position={[0, plinthY, 0]}>
      <mesh receiveShadow position={[0, -0.045, 0]}>
        <cylinderGeometry args={[plinthRadius, plinthRadius * 1.045, 0.09, 96]} />
        <meshStandardMaterial
          map={textures.plinthColor}
          roughnessMap={textures.plinthRough}
          metalness={0.58}
          roughness={0.44}
        />
      </mesh>
      {/* Chamfered champagne-titanium datum trim ring */}
      <mesh rotation={[Math.PI / 2, 0, 0]} position={[0, -0.003, 0]}>
        <torusGeometry args={[plinthRadius * 0.996, isMachine ? 0.012 : 0.006, 12, 96]} />
        <meshPhysicalMaterial color="#cbb598" metalness={0.92} roughness={0.22} envMapIntensity={1.5} />
      </mesh>
      {/* Seamless soft radial floor fade (no hard horizon seam!) */}
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, -0.092, 0]}>
        <planeGeometry args={[isMachine ? 20 : 10, isMachine ? 20 : 10]} />
        <meshBasicMaterial map={contactTex} transparent depthWrite={false} opacity={0.52} />
      </mesh>
      {/* Soft radial contact shadow decal directly beneath subject */}
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.002, 0]}>
        <planeGeometry args={[plinthRadius * 2.05, plinthRadius * 2.05]} />
        <meshBasicMaterial map={contactTex} transparent depthWrite={false} opacity={0.82} />
      </mesh>
    </group>
  </>
}
