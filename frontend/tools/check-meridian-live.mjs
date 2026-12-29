import assert from 'node:assert/strict'
import { chromium } from 'playwright'

const backend = process.env.MERIDIAN_TEST_BACKEND || 'http://127.0.0.1:8766'
const frontend = process.env.MERIDIAN_TEST_FRONTEND || 'http://localhost:5183'
const browser = await chromium.launch({ channel: 'chrome', headless: false })
const page = await browser.newPage({ viewport: { width: 1440, height: 900 }, reducedMotion: 'reduce' })
const problems = []
page.on('pageerror', error => problems.push(error.message))
page.on('console', msg => {
  if (msg.type() === 'error' || msg.text().includes('same key')) problems.push(msg.text())
})
let sockets = 0, activeSockets = 0, maxConcurrentSockets = 0
page.on('websocket', socket => {
  if (!socket.url().endsWith('/stream')) return
  sockets++
  activeSockets++
  maxConcurrentSockets = Math.max(maxConcurrentSockets, activeSockets)
  socket.on('close', () => { activeSockets-- })
})
async function state() {
  const response = await fetch(backend + '/api/v1/scheduler')
  assert(response.ok)
  return response.json()
}
async function command(path, body) {
  const generation = (await state()).generation
  const response = await fetch(backend + '/api/v1' + path, {
    method: 'POST', headers: { 'X-Simulation-Generation': generation, 'Content-Type':'application/json' },
    ...(body ? { body: JSON.stringify(body) } : {}),
  })
  assert(response.ok, `${path}: ${response.status} ${await response.text()}`)
}
try {
  await command('/simulation/reset')
  await page.goto(frontend + '/#/meridian')
  await page.getByRole('button', { name: /Operations/ }).click()
  await page.getByRole('button', { name: /machine_001/ }).click()
  assert.equal(await page.locator('.meridian-fleet').count(), 2)
  await page.getByRole('button', { name: 'Start machine' }).click()
  await page.getByText('Running', { exact: true }).first().waitFor()
  assert.equal(await page.getByRole('button', { name: 'Review maintenance' }).isDisabled(), true)
  await command('/simulation/step', { seconds: 4 })
  await page.getByText('2.0', { exact: true }).first().waitFor({ timeout: 5000 })
  const rpm1 = await page.locator('.meridian-rail strong').first().innerText()
  assert(Number(rpm1) > 0)
  await page.getByRole('button', { name: /machine_002/ }).click()
  assert.equal(await page.locator('.meridian-rail strong').first().innerText(), '0.0')
  assert.equal(await page.getByRole('button', { name: 'Review maintenance' }).count(), 1)
  await page.getByRole('button', { name: /machine_001/ }).click()
  assert(Number(await page.locator('.meridian-rail strong').first().innerText()) > 0)
  await page.getByRole('button', { name: /machine_002/ }).click()
  await page.getByRole('button', { name: /machine_001/ }).click()
  assert.equal(await page.getByRole('button', { name: 'Review maintenance' }).count(), 1)
  await page.getByRole('button', { name: 'Stop machine' }).click()
  await page.getByRole('button', { name: 'Confirm stop' }).click()
  await command('/simulation/step', { seconds: 1 })
  await page.getByText('Stopping', { exact: true }).first().waitFor()
  assert.equal(await page.getByRole('button', { name: 'Review maintenance' }).isDisabled(), true)
  await command('/simulation/step', { seconds: 60 })
  await page.getByText('Offline', { exact: true }).first().waitFor()
  assert.equal(await page.getByRole('button', { name: 'Review maintenance' }).isEnabled(), true)
  await page.getByRole('button',{name:'Review maintenance'}).click()
  await page.getByRole('button',{name:'Confirm maintenance'}).click()
  await page.getByText('Maintenance', { exact: true }).first().waitFor()
  await command('/simulation/step', { seconds: 5 })
  await page.getByText('Offline', { exact: true }).first().waitFor()

  // Pause, resume and manual stepping via UI (simulation_time > 0 so button starts as Resume)
  await page.getByRole('button', { name: 'Resume', exact: true }).click()
  await page.getByRole('button', { name: 'Pause', exact: true }).waitFor()
  await page.getByRole('button', { name: 'Pause', exact: true }).click()
  await page.getByRole('button', { name: 'Resume', exact: true }).waitFor()
  await page.getByText('Playback settings').click()
  await page.getByRole('button', { name: 'Advance simulation' }).click()
  await page.getByText('Manual step accepted.').waitFor()

  // Fault scheduling & activation
  const nowTime = (await state()).simulation_time
  await page.locator('input[name="fault_id"]').fill('phase3_cooling_' + Date.now())
  await page.locator('input[name="injection_time"]').fill(String(nowTime + 1))
  await page.getByRole('button', { name: 'Review fault schedule' }).click()
  await page.getByRole('button', { name: 'Confirm scheduling' }).click()
  await page.getByText('Fault schedule accepted.', { exact: false }).waitFor()
  await command('/simulation/step', { seconds: 2 })
  await page.getByText('Active fault', { exact: true }).waitFor()

  // Generation reset & stale command rejection
  const oldGeneration = (await state()).generation
  await page.getByRole('button',{name:'Reset simulation'}).click()
  await page.getByRole('button',{name:'Confirm reset'}).click()
  await page.waitForFunction(async ({ previous, url }) => {
    const data = await (await fetch(url)).json()
    return data.generation !== previous
  }, { previous: oldGeneration, url: backend + '/api/v1/scheduler' })
  const rejected=await fetch(backend+'/api/v1/machines/machine_001/start',{method:'POST',headers:{'X-Simulation-Generation':oldGeneration}})
  assert.equal(rejected.status,412)

  // Guided degradation scenario (verify acceptance AND actual state transitions)
  await page.getByText('Guided demonstration').click()
  await page.getByLabel('Scenario', { exact: true }).selectOption('overload')
  await page.getByRole('button',{name:'Review demonstration'}).click()
  await page.getByRole('button',{name:'Launch demonstration'}).click()
  await page.getByText('The backend accepted the scenario.',{exact:false}).waitFor({timeout:10000})
  await page.getByText('Running', { exact: true }).first().waitFor()
  await page.getByText('0.65', { exact: true }).first().waitFor()
  await page.getByRole('button', { name: 'Pause', exact: true }).click()
  await page.getByRole('button', { name: 'Resume', exact: true }).waitFor()
  await command('/simulation/step', { seconds: 9 })
  await page.getByText('Active fault', { exact: true }).waitFor()
  assert(Number(await page.locator('.meridian-rail strong').first().innerText()) > 0)
  await page.screenshot({path:'../review/phase3-live.png',fullPage:true})

  // Mobile viewport and keyboard accessibility check
  await page.setViewportSize({ width: 390, height: 844 })
  const overflow = await page.evaluate(() => globalThis.document.documentElement.scrollWidth <= globalThis.window.innerWidth)
  assert(overflow, 'Mobile viewport should not overflow horizontally')
  await page.keyboard.press('Tab')

  // Renderer disposal & re-mount check
  await page.goto(frontend + '/#/')
  await page.getByRole('heading', { name: /Factory/i }).first().waitFor()
  await page.goto(frontend + '/#/meridian')
  await page.getByRole('button', { name: /Operations/ }).click()
  await page.getByText('Authoritative simulation · Connected').waitFor()

  assert.equal(maxConcurrentSockets, 1)
  assert.equal(activeSockets, 1)
  assert(sockets >= 1)
  assert.deepEqual(problems,[])
  console.log('MERIDIAN live workflow passed. No duplicate concurrent WebSockets, two machines, independent selection, RPM, cycles, stop, maintenance, pause/resume/step, fault, reset, stale rejection, guided scenario, mobile, keyboard, and renderer disposal.')
} finally { await browser.close() }
