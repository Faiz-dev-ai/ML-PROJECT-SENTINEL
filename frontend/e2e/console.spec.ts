import { generationHeader } from './generation'
import { expect, test, type Page } from '@playwright/test'
import AxeBuilder from '@axe-core/playwright'
import { mkdir } from 'node:fs/promises'

const origin = process.env.PLAYWRIGHT_BACKEND_URL ?? 'http://127.0.0.1:8765'
const shots = 'test-results/visual'
type MachineEntry = { observation: { machine_id: string; lifecycle: string; state: { actual_rpm: number }; requested_load: number; commanded_rpm: number } }

async function navigate(page: Page, label: string) {
  await page.getByRole('navigation', { name: 'Operations navigation' }).getByRole('link', { name: label, exact: ['Factory', 'Experiments'].includes(label) ? false : true }).click()
}
async function connected(page: Page) {
  await page.goto('/#/overview')
  await expect(page.getByText('Stream connected', { exact: true })).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Factory overview' })).toBeVisible()
}
async function capture(page: Page, label: string) {
  await mkdir(shots, { recursive: true })
  await page.evaluate(async () => { await document.fonts.ready; window.scrollTo(0, 0) })
  await page.screenshot({ path: shots + '/' + label + '.png', fullPage: true, animations: 'disabled' })
}
function observeErrors(page: Page) {
  const errors: string[] = []
  page.on('pageerror', error => errors.push(error.message))
  page.on('console', event => { if (event.type() === 'error') errors.push(event.text() + ' ' + event.location().url) })
  return errors
}
async function reset(page: Page) {
  await navigate(page, 'Simulation lab')
  await page.getByRole('button', { name: 'Reset simulation' }).click()
  const dialog = page.getByRole('dialog')
  await expect(dialog.getByRole('button', { name: 'Cancel' })).toBeFocused()
  await dialog.getByRole('button', { name: 'Confirm reset' }).click()
  await expect(page.getByText('00:00:00', { exact: false })).toBeVisible()
}

test('desktop live operation and archive against the actual backend', async ({ page, request }) => {
  const errors = observeErrors(page)
  const started = performance.now()
  await connected(page)
  console.log('Overview and live snapshot (ms):', Math.round(performance.now() - started))
  await reset(page)
  await navigate(page, 'Overview')
  await expect(page.getByRole('heading', { name: 'Playback paused' })).toBeVisible()
  await capture(page, 'desktop-overview-idle')
  await navigate(page, 'Simulation lab')
  await page.getByRole('button', { name: 'Play', exact: true }).click()
  await page.getByRole('button', { name: 'Pause', exact: true }).click()
  await expect(page.getByRole('button', { name: 'Advance simulation' })).toBeEnabled()
  const roster = await request.get(origin + '/api/v1/machines')
  expect(roster.ok()).toBe(true)
  const machines: MachineEntry[] = await roster.json()
  const first = machines[0]
  expect(first).toBeTruthy()
  const identifier = first!.observation.machine_id
  const current = async () => (await (await request.get(origin + '/api/v1/machines/' + identifier)).json()) as MachineEntry
  await navigate(page, 'Overview')
  await expect(page.getByText(machines.length + ' discovered machine', { exact: false })).toBeVisible()
  await page.getByRole('table').getByRole('link').first().click()
  await expect(page.getByText('unavailable', { exact: true })).toHaveCount(2)
  await page.getByLabel('Requested load (%)').fill('54')
  await page.getByLabel('Commanded speed (RPM)').fill('1510')
  await page.getByRole('button', { name: 'Apply controls' }).click()
  await expect(page.getByText('Backend accepted the control settings.')).toBeVisible()
  expect((await current()).observation.requested_load).toBe(.54)
  expect((await current()).observation.commanded_rpm).toBe(1510)
  await page.getByRole('button', { name: 'Start machine' }).click()
  await expect(page.getByText('Running', { exact: true })).toBeVisible()
  await navigate(page, 'Simulation lab')
  await page.getByLabel('Manual step (s)').fill('4')
  await page.getByRole('button', { name: 'Advance simulation' }).click()
  await expect.poll(async () => (await current()).observation.state.actual_rpm).toBeGreaterThan(900)
  await page.getByLabel('Playback speed (×)').fill('4')
  await page.getByRole('button', { name: 'Apply scheduler settings' }).click()
  await expect(page.getByText('Scheduler configuration accepted.')).toBeVisible()
  await page.getByRole('button', { name: 'Resume', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Simulation lab' })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Advance simulation' })).toBeDisabled()
  const position = await (await request.get(origin + '/api/v1/scheduler')).json()
  await expect.poll(async () => (await (await request.get(origin + '/api/v1/scheduler')).json()).simulation_time).toBeGreaterThan(position.simulation_time)
  await navigate(page, 'Overview')
  await expect(page.getByRole('heading', { name: 'Playback running' })).toBeVisible()
  await capture(page, 'desktop-overview-playing')
  await navigate(page, 'Simulation lab')
  await page.getByRole('button', { name: 'Pause', exact: true }).click()
  await expect(page.getByRole('button', { name: 'Advance simulation' })).toBeEnabled()
  const paused = await (await request.get(origin + '/api/v1/scheduler')).json()
  await page.getByLabel('Fault ID').fill('browser_audit_' + Date.now())
  await page.getByLabel('Injection time (s)').fill(String(paused.simulation_time + 1))
  await page.getByRole('button', { name: 'Review fault schedule' }).click()
  await page.getByRole('button', { name: 'Confirm scheduling' }).click()
  await expect(page.getByText('Fault schedule accepted. See the event log for activation.')).toBeVisible()
  await page.getByLabel('Manual step (s)').fill('2')
  await page.getByRole('button', { name: 'Advance simulation' }).click()
  await expect(page.getByText('Manual step accepted.')).toBeVisible()
  await capture(page, 'desktop-simulation')
  await navigate(page, 'Overview')
  await expect(page.getByRole('region', { name: 'Event log' }).getByRole('listitem')
    .filter({ hasText: 'Fault injected' }).filter({ has: page.getByText(String(paused.simulation_time + 1) + ' s', { exact: true }) }).first()).toBeVisible()
  await expect(page.getByRole('img', { name: /Individual points are stored samples/ })).toBeVisible()
  await capture(page, 'desktop-overview')
  await page.getByRole('table').getByRole('link').first().click()
  await expect(page.getByText('Active fault', { exact: true })).toBeVisible()
  await capture(page, 'desktop-machine')
  await page.getByRole('button', { name: 'Stop machine' }).click()
  await page.getByRole('button', { name: 'Confirm stop' }).click()
  await expect(page.getByText('Stopping', { exact: true })).toBeVisible()
  expect((await current()).observation.state.actual_rpm).toBeGreaterThan(0)
  await navigate(page, 'Intelligence')
  await expect(page.getByRole('heading', { name: 'Unconfigured' })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Request inference' })).toBeDisabled()
  await capture(page, 'desktop-intelligence')
  await navigate(page, 'History')
  await expect(page.getByRole('table')).toBeVisible()
  await page.getByLabel('Machine ID').fill(identifier)
  await page.getByLabel('From time (s)').fill('4')
  await page.getByRole('button', { name: 'Apply filters' }).click()
  await expect(page.getByRole('table')).toBeVisible()
  await capture(page, 'desktop-history')
  await page.getByRole('link', { name: 'Operational events' }).click()
  await expect(page.getByText('Fault injected', { exact: true }).first()).toBeVisible()
  await reset(page)
  await expect.poll(async () => (await current()).observation.lifecycle).toBe('OFFLINE')
  const restarted = await (await request.get(origin + '/api/v1/scheduler')).json()
  expect(restarted.generation).not.toBe(paused.generation)
  await navigate(page, 'Overview')
  await expect(page.getByRole('region', { name: 'Event log' }).getByText('Fault injected')).toHaveCount(0)
  await navigate(page, 'Simulation lab')
  await page.getByRole('button', { name: 'Review maintenance' }).click()
  await page.getByRole('button', { name: 'Confirm maintenance' }).click()
  await expect.poll(async () => (await current()).observation.lifecycle).toBe('MAINTENANCE')
  await navigate(page, 'History')
  await page.getByLabel('Simulation generation').selectOption(paused.generation)
  await expect(page.getByRole('table')).toBeVisible()
  await navigate(page, 'Factory')
  await expect(page.getByRole('heading', { name: 'Factory', exact: true })).toBeVisible()
  await expect(page.getByRole('region', { name: 'Factory viewport' })).toBeVisible()
  await capture(page, 'desktop-factory')
  await navigate(page, 'Experiments')
  await expect(page.getByRole('heading', { name: 'Comparative experiments' })).toBeVisible()
  await capture(page, 'desktop-experiments')
  expect(errors).toEqual([])
})

test('mobile routes, keyboard focus and automated accessibility', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await page.emulateMedia({ reducedMotion: 'reduce' })
  const errors = observeErrors(page)
  await connected(page)
  await page.keyboard.press('Tab')
  await expect(page.getByRole('link', { name: 'Skip to content' })).toBeFocused()
  await page.keyboard.press('Enter')
  await expect(page.getByRole('main')).toBeFocused()
  const screens = [
    ['Overview', 'Factory overview', 'overview'], ['Machine inspector', 'Machine inspector', 'machine'],
    ['Simulation lab', 'Simulation lab', 'simulation'], ['Intelligence', 'Intelligence', 'intelligence'],
    ['History', 'History', 'history'],
  ] as const
  for (const [link, heading, file] of screens) {
    await navigate(page, link!)
    await expect(page.getByRole('heading', { name: heading!, exact: true })).toBeVisible()
    expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(1)
    const result = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']).analyze()
    expect(result.violations.map(v => ({ id: v.id, nodes: v.nodes.map(n => n.target) }))).toEqual([])
    await capture(page, 'mobile-' + file)
  }
  await page.setViewportSize({ width: 820, height: 1100 })
  for (const [link, heading, file] of screens) {
    await navigate(page, link)
    await expect(page.getByRole('heading', { name: heading, exact: true })).toBeVisible()
    expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(1)
    await capture(page, 'tablet-' + file)
  }
  expect(errors).toEqual([])
})

test('stream disconnect marks data stale and reconnects to a real snapshot', async ({ page }) => {
  let connections = 0
  let disconnect: (() => void) | undefined
  await page.routeWebSocket('**/api/v1/stream', socket => {
    connections++
    socket.connectToServer()
    disconnect = () => socket.close()
  })
  await connected(page)
  disconnect?.()
  await expect(page.getByText(/Displaying the last known snapshot/)).toBeVisible()
  await expect(page.getByText('Stream connected', { exact: true })).toBeVisible()
  expect(connections).toBeGreaterThan(1)
})

test('paused heartbeats preserve snapshot freshness and silent application delivery reconnects', async ({ page, request }) => {
  expect((await request.post(origin + '/api/v1/simulation/reset', { headers: await generationHeader(request, origin) })).ok()).toBe(true)
  let heartbeats = 0
  let withheld = 0
  let blocked = false
  let connections = 0
  await page.routeWebSocket('**/api/v1/stream', socket => {
    connections++
    const server = socket.connectToServer()
    server.onMessage(data => {
      if (blocked) { withheld++; return }
      if (JSON.parse(data.toString()).type === 'heartbeat') heartbeats++
      socket.send(data)
    })
  })

  await connected(page)
  await expect(page.getByText('Simulation paused', { exact: true })).toBeVisible()
  const receipt = page.locator('time.snapshot-time')
  const stamp = await receipt.getAttribute('datetime')
  expect(stamp).toBeTruthy()
  await expect.poll(() => heartbeats, { timeout: 12_000 }).toBeGreaterThanOrEqual(4)
  await expect(receipt).toHaveAttribute('datetime', stamp!)
  await expect(page.getByText('Stream connected', { exact: true })).toBeVisible()
  expect(connections).toBe(1)

  blocked = true
  expect((await request.post(origin + '/api/v1/simulation/step', {
    data: { seconds: 2 }, headers: await generationHeader(request, origin),
  })).ok()).toBe(true)
  await expect.poll(() => withheld).toBeGreaterThan(0)
  await expect(page.getByText('Stream stale', { exact: true })).toBeVisible({ timeout: 10_000 })
  await expect(page.getByText(/Displaying the last known snapshot/)).toBeVisible()
  await expect(receipt).toHaveAttribute('datetime', stamp!)
  await expect(page.locator('.clock')).toContainText('00:00:00')
  await expect.poll(() => connections).toBeGreaterThan(1)
  await expect(page.getByText('Resynchronizing', { exact: true })).toBeVisible()
  blocked = false
  await page.getByRole('button', { name: 'Retry now' }).click()
  await expect(page.getByText('Stream connected', { exact: true })).toBeVisible()
  await expect(page.locator('.clock')).toContainText('00:00:02')
  await expect(receipt).not.toHaveAttribute('datetime', stamp!)
})

test('remote reset dismisses old confirmation and rejects a delayed browser command', async ({ page, request }) => {
  expect((await request.post(origin + '/api/v1/simulation/reset', { headers: await generationHeader(request, origin) })).ok()).toBe(true)
  await connected(page)
  await navigate(page, 'Simulation lab')
  await page.getByRole('button', { name: 'Reset simulation' }).click()
  await expect(page.getByRole('dialog')).toBeVisible()
  expect((await request.post(origin + '/api/v1/simulation/reset', { headers: await generationHeader(request, origin) })).ok()).toBe(true)
  await expect(page.getByRole('dialog')).toHaveCount(0)

  await navigate(page, 'Overview')
  await page.getByRole('table').getByRole('link').first().click()
  const machines: MachineEntry[] = await (await request.get(origin + '/api/v1/machines')).json()
  const machine = machines[0]!.observation.machine_id
  let intercepted = false
  let release!: () => void
  const gate = new Promise<void>(resolve => { release = resolve })
  await page.route('**/machines/' + machine + '/controls', async route => {
    if (route.request().method() === 'PATCH') { intercepted = true; await gate }
    await route.continue()
  })
  const load = page.getByLabel('Requested load (%)')
  try {
    await load.fill('62')
    await page.getByRole('button', { name: 'Apply controls' }).click()
    await expect.poll(() => intercepted).toBe(true)
    const before = await (await request.get(origin + '/api/v1/scheduler')).json()
    expect((await request.post(origin + '/api/v1/simulation/reset', { headers: await generationHeader(request, origin) })).ok()).toBe(true)
    await expect(load).toHaveValue('')
    const after = await (await request.get(origin + '/api/v1/scheduler')).json()
    expect(after.generation).not.toBe(before.generation)
    const acknowledgement = page.waitForResponse(r => r.url().endsWith('/controls') && r.request().method() === 'PATCH')
    release()
    const rejected = await acknowledgement
    expect(rejected.status()).toBe(412)
    expect((await rejected.json()).error.code).toBe('stale_generation')
    expect(rejected.request().headers()['x-simulation-generation']).toBe(before.generation)
    await expect(page.getByRole('alert')).toContainText('Review the current state before submitting again.')
    const result: MachineEntry = await (await request.get(origin + '/api/v1/machines/' + machine)).json()
    expect(result.observation.requested_load).toBe(.5)
    expect((await (await request.get(origin + '/api/v1/scheduler')).json()).generation).toBe(after.generation)
    await expect(page.getByText('Awaiting backend confirmation')).toHaveCount(0)
    await expect(page.getByText('Backend accepted the control settings.')).toHaveCount(0)
    await expect(load).toHaveAttribute('placeholder', '50')
  } finally {
    release()
  }
})
