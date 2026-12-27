/* global document, window, innerWidth */
import assert from 'node:assert/strict'
import { chromium } from 'playwright'
import { writeFileSync } from 'node:fs'
const browser = await chromium.launch({
  channel: 'chrome',
  headless: false,
  args: ['--disable-backgrounding-occluded-windows'],
})
const url = 'http://localhost:5182/meridian.html'
const errors = []
const results = []
try {
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 2 })
  page.on('pageerror', (e) => errors.push(e.message))
  page.on('console', (msg) => {
    if (msg.type() === 'error') errors.push(msg.text())
  })
  page.on('websocket', (s) => {
    if (s.url().includes('/api/')) errors.push(s.url())
  })
  page.on('request', (r) => {
    if (r.url().includes('/api/')) errors.push(r.url())
  })
  const wait = (ms) => page.waitForTimeout(ms)
  const report = async (name) => {
    const data = await page.evaluate(() => {
      const gl = document.querySelector('canvas').getContext('webgl2')
      const ext = gl.getExtension('WEBGL_debug_renderer_info')
      const frames = window.meridian.frames.splice(0).sort((a, b) => a - b)
      const total = frames.reduce((a, b) => a + b, 0)
      return {
        gpu: gl.getParameter(ext.UNMASKED_RENDERER_WEBGL),
        ...window.meridian.stats,
        frames: frames.length,
        total,
        fps: (frames.length * 1000) / total,
        median: frames[Math.floor(frames.length * 0.5)],
        p95: frames[Math.floor(frames.length * 0.95)],
        p99: frames[Math.floor(frames.length * 0.99)],
        slow: frames.filter((x) => x > 33.5).length,
        transfer: performance.getEntriesByType('resource').reduce((s, e) => s + e.transferSize, 0),
      }
    })
    results.push({ name, ...data })
    console.log(name, data.fps, data.p95, data.dpr)
  }
  await page.goto(url)
  await page.waitForSelector('#hero')
  await report('reveal')
  for (let i = 0; i < 6; i++) {
    await page.mouse.wheel(0, 300)
    await wait(980)
    assert.equal(await page.getAttribute('[aria-pressed=true]', 'data-index'), String(i))
  }
  await report('stations')
  await page.click('#op')
  await page.click('#spin')
  await wait(30000)
  await report('rotation')
  assert.equal(await page.locator('aside button:disabled').count(), 8)
  await page.click('#op')
  await page.click('#play')
  await wait(800)
  await page.click('#play')
  const transform = () => page.locator('.track b').evaluate((el) => el.style.transform)
  const before = await transform()
  await wait(300)
  assert.equal(await transform(), before)
  await page.click('#skip')
  await page.waitForSelector('#hero')
  await page.keyboard.press('ArrowDown')
  await page.waitForSelector('#inspection')
  await page.keyboard.press('Escape')
  await page.waitForSelector('#hero')
  await page.click('#evidence')
  assert.equal(await page.locator('dialog a').count(), 6)
  await page.keyboard.press('Escape')
  await page.close()
  const phone = await browser.newPage({
    viewport: { width: 390, height: 844 },
    hasTouch: true,
    isMobile: true,
    reducedMotion: 'reduce',
  })
  await phone.goto(url)
  await phone.waitForSelector('#hero')
  await phone.tap('#explore')
  await phone.tap('[data-index="1"]')
  assert.equal(await phone.innerText('#inspection h1'), 'Coupling')
  await phone.tap('#op')
  assert(await phone.evaluate(() => document.documentElement.scrollWidth === innerWidth))
  await phone.tap('#menu')
  await phone.tap('#home')
  await phone.evaluate(() =>
    document
      .querySelector('canvas')
      .getContext('webgl2')
      .getExtension('WEBGL_lose_context')
      .loseContext(),
  )
  await phone.waitForSelector('#fallback')
  await phone.tap('#op')
  assert(await phone.isVisible('aside'))
  assert.deepEqual(errors, [])
  writeFileSync('../review/performance.json', JSON.stringify(results, null, 2))
  console.log('Interaction checks passed')
} finally {
  await browser.close()
}
