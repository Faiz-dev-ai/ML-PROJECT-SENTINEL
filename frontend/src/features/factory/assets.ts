import { useEffect, useState } from 'react'
import { Mesh, type Object3D, type Material, type BufferGeometry } from 'three'
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js'

const assetUrl = import.meta.env.BASE_URL + 'factory/sentinel-vmc.glb'
type Asset = { model: Object3D; bytes: number; readyMs: number }
type AssetState = { status: 'loading' } | { status: 'failed'; message: string } | { status: 'ready'; asset: Asset }

export function disposeModel(model: Object3D) {
  const geometry = new Set<BufferGeometry>()
  const materials = new Set<Material>()
  model.traverse(node => {
    if (!(node instanceof Mesh)) return
    geometry.add(node.geometry)
    for (const material of Array.isArray(node.material) ? node.material : [node.material]) materials.add(material)
  })
  geometry.forEach(value => value.dispose())
  materials.forEach(value => value.dispose())
}

export function useMachineAsset(): AssetState {
  const [state, setState] = useState<AssetState>({ status: 'loading' })
  useEffect(() => {
    const controller = new AbortController()
    const started = performance.now()
    const timeout = setTimeout(() => {
      controller.abort()
      setState({ status: 'failed', message: 'Loading the machine asset timed out.' })
    }, 15_000)
    let ownedModel: Object3D | undefined
    void (async () => {
      try {
        const response = await fetch(assetUrl, { signal: controller.signal })
        if (!response.ok) throw new Error('Machine asset returned HTTP ' + response.status + '.')
        const bytes = await response.arrayBuffer()
        const result = await new GLTFLoader().parseAsync(bytes, '')
        if (controller.signal.aborted) { disposeModel(result.scene); return }
        ownedModel = result.scene
        if (!ownedModel.getObjectByName('AccessDoors') || !ownedModel.getObjectByName('SpindleRotor')) {
          throw new Error('The machine asset is missing an inspection assembly.')
        }
        ownedModel.traverse(node => {
          if (node instanceof Mesh) {
            const materials = Array.isArray(node.material) ? node.material : [node.material]
            node.castShadow = !materials.some(material => material.transparent)
            node.receiveShadow = true
          }
        })
        setState({ status: 'ready', asset: { model: ownedModel, bytes: bytes.byteLength, readyMs: performance.now() - started } })
      } catch (error) {
        if (!controller.signal.aborted) setState({ status: 'failed',
          message: error instanceof Error ? error.message : 'The machine asset could not be loaded.' })
      } finally {
        clearTimeout(timeout)
      }
    })()
    return () => { clearTimeout(timeout); controller.abort(); if (ownedModel) disposeModel(ownedModel) }
  }, [])
  return state
}
