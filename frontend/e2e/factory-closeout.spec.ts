import { generationHeader } from './generation'
import { expect, test, type APIRequestContext, type Page } from '@playwright/test'
import AxeBuilder from '@axe-core/playwright'
import { mkdir } from 'node:fs/promises'
import { PerspectiveCamera, Vector3 } from 'three'
import { cameraPreset, placeMachines } from '../src/features/factory/bindings'
import { scenarios } from '../src/features/factory/demo-presets'

const origin = process.env.PLAYWRIGHT_BACKEND_URL ?? 'http://127.0.0.1:8765'
const endpoint = (path: string) => origin + '/api/v1' + path
const roster = (page: Page) => page.getByRole('region', { name: 'Discovered factory machines' })
const details = (page: Page) => page.getByRole('region', { name: 'Selected machine details' })
const viewport = (page: Page) => page.getByRole('region', { name: 'Factory viewport' })
const canvas = (page: Page) => viewport(page).locator('canvas')
const byId = (page: Page, id: string) => roster(page).locator(`[data-machine-id="${id}"]`).getByRole('button')
const nav = (page: Page, name: string) => page.getByRole('navigation', { name: 'Operations navigation' }).getByRole('link', { name, exact: true })
type MachineView = { observation: { machine_id: string; lifecycle: string; requested_load: number; commanded_rpm: number; state: { actual_rpm: number } } }
const names = async (request: APIRequestContext) => ((await (await request.get(endpoint('/machines'))).json()) as MachineView[])
  .map(m => m.observation.machine_id).sort()
const operation = async (request: APIRequestContext, path: string, data?: unknown, method = 'POST') => {
  const response = await request.fetch(endpoint(path), { method, data, headers: await generationHeader(request, origin) })
  expect(response.ok(), await response.text()).toBe(true)
  return response.json()
}
async function openFactory(page: Page) {
  await page.goto('/')
  await expect(page.getByText('Stream connected', { exact: true })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Factory wide' })).toBeVisible({ timeout: 15_000 })
}
async function inspectProfile(page: Page) {
  const profile = page.getByLabel('Rendering measurements')
  await page.getByRole('button', { name: 'Measure render' }).click()
  await expect(profile).toContainText('geometries', { timeout: 17_000 })
  return (await profile.innerText()).replaceAll('\n', ' | ')
}
async function capture(page: Page, name: string) {
  const folder = 'test-results-factory-closeout/visual'
  await mkdir(folder, { recursive: true })
  await viewport(page).screenshot({ path: folder + '/' + name + '.png' })
}
async function loseContext(page: Page) {
  const supported = await canvas(page).evaluate(node => {
    const extension = (node as HTMLCanvasElement).getContext('webgl2')?.getExtension('WEBGL_lose_context')
    extension?.loseContext()
    return !!extension
  })
  expect(supported, 'Chrome must expose WEBGL_lose_context for this workflow').toBe(true)
  await expect(page.getByText('The graphics context was lost.', { exact: false })).toBeVisible()
  await expect(canvas(page)).toHaveCount(0)
}

test('discovers the full real factory and reconciles selected identities across roster and generation updates', async ({ page, request }) => {
  await operation(request, '/simulation/reset')
  const ids = await names(request)
  expect(ids).toHaveLength(20)
  const far = ids.at(-1)!
  let hideFar = false
  await page.routeWebSocket('**/api/v1/stream', socket => {
    const server = socket.connectToServer()
    server.onMessage(data => {
      if (!hideFar || typeof data !== 'string') { socket.send(data); return }
      // Frontend roster-removal fixture. All remaining readings come from the real server.
      const frame = JSON.parse(data)
      if (frame.type === 'heartbeat') { socket.send(data); return }
      frame.state.machines = frame.state.machines.filter((m: { machine_id: string }) => m.machine_id !== far)
      socket.send(JSON.stringify(frame))
    })
  })
  await openFactory(page)
  await expect.poll(() => roster(page).locator('li').count()).toBe(20)
  expect(await roster(page).locator('li').evaluateAll(rows => rows.map(row => row.getAttribute('data-machine-id')))).toEqual(ids)
  await page.getByRole('button', { name: 'Overview', exact: true }).click()
  await page.waitForTimeout(700)
  await capture(page, 'full-population-overview')
  await byId(page, ids[6]!).click()
  await byId(page, far).click()
  await expect(details(page)).toContainText(far)
  await page.waitForTimeout(700)
  await capture(page, 'full-population-far-exterior')
  await page.getByRole('button', { name: 'Spindle detail' }).click()
  await page.waitForTimeout(700)
  await capture(page, 'full-population-far-spindle')
  hideFar = true
  await operation(request, '/simulation/step', { seconds: 1 })
  await expect(roster(page).locator('li')).toHaveCount(19)
  await expect(details(page)).toHaveCount(0)
  hideFar = false
  await operation(request, '/simulation/step', { seconds: 1 })
  await expect(roster(page).locator('li')).toHaveCount(20)
  await expect(byId(page, far)).toHaveAttribute('aria-pressed', 'false')
  await byId(page, far).click()
  await operation(request, '/simulation/reset')
  await expect(details(page)).toHaveCount(0)
  await expect(page.getByRole('button', { name: 'Factory wide' })).toHaveAttribute('aria-pressed', 'true')
})

test('loses and recovers real WebGL during idle and active operation and releases resources across routes', async ({ page, request }) => {
  const ids = await names(request)
  await operation(request, '/simulation/reset')
  let sockets = 0
  const errors: string[] = []
  page.on('websocket', () => sockets++)
  page.on('pageerror', error => errors.push(error.message))
  await page.addInitScript(() => {
    const stats = { created: 0, lost: 0 }
    Object.assign(window, { factoryContexts: stats })
    const contexts = new WeakSet<WebGL2RenderingContext>()
    const original = HTMLCanvasElement.prototype.getContext
    HTMLCanvasElement.prototype.getContext = function(this: HTMLCanvasElement, type: string, ...args: unknown[]) {
      const result = Reflect.apply(original, this, [type, ...args])
      if (type === 'webgl2' && result && !contexts.has(result)) {
        contexts.add(result)
        stats.created++
        this.addEventListener('webglcontextlost', () => stats.lost++, { once: true })
      }
      return result
    } as typeof original
  })
  await openFactory(page)
  const id = ids.at(-1)!
  await byId(page, id).click()
  await loseContext(page)
  await expect(details(page)).toContainText(id)
  await details(page).getByRole('button', { name: 'Start machine' }).click()
  await details(page).getByText('Running', { exact: true }).waitFor()
  await page.getByRole('button', { name: 'Play', exact: true }).click()
  await page.getByRole('button', { name: 'Retry 3D view' }).click()
  await expect(canvas(page)).toBeVisible()
  await expect(viewport(page)).toContainText('Playback active')
  await loseContext(page)
  await expect(byId(page, id)).toHaveAttribute('aria-pressed', 'true')
  await page.getByRole('button', { name: 'Pause', exact: true }).click()
  await page.getByRole('button', { name: 'Retry 3D view' }).click()
  await expect(viewport(page)).toContainText('Playback paused')
  await roster(page).getByRole('button', { name: 'Deselect machine' }).click()
  const before = await inspectProfile(page)

  for (const destination of ['Machine inspector', 'Intelligence', 'Simulation lab', 'History', 'Overview']) {
    await nav(page, destination).click()
    await expect(canvas(page)).toHaveCount(0)
    await nav(page, 'Factory').click()
    await expect(page.getByRole('button', { name: 'Factory wide' })).toBeVisible()
  }
  const after = await inspectProfile(page)
  const resources = /\d+ geometries · \d+ textures/
  console.log('Factory resources, before and after remounts:', before, after)
  expect(after.match(resources)?.[0]).toBe(before.match(resources)?.[0])
  expect(after.match(resources)).not.toBeNull()
  const counts = () => page.evaluate(() => (window as unknown as { factoryContexts: { created: number; lost: number } }).factoryContexts)
  await expect.poll(async () => { const { created, lost } = await counts(); return created - lost }).toBe(1)
  await nav(page, 'Overview').click()
  await expect.poll(async () => { const { created, lost } = await counts(); return created - lost }).toBe(0)
  console.log('WebGL contexts across five remounts and two explicit losses:', await counts())
  expect(sockets).toBe(1)
  expect(errors).toEqual([])
})

test('launches all five demo presets through the real 20-machine backend and preserves existing fault schedules', async ({ page, request }) => {
  test.setTimeout(32_000)
  await operation(request, '/simulation/reset')
  const ids = await names(request)
  const preserve = ids[14]!
  await operation(request, '/machines/' + preserve + '/faults',
    { kind: 'COOLING', severity: .1, progression_rate: .001, injection_time: 10, fault_id: 'closeout-preserved' })
  await operation(request, '/scheduler', { speed: 1 }, 'PATCH')
  await openFactory(page)
  await page.getByText('Guided demonstration', { exact: true }).click()
  for (const [index, scenario] of scenarios.entries()) {
    const id = ids[index + 8]!
    await byId(page, id).click()
    await page.getByRole('combobox', { name: 'Scenario', exact: true }).selectOption(scenario.id)
    await page.getByRole('button', { name: 'Review demonstration' }).click()
    await expect(page.getByRole('dialog').getByRole('button', { name: 'Cancel' })).toBeFocused()
    await page.getByRole('button', { name: 'Launch demonstration' }).click()
    await expect(page.getByText('The backend accepted the scenario.', { exact: false })).toBeVisible()
    await expect(details(page).getByText('Running', { exact: true })).toBeVisible()
    const observation = ((await (await request.get(endpoint('/machines/' + id))).json()) as MachineView).observation
    expect(observation.requested_load).toBe(scenario.load)
    expect(observation.commanded_rpm).toBe(scenario.rpm)
    const clock = page.getByRole('region', { name: 'Factory playback' })
    await clock.getByRole('button', { name: 'Pause', exact: true }).click()
    await expect(viewport(page)).toContainText('Playback paused')
    await operation(request, '/simulation/step', { seconds: 9 })
    await expect(details(page).getByText(scenario.fault ? 'Active fault' : 'No active fault', { exact: true })).toBeVisible()
    const records = await (await request.get(endpoint('/history/event?machine_id=' + id))).json()
    const scheduled = records.items.filter((row: { payload: { type: string } }) => row.payload.type === 'FAULT_SCHEDULED')
    expect(scheduled).toHaveLength(scenario.fault ? 1 : 0)
    await operation(request, '/machines/' + id + '/stop')
    console.log('Verified preset', scenario.id, observation.requested_load, observation.commanded_rpm)
  }
  const preserved = await (await request.get(endpoint('/history/event?machine_id=' + preserve))).json()
  expect(preserved.items.map((row: { payload: { type: string } }) => row.payload.type)).toContain('FAULT_INJECTED')
})

test('keeps authoritative feedback on partial scenario rejection, reset and stream interruption', async ({ page, request }) => {
  const ids = await names(request)
  const id = ids[15]!
  let disconnect: (() => void) | undefined
  let holdStream = false
  await page.routeWebSocket('**/api/v1/stream', socket => {
    const server = socket.connectToServer()
    server.onMessage(data => { if (!holdStream) socket.send(data) })
    disconnect = () => { holdStream = true; void socket.close() }
  })
  await operation(request, '/simulation/reset')
  await openFactory(page)
  await byId(page, id).click()
  await page.getByText('Guided demonstration', { exact: true }).click()
  const launch = async () => {
    await page.getByRole('combobox', { name: 'Scenario', exact: true }).selectOption('rotation')
    await page.getByRole('button', { name: 'Review demonstration' }).click()
    await page.getByRole('button', { name: 'Launch demonstration' }).click()
  }
  const faultURL = '**/machines/' + id + '/faults'
  await page.route(faultURL, route => route.fulfill({ status: 409, headers: { 'access-control-allow-origin': new URL(page.url()).origin }, json: { error: { code: 'fault_conflict', message: 'Test rejection of fault scheduling.' } } }))
  await launch()
  await expect(page.getByText('Test rejection of fault scheduling.', { exact: false })).toBeVisible()
  await expect(page.getByRole('list', { name: 'Accepted demonstration steps' }).getByRole('listitem')).toHaveText(['Control settings'])
  await expect(details(page).getByText('Offline', { exact: true })).toBeVisible()
  await page.unroute(faultURL)

  const controlURL = '**/machines/' + id + '/controls'
  for (const interrupt of ['reset', 'disconnect']) {
    let applied = false
    let release!: () => void
    const gate = new Promise<void>(resolve => { release = resolve })
    await page.route(controlURL, async route => {
      if (route.request().method() !== 'PATCH') { await route.continue(); return }
      const response = await route.fetch()
      applied = response.ok()
      await gate
      await route.fulfill({ response })
    })
    try {
      await launch()
      await expect.poll(() => applied).toBe(true)
      if (interrupt === 'reset') {
        await operation(request, '/simulation/reset')
        await expect(details(page)).toHaveCount(0)
      } else {
        disconnect?.()
        await expect(page.getByText('Stream disconnected', { exact: true })).toBeVisible()
        await expect(viewport(page)).toContainText('Last known state · motion held')
      }
      release()
      await expect(page.getByText(interrupt === 'reset' ? 'Accepted steps belong to the earlier context.' : 'The live connection was interrupted.', { exact: false })).toBeVisible()
      await expect(page.getByRole('list', { name: 'Accepted demonstration steps' }).getByRole('listitem')).toHaveText(['Control settings'])
    } finally {
      release()
      await page.unroute(controlURL)
    }
    if (interrupt === 'reset') await byId(page, id).click()
  }
  holdStream = false
  await page.getByRole('button', { name: 'Retry now' }).click()
  await expect(page.getByText('Stream connected', { exact: true })).toBeVisible()
  await expect(details(page).getByText('Offline', { exact: true })).toBeVisible()
})

test('supports emulated touch scene picking, pinch and operational accessibility', async ({ browser, request }) => {
  await operation(request, '/simulation/reset')
  const slots = placeMachines((await names(request)).map(machine_id => ({ machine_id })))
  const context = await browser.newContext({ viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true, reducedMotion: 'reduce' })
  const page = await context.newPage()
  try {
    await openFactory(page)
    const size = (await canvas(page).boundingBox())!
    const aspect = size.width / size.height
    const pose = cameraPreset('wide', slots, aspect)
    const projection = new PerspectiveCamera(pose.fov, aspect, .07, 94)
    projection.position.set(...pose.eye)
    projection.lookAt(...pose.target)
    projection.updateMatrixWorld()
    const hit = new Vector3(...slots[0]!.position).add(new Vector3(0, 1.6, .65)).project(projection)
    await canvas(page).tap({ position: { x: size.width * (1 + hit.x) / 2, y: size.height * (1 - hit.y) / 2 } })
    await expect(details(page)).toContainText(slots[0]!.id)
    await expect(viewport(page)).toContainText('Reduced motion')
    await page.getByRole('button', { name: 'Mechanical inspection' }).tap()
    await canvas(page).scrollIntoViewIfNeeded()
    const box = (await canvas(page).boundingBox())!
    const x = Math.round(box.x + box.width / 2), y = Math.round(box.y + box.height / 2)
    const before = await canvas(page).screenshot()
    const session = await page.context().newCDPSession(page)
    await session.send('Input.dispatchTouchEvent', { type: 'touchStart', touchPoints: [{ x: x - 25, y, id: 0 }] })
    await session.send('Input.dispatchTouchEvent', { type: 'touchStart', touchPoints: [{ x: x - 25, y, id: 0 }, { x: x + 25, y, id: 1 }] })
    await session.send('Input.dispatchTouchEvent', { type: 'touchMove', touchPoints: [{ x: x - 58, y, id: 0 }, { x: x + 58, y, id: 1 }] })
    await session.send('Input.dispatchTouchEvent', { type: 'touchEnd', touchPoints: [] })
    expect((await canvas(page).screenshot()).equals(before)).toBe(false)
    await session.detach()
    await page.getByRole('button', { name: 'Selected machine controls', exact: false }).tap()
    await expect(details(page)).toBeFocused()
    await page.getByText('Guided demonstration', { exact: true }).tap()
    await page.getByRole('button', { name: 'Review demonstration' }).tap()
    await expect(page.getByRole('dialog').getByRole('button', { name: 'Cancel' })).toBeFocused()
    await page.getByRole('dialog').getByRole('button', { name: 'Cancel' }).tap()
    for (const size of [{ width: 390, height: 844 }, { width: 820, height: 1100 }, { width: 1440, height: 1000 }]) {
      await page.setViewportSize(size)
      expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(1)
      const violations = (await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']).analyze()).violations
      expect(violations.map(v => ({ id: v.id, nodes: v.nodes.map(n => n.target) }))).toEqual([])
    }
    await capture(page, 'touch-inspection')
  } finally { await context.close() }
})

test('observes at least 60 seconds of sustained rendering at full real population', async ({ page, request }) => {
  test.setTimeout(105_000)
  const ids = await names(request)
  await operation(request, '/simulation/reset')
  await operation(request, '/scheduler', { speed: 1 }, 'PATCH')
  // Keep just one machine cutting during this run. At default load it stays well inside the trial horizon.
  await operation(request, '/machines/' + ids[0] + '/start')
  await operation(request, '/scheduler/play')
  await page.addInitScript(() => {
    let lastDraw = 0
    let submitted = false
    const metrics = {
      frames: 0, start: 0, stop: 0, maxGap: 0,
      windows: [] as number[], active: false,
    }
    Object.assign(window, { factoryPerformance: metrics })
    const original = WebGL2RenderingContext.prototype.drawElements
    WebGL2RenderingContext.prototype.drawElements = function(...args) {
      if (metrics.active) submitted = true
      return Reflect.apply(original, this, args)
    }
    function frame(now: number) {
      // Count browser animation intervals with actual rendering submissions, rather than timing GPU execution.
      if (metrics.active && submitted) {
        if (lastDraw) metrics.maxGap = Math.max(metrics.maxGap, now - lastDraw)
        lastDraw = now
        metrics.frames++
        const bucket = Math.floor(Math.max(0, now - metrics.start) / 15_000)
        metrics.windows[bucket] = (metrics.windows[bucket] ?? 0) + 1
      }
      submitted = false
      requestAnimationFrame(frame)
    }
    requestAnimationFrame(frame)

  })
  try {
    await openFactory(page)
    await expect(roster(page).locator('li')).toHaveCount(20)
    await page.getByRole('button', { name: 'Overview', exact: true }).click()
    await page.waitForTimeout(800)
    const first = await inspectProfile(page)
    const metricsKey = 'factoryPerformance'
    await page.evaluate(key => {
      const metrics = Reflect.get(window, key)
      metrics.start = performance.now()
      metrics.active = true
    }, metricsKey)
    const responsiveness = Date.now()
    await expect(roster(page).locator('li').first().getByText('Running', { exact: true })).toBeVisible()
    const readyMs = Date.now() - responsiveness
    await expect.poll(() => page.evaluate(key => {
      const metrics = Reflect.get(window, key)
      return performance.now() - metrics.start
    }, metricsKey), { timeout: 70_000, intervals: [1000] }).toBeGreaterThanOrEqual(60_000)
    const result = await page.evaluate(key => {
      const metrics = Reflect.get(window, key)
      metrics.stop = performance.now()
      metrics.active = false
      return metrics
    }, metricsKey)
    const second = await inspectProfile(page)
    const resources = /\d+ geometries · \d+ textures/
    console.log('60-second submissions, wall seconds, 15s buckets, max gap, UI check ms:',
      result.frames, ((result.stop - result.start) / 1000).toFixed(2), result.windows, Math.round(result.maxGap), readyMs)
    console.log('Sustained beginning/end render counters:', first, second)
    expect(first.match(resources)?.[0]).toBe(second.match(resources)?.[0])
    expect(result.frames).toBeGreaterThan(600)
  } finally {
    await operation(request, '/scheduler/pause')
  }
})
