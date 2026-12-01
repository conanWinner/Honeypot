// Run with a preview server: PRODUCT_BASE=http://127.0.0.1:4180 node e2e/product.mjs
// API responses are intercepted. No requests reach the real backend.
import assert from 'node:assert/strict'
import { existsSync } from 'node:fs'
import { mkdtemp } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { chromium } from 'playwright'

const base = process.env.PRODUCT_BASE || 'http://127.0.0.1:4180'
const out = await mkdtemp(join(tmpdir(), 'honeypot-product-'))
const executablePath = process.env.PRODUCT_BROWSER || (existsSync(chromium.executablePath()) ? chromium.executablePath() : '/usr/bin/google-chrome')
const context = await chromium.launchPersistentContext(join(out, 'browser'), { executablePath, headless: true, viewport: { width: 1366, height: 900 }, acceptDownloads: true })
const page = await context.newPage()
const errors = []
const requests = []
page.on('pageerror', (error) => errors.push(error.message))
const draft = {
  id: 'private-draft', title: 'Bản chờ riêng tư', category: 'police', category_label: 'Giả công an',
  channel: 'web', channel_label: 'Web', brand: '', summary: 'Nội dung đang chờ duyệt.',
  status: 'pending', relation: 'new_root', parent_id: null, merge_target: null, hooks: [],
  red_flags: [], steps: [], sources: [], advice: 'Kiểm tra lại.', first_seen: '2026-11-29',
  last_seen: '2026-11-29', occurrence_count: 1, variants: [], has_embedding: false,
}
await context.route('**/api/**', async (route) => {
  const request = route.request()
  const path = new URL(request.url()).pathname
  const authorized = request.headers()['x-admin-token'] === 'test-token'
  requests.push({ path, authorized })
  const reply = (body, status = 200) => route.fulfill({ status, contentType: 'application/json', body: JSON.stringify(body) })
  if (path === '/api/health') return reply({ ok: true, admin_open: false, llm: { provider: 'mock', model: 'mock', mock: true }, embeddings: { ready: 0, published: 48, mock: true }, database: 'sqlite' })
  if (path === '/api/health/llm') return reply({ ok: true, mock: true })
  if (path.startsWith('/api/moderation')) {
    if (!authorized) return reply({ detail: 'Thiếu hoặc sai mã quản trị.' }, 401)
    return reply(path === '/api/moderation' ? [draft] : draft)
  }
  if (path === '/api/intel/destinations') {
    if (!authorized) return reply({ detail: 'Thiếu hoặc sai mã quản trị.' }, 401)
    if (new URL(request.url()).searchParams.get('format') === 'csv') return route.fulfill({ contentType: 'text/csv', body: 'loai,so\nngan_hang,001234567890\n' })
    return reply({ items: [], total: 0, confirmed: 0 })
  }
  return reply({ detail: 'Unexpected API request in product test' }, 404)
})

try {
  await page.goto(`${base}/gioi-thieu`)
  await page.getByRole('heading', { level: 1, name: /Có tin đáng ngờ/ }).waitFor()
  await page.getByText('Minh họa kênh hỗ trợ riêng · chưa phải kết nối thật').waitFor()
  for (const name of ['Telegram', 'Zalo', 'Facebook / Messenger']) await page.getByRole('heading', { name, exact: true }).waitFor()
  await page.screenshot({ path: join(out, 'about-desktop.png'), fullPage: true })
  for (const width of [390, 320]) {
    await page.setViewportSize({ width, height: 844 })
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth), false, `horizontal overflow at ${width}px`)
    await page.getByRole('link', { name: 'Giới thiệu', exact: true }).waitFor({ state: 'visible' })
    await page.screenshot({ path: join(out, `about-${width}.png`), fullPage: true })
  }
  await page.setViewportSize({ width: 1366, height: 900 })
  await page.getByRole('link', { name: 'Thử agent trên web' }).click()
  await page.getByRole('heading', { name: 'Mở phòng phân tích' }).waitFor()
  await page.getByLabel('Mã quản trị', { exact: true }).fill('wrong')
  await page.getByRole('button', { name: 'Mở phòng phân tích', exact: true }).click()
  await page.getByRole('alert').filter({ hasText: 'Thiếu hoặc sai mã quản trị.' }).waitFor()
  await page.getByLabel('Mã quản trị', { exact: true }).fill('test-token')
  await page.getByRole('button', { name: 'Mở phòng phân tích', exact: true }).click()
  await page.getByRole('button', { name: 'Khóa phòng phân tích' }).waitFor()
  await page.getByRole('link', { name: 'Kiểm duyệt', exact: true }).click()
  await page.getByRole('link', { name: draft.title, exact: true }).click()
  await page.getByRole('heading', { level: 1, name: draft.title }).waitFor()
  assert.match(page.url(), /phan-tich\/kiem-duyet\/private-draft/)
  assert(requests.some(({ path, authorized }) => path === '/api/moderation/private-draft' && authorized))
  await page.getByRole('link', { name: 'Nơi nhận tiền', exact: true }).click()
  const downloaded = page.waitForEvent('download')
  await page.getByRole('button', { name: 'Tải CSV', exact: true }).click()
  await (await downloaded).saveAs(join(out, 'destinations.csv'))
  assert(requests.some(({ path, authorized }) => path === '/api/intel/destinations' && authorized))
  await page.getByRole('button', { name: 'Khóa phòng phân tích' }).click()
  await page.getByRole('heading', { name: 'Mở phòng phân tích' }).waitFor()
  assert.equal(await page.evaluate(() => localStorage.getItem('gianan-admin')), null)
  // Unlock link: the code is stored, stripped from the address bar and kept after reload.
  await page.goto(`${base}/phan-tich/kiem-duyet?ma=test-token`)
  await page.getByRole('button', { name: 'Khóa phòng phân tích' }).waitFor()
  assert.equal(new URL(page.url()).search, '')
  await page.reload()
  await page.getByRole('button', { name: 'Khóa phòng phân tích' }).waitFor()
  await page.getByRole('button', { name: 'Khóa phòng phân tích' }).click()
  await page.getByRole('heading', { name: 'Mở phòng phân tích' }).waitFor()
  // A wrong code in the link is forgotten and the form explains why.
  await page.goto(`${base}/phan-tich/kiem-duyet?ma=wrong`)
  await page.getByRole('alert').filter({ hasText: 'mã trong link không đúng' }).waitFor()
  assert.equal(await page.evaluate(() => localStorage.getItem('gianan-admin')), null)
  assert.deepEqual(errors, [])
  console.log(`PASS: intro, 390/320px layout, login errors, operator access, private preview, authenticated CSV, logout, unlock link.\nArtifacts: ${out}`)
} finally {
  await context.close()
}
