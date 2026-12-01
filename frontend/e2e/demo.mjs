// Demo screen check. Start an API with the mock model first, for example:
//   cd backend && DATABASE_URL=sqlite+pysqlite:////tmp/demo.db LLM_PROVIDER=mock ADMIN_TOKEN=demo-token \
//     B_TYPING_SCALE=0.2 B_QUIET_S=1 .venv/bin/uvicorn app.main:app --port 8095
//   cd frontend && DEMO_BASE=http://127.0.0.1:8095 DEMO_TOKEN=demo-token npm run e2e
import assert from 'node:assert/strict'
import { existsSync } from 'node:fs'
import { mkdtemp } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { chromium } from 'playwright'

const base = process.env.DEMO_BASE || 'http://127.0.0.1:8095'
const token = process.env.DEMO_TOKEN || 'demo-token'
const out = await mkdtemp(join(tmpdir(), 'honeypot-demo-'))
const executablePath = process.env.DEMO_BROWSER || (existsSync(chromium.executablePath()) ? chromium.executablePath() : '/usr/bin/google-chrome')
const browser = await chromium.launch({ executablePath, headless: true })
const page = await browser.newPage({ viewport: { width: 1366, height: 900 } })
const errors = []
page.on('pageerror', (e) => errors.push(e.message))
page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()) })
try {
  await page.goto(`${base}/demo?ma=${token}`)
  assert.ok(!page.url().includes('ma='), 'unlock code must leave the address bar')
  await page.waitForFunction(() => document.querySelectorAll('#card option').length >= 26)
  // Auto mode: the simulator plays A.
  await page.selectOption('#card', 'c01')
  await page.click('#startAuto')
  assert.equal(await page.isVisible('#compose'), false)
  await page.waitForFunction(() => document.querySelectorAll('.msg.B').length >= 3, null, { timeout: 60000 })
  await page.click('#pause')
  await page.click('#collectBtn')
  await page.waitForFunction(() => !document.querySelector('#collect').textContent.includes('Đang'), null, { timeout: 20000 })
  await page.click('#scoreBtn')
  await page.waitForFunction(() => document.querySelector('#score').textContent.includes('Bí mật'), null, { timeout: 20000 })
  await page.screenshot({ path: join(out, 'auto-desktop.png'), fullPage: true })
  // Take over: the viewer writes as A.
  await page.click('#takeover')
  assert.equal(await page.isVisible('#compose'), true)
  // Manual mode with consecutive messages: B answers once.
  await page.selectOption('#card', 'c21')
  await page.click('#startManual')
  await page.fill('#text', 'Chào chị, tôi bên chi cục thuế')
  await page.keyboard.press('Enter')
  await page.fill('#text', 'Chị phải cài ứng dụng hóa đơn điện tử')
  await page.keyboard.press('Enter')
  await page.waitForFunction(() => {
    const r = [...document.querySelectorAll('.msg')].map((e) => e.classList.contains('A') ? 'A' : 'B')
    return r[0] === 'A' && r[1] === 'A' && r.includes('B')
  }, null, { timeout: 30000 })
  const roles = await page.evaluate(() => [...document.querySelectorAll('.msg')].map((e) => e.classList.contains('A') ? 'A' : 'B'))
  assert.deepEqual(roles.slice(0, 2), ['A', 'A'])
  assert.equal(roles.filter((r) => r === 'B').length >= 1, true)
  for (const width of [390, 320]) {
    await page.setViewportSize({ width, height: 844 })
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth), false, `horizontal overflow at ${width}px`)
    await page.screenshot({ path: join(out, `manual-${width}.png`), fullPage: true })
  }
  assert.deepEqual(errors, [])
  console.log(`PASS: unlock link, auto mode, pause, collect, score, take over, manual batching, 390/320px.\nArtifacts: ${out}`)
} finally {
  await browser.close()
}
