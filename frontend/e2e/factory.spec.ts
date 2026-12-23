import { generationHeader } from './generation'
import { expect, test, type Page } from '@playwright/test'
import { mkdir } from 'node:fs/promises'
import { PerspectiveCamera, Vector3 } from 'three'
import { cameraPreset, placeMachines } from '../src/features/factory/bindings'

const origin = process.env.PLAYWRIGHT_BACKEND_URL ?? 'http://127.0.0.1:8765'
const folder = 'test-results-factory/visual'
const view = (page: Page) => page.getByRole('region', { name: 'Factory viewport' })
async function capture(page: Page, name: string, viewportOnly = false) {
  await mkdir(folder, { recursive: true })
  await page.evaluate(async () => { await document.fonts.ready; window.scrollTo(0, 0) })
  const path = folder + '/' + name + '.png'
  if (viewportOnly) await view(page).screenshot({ path, animations: 'disabled' })
  else await page.screenshot({ path, animations: 'disabled', fullPage: true })
}
async function ready(page: Page) {
  await expect(page.getByRole('button', { name: 'Factory wide' })).toBeVisible({ timeout: 18_000 })
}

test('renders live machine bays, inspection cameras, orbit and reduced profile', async ({ page, request }) => {
  const errors: string[] = []
  let sockets = 0
  const fetched: string[] = []
  page.on('pageerror', e => errors.push(e.message))
  page.on('request', request => fetched.push(request.url()))
  page.on('websocket', () => sockets++)
  const response = await request.get(origin + '/api/v1/machines')
  expect(response.ok()).toBe(true)
  const identifiers = (await response.json() as { observation: { machine_id: string } }[]).map(m => m.observation.machine_id).sort()
  await page.goto('/#/overview')
  await expect(page.getByRole('heading', { name: 'Factory overview' })).toBeVisible()
  expect(fetched.some(url => url.endsWith('.glb'))).toBe(false)
  expect(fetched.some(url => /\/assets\/factory-[^/]+\.js$/.test(url))).toBe(false)
  const milestone = performance.now()
  await page.getByRole('link', { name: 'Factory', exact: true }).click()
  await ready(page)
  console.log('Route click to first factory frame (ms):', Math.round(performance.now() - milestone))
  await expect.poll(() => page.locator('[data-machine-id]').evaluateAll(nodes => nodes.map(node => node.getAttribute('data-machine-id')).sort())).toEqual(identifiers)
  expect(sockets).toBe(1)
  await capture(page, 'factory-website')
  await capture(page, 'factory-wide', true)
  // Project a known enclosure point from the same initial wide pose and exercise the canvas raycast.
  const bays = placeMachines(identifiers.map(machine_id => ({ machine_id })))
  const wideCanvas = view(page).locator('canvas')
  await wideCanvas.scrollIntoViewIfNeeded()
  const box = (await wideCanvas.boundingBox())!
  const aspect = box.width / box.height
  const pose = cameraPreset('wide', bays, aspect)
  const projection = new PerspectiveCamera(pose.fov, aspect, .07, 94)
  projection.position.set(...pose.eye)
  projection.lookAt(...pose.target)
  projection.updateMatrixWorld()
  const hit = new Vector3(...bays[0]!.position).add(new Vector3(0, 1.6, .65)).project(projection)
  await page.mouse.move(box.x + box.width * (1 + hit.x) / 2, box.y + box.height * (1 - hit.y) / 2)
  await expect(view(page).getByText('SELECT MACHINE')).toBeVisible()
  await page.mouse.down()
  await page.mouse.up()
  await expect(page.getByRole('region', { name: 'Selected machine details' })).toContainText(identifiers[0]!)
  await page.getByRole('region', { name: 'Discovered factory machines' }).getByRole('button', { name: 'Deselect machine' }).click()
  await page.getByRole('button', { name: 'Measure render' }).click()
  const stats = page.getByLabel('Rendering measurements')
  await expect(stats).toContainText('Standard')
  console.log('Desktop', (await stats.innerText()).replaceAll('\n', ' | '))
  await page.getByRole('button', { name: 'Machine exterior' }).click()
  await capture(page, 'machine-exterior', true)
  await page.getByRole('button', { name: 'Spindle detail' }).click()
  await expect(page.getByText('ILLUSTRATIVE CUTAWAY')).toBeVisible()
  await capture(page, 'mechanical-detail', true)
  await page.getByRole('region', { name: 'Factory viewport' }).scrollIntoViewIfNeeded()
  const bounds = (await view(page).boundingBox())!
  await page.mouse.move(bounds.x + bounds.width / 2, bounds.y + bounds.height / 2)
  await page.mouse.down()
  await page.mouse.move(bounds.x + bounds.width / 2 - 56, bounds.y + bounds.height / 2 - 11, { steps: 6 })
  await page.mouse.up()
  await capture(page, 'alternative-angle', true)
  await page.getByRole('button', { name: 'Overview', exact: true }).click()
  await capture(page, 'operational-overview', true)
  await page.setViewportSize({ width: 390, height: 844 })
  await page.emulateMedia({ reducedMotion: 'reduce' })
  await page.getByRole('button', { name: 'Factory wide' }).click()
  await page.getByRole('button', { name: 'Measure render' }).click()
  await expect(stats).toContainText('Reduced')
  console.log('Reduced', (await stats.innerText()).replaceAll('\n', ' | '))
  expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(1)
  await capture(page, 'mobile-reduced', true)
  await page.getByRole('navigation', { name: 'Operations navigation' }).getByRole('link', { name: 'Overview', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Factory overview' })).toBeVisible()
  await expect(page.locator('canvas')).toHaveCount(0)
  expect(sockets).toBe(1)
  expect(errors).toEqual([])
})

test('keeps navigation usable when WebGL 2 is unavailable', async ({ page }) => {
  await page.addInitScript(() => {
    const original = HTMLCanvasElement.prototype.getContext
    HTMLCanvasElement.prototype.getContext = function(this: HTMLCanvasElement, type: string, ...args: unknown[]) {
      if (type === 'webgl2') return null
      return Reflect.apply(original, this, [type, ...args])
    } as typeof original
  })
  await page.goto('/#/factory')
  await expect(page.getByRole('heading', { name: 'Factory view unavailable' })).toBeVisible()
  await page.getByRole('region', { name: 'Discovered factory machines' }).locator('li').first().getByRole('button').click()
  await expect(page.getByRole('region', { name: 'Selected machine details' })).toBeVisible()
  await page.getByRole('link', { name: 'Open machine inspector', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Machine inspector' })).toBeVisible()
})

test('reports a missing GLB and can retry the local asset', async ({ page }) => {
  await page.route('**/sentinel-vmc.glb', route => route.fulfill({ status: 503 }))
  await page.goto('/#/factory')
  await expect(page.getByRole('heading', { name: 'Factory view unavailable' })).toBeVisible()
  await expect(page.getByText(/Machine asset returned HTTP 503/)).toBeVisible()
  await page.unroute('**/sentinel-vmc.glb')
  await page.getByRole('button', { name: 'Retry 3D view' }).click()
  await ready(page)
})

test('drives selected spindle from live playback and runs an acknowledged progressive demonstration', async ({ page, request }) => {
  test.setTimeout(80_000)
  const errors: string[] = []
  page.on('pageerror', error => errors.push(error.message))
  page.on('crash', () => console.log('Chrome page crashed during the factory workflow.'))
  const original = await request.get(origin + '/api/v1/scheduler')
  const firstGeneration = (await original.json()).generation as string
  await page.goto('/')
  await ready(page)
  const roster = page.getByRole('region', { name: 'Discovered factory machines' })
  const first = roster.locator('li').first()
  const id = (await first.getAttribute('data-machine-id'))!
  const machineName = await first.getByRole('button').innerText()
  await first.getByRole('button').focus()
  await page.keyboard.press('Enter')
  const selected = page.getByRole('region', { name: 'Selected machine details' })
  await expect(selected.getByRole('heading', { name: machineName })).toBeVisible()
  await expect(selected.getByRole('region', { name: 'Machine telemetry' }).getByText('— unavailable').first()).toBeVisible()
  await page.getByRole('button', { name: 'Mechanical inspection' }).click()
  await page.getByRole('button', { name: 'Spindle detail' }).click()
  await expect(page.getByRole('button', { name: 'Spindle detail' })).toHaveAttribute('aria-pressed', 'true')

  await selected.getByRole('button', { name: 'Start machine' }).click()
  await expect(selected.getByText('Running', { exact: true })).toBeVisible()
  const playback = page.getByRole('region', { name: 'Factory playback' })
  await playback.getByRole('button', { name: 'Play', exact: true }).click()
  const telemetryRPM = async () => {
    const result = await request.get(origin + '/api/v1/machines/' + id)
    return ((await result.json()).observation.state.actual_rpm) as number
  }
  await expect.poll(telemetryRPM).toBeGreaterThan(400)
  const canvas = view(page).locator('canvas')
  await canvas.scrollIntoViewIfNeeded()
  const initial = await canvas.screenshot()
  const active = await canvas.screenshot()
  expect(active.equals(initial)).toBe(false)

  await selected.getByLabel('Commanded speed (RPM)').fill('1800')
  await selected.getByLabel('Requested load (%)').fill('55')
  await selected.getByRole('button', { name: 'Apply controls' }).click()
  await expect(selected.getByRole('status')).toContainText('Backend accepted')
  await expect.poll(telemetryRPM).toBeGreaterThan(1500)
  await playback.getByRole('button', { name: 'Pause', exact: true }).click()
  await expect(view(page).getByText('Playback paused · motion held')).toBeVisible()
  const still = await canvas.screenshot()
  expect((await canvas.screenshot()).equals(still)).toBe(true)
  await playback.getByText('Playback settings').click()
  await playback.getByLabel('Manual step (s)').fill('1')
  await playback.getByRole('button', { name: 'Advance simulation' }).click()
  await expect(playback.getByText('Manual step accepted.')).toBeVisible()
  await playback.getByLabel('Playback speed (×)').fill('8')
  await playback.getByRole('button', { name: 'Apply speed' }).click()
  await expect(playback.getByText('Playback speed accepted.')).toBeVisible()
  await playback.getByRole('button', { name: 'Resume', exact: true }).click()
  await page.getByRole('button', { name: 'Measure render' }).click()
  await expect(page.getByLabel('Rendering measurements')).toContainText('FPS observed', { timeout: 18_000 })
  console.log('Active spindle rendering:', (await page.getByLabel('Rendering measurements').innerText()).replaceAll('\n', ' | '))
  await selected.getByRole('button', { name: 'Stop machine' }).click()
  await page.getByRole('button', { name: 'Confirm stop' }).click()
  await expect(selected.getByText('Stopping', { exact: true })).toBeVisible()
  await expect.poll(telemetryRPM).toBeLessThan(400)
  await playback.getByRole('button', { name: 'Pause', exact: true }).click()
  await playback.getByRole('button', { name: 'Reset simulation' }).click()
  await page.getByRole('button', { name: 'Confirm reset' }).click()
  await expect(selected).toHaveCount(0)
  const reset = await request.get(origin + '/api/v1/scheduler')
  expect((await reset.json()).generation).not.toBe(firstGeneration)

  await first.getByRole('button').click()
  await page.getByText('Guided demonstration', { exact: true }).click()
  await page.getByRole('combobox', { name: 'Scenario', exact: true }).selectOption('rotation', { timeout: 5000 })
  await page.getByRole('button', { name: 'Review demonstration' }).click()
  const dialog = page.getByRole('dialog')
  await expect(dialog.getByRole('button', { name: 'Cancel' })).toBeFocused()
  await expect(dialog).toContainText('progression 0.025')
  await dialog.getByRole('button', { name: 'Launch demonstration' }).click()
  await expect(page.getByRole('list', { name: 'Accepted demonstration steps' }).getByRole('listitem')).toHaveText(
    ['Control settings', 'Fault scheduled', 'Machine started', 'Playback started'])
  await expect(selected.getByText('Active fault', { exact: true })).toBeVisible({ timeout: 8000 })
  const waitUntil = (await (await request.get(origin + '/api/v1/scheduler')).json()).simulation_time + 14
  await expect.poll(async () => (await (await request.get(origin + '/api/v1/scheduler')).json()).simulation_time, { timeout: 12_000 })
    .toBeGreaterThanOrEqual(waitUntil)
  await expect.poll(telemetryRPM).toBeLessThan(1420)
  await playback.getByRole('button', { name: 'Pause', exact: true }).click()
  await selected.getByText('Intelligence · Unconfigured', { exact: true }).click()
  await expect(selected.getByText('No prediction received', { exact: false })).toBeVisible()
  await capture(page, 'stage-b-fault-telemetry')
  await selected.getByRole('link', { name: 'Faults and maintenance for this machine' }).click()
  await expect(page.getByLabel('Scenario machine')).toHaveValue(id)
  await expect(page.locator('canvas')).toHaveCount(0)
  expect(errors).toEqual([])
})

test('offers touch controls and suspends visual spindle motion under reduced motion', async ({ browser }) => {
  const page = await browser.newPage({ viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true, reducedMotion: 'reduce' })
  try {
    await page.goto('/')
    await ready(page)
    const roster = page.getByRole('region', { name: 'Discovered factory machines' })
    const entry = roster.locator('li').last()
    await entry.getByRole('button').tap()
    await expect(entry.getByRole('button')).toHaveAttribute('aria-pressed', 'true')
    await expect(view(page).getByText('Reduced motion · spindle held')).toBeVisible()
    await expect(page.getByRole('region', { name: 'Selected machine details' })).toBeVisible()
    expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(1)
    await roster.getByRole('button', { name: 'Deselect machine' }).tap()
    await expect(page.getByRole('region', { name: 'Selected machine details' })).toHaveCount(0)
  } finally { await page.close() }
})

test('prevents duplicate demonstration launch and cancels after an acknowledged in-flight command', async ({ page, request }) => {
  expect((await request.post(origin + '/api/v1/simulation/reset', { headers: await generationHeader(request, origin) })).ok()).toBe(true)
  await page.goto('/')
  await expect(page.getByText('Stream connected', { exact: true })).toBeVisible()
  const machine = page.getByRole('region', { name: 'Discovered factory machines' }).locator('li').last()
  await expect(machine.getByText('Offline', { exact: true })).toBeVisible()
  const id = (await machine.getAttribute('data-machine-id'))!
  let calls = 0
  let release!: () => void
  const released = new Promise<void>(resolve => { release = resolve })
  const handler = async (route: import('@playwright/test').Route) => {
    if (route.request().method() !== 'PATCH') { await route.continue(); return }
    calls++
    await released
    await route.continue()
  }
  await page.route('**/machines/' + id + '/controls', handler)
  try {
    await machine.getByRole('button').click()
    await page.getByText('Guided demonstration', { exact: true }).click()
    const review = page.getByRole('button', { name: 'Review demonstration' })
    await review.click()
    await page.getByRole('button', { name: 'Launch demonstration' }).click()
    await expect.poll(() => calls).toBe(1)
    await expect(review).toBeDisabled()
    await expect(page.getByRole('button', { name: 'Launch demonstration' })).toHaveCount(0)
    await page.getByRole('button', { name: 'Cancel remaining steps' }).click()
    release()
    await expect(page.getByText('No further requests were sent', { exact: false })).toBeVisible()
    await expect(page.getByRole('list', { name: 'Accepted demonstration steps' }).getByRole('listitem')).toHaveText(['Control settings'])
    await expect(machine.getByText('Offline', { exact: true })).toBeVisible()
    expect(calls).toBe(1)
  } finally {
    release()
    if (!page.isClosed()) await page.unroute('**/machines/' + id + '/controls', handler)
  }
})

test('holds the moving spindle and disables commands when application contact becomes stale', async ({ page, request }) => {
  let withheld = false
  await page.routeWebSocket('**/api/v1/stream', socket => {
    const server = socket.connectToServer()
    server.onMessage(data => { if (!withheld) socket.send(data) })
  })
  const api = origin + '/api/v1'
  const headers = () => generationHeader(request, origin)
  expect((await request.post(api + '/simulation/reset', { headers: await headers() })).ok()).toBe(true)
  expect((await request.patch(api + '/scheduler', { headers: await headers(), data: { step_seconds: 12, speed: 1 } })).ok()).toBe(true)
  await page.goto('/')
  await ready(page)
  const roster = page.getByRole('region', { name: 'Discovered factory machines' })
  await roster.locator('li').first().getByRole('button').click()
  const selected = page.getByRole('region', { name: 'Selected machine details' })
  await page.getByRole('button', { name: 'Spindle detail' }).click()
  await selected.getByRole('button', { name: 'Start machine' }).click()
  await expect(selected.getByText('Running', { exact: true })).toBeVisible()
  expect((await request.post(api + '/simulation/step', { headers: await headers(), data: { seconds: 2 } })).ok()).toBe(true)
  const playback = page.getByRole('region', { name: 'Factory playback' })
  await playback.getByRole('button', { name: 'Play', exact: true }).click()
  await expect(playback.getByRole('button', { name: 'Pause', exact: true })).toBeEnabled()
  const canvas = view(page).locator('canvas')
  await canvas.scrollIntoViewIfNeeded()
  const first = await canvas.screenshot()
  await expect.poll(async () => (await canvas.screenshot()).equals(first)).toBe(false)

  withheld = true
  await expect(page.getByText('Stream stale', { exact: true })).toBeVisible({ timeout: 10_000 })
  await expect(view(page)).toContainText('Last known state · motion held')
  await expect(playback.getByRole('button', { name: 'Pause', exact: true })).toBeDisabled()
  await expect(selected.getByText('Last known readings', { exact: true })).toBeVisible()
  const held = await canvas.screenshot()
  expect((await canvas.screenshot()).equals(held)).toBe(true)

  expect((await request.post(api + '/simulation/reset', { headers: await headers() })).ok()).toBe(true)
  expect((await request.patch(api + '/scheduler', { headers: await headers(), data: { step_seconds: 1, speed: 1 } })).ok()).toBe(true)
  withheld = false
  await page.getByRole('button', { name: 'Retry now' }).click()
  await expect(page.getByText('Stream connected', { exact: true })).toBeVisible()
  await expect(page.getByText('Simulation paused', { exact: true })).toBeVisible()
  await expect(selected).toHaveCount(0)
})
