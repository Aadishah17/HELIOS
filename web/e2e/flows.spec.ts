import { expect } from '@playwright/test'
import { intercepted, test, countRequests } from './budget'
import type { Envelope, LensInput, LensResult, Saved } from '../src/contracts'
import {
  area,
  assertMapControls,
  assertRoute,
  audit,
  button,
  lens,
  open,
  referenceValues,
  response,
  shot,
  tab,
} from './helpers'
import { readFileSync } from 'node:fs'
const reference = JSON.parse(readFileSync('../contracts/lens-reference.json', 'utf8'))

test('calibration survives view transforms and sends only numeric measurements', async ({
  page,
}) => {
  await open(page, 'lens')
  await button(page, 'Photo').click()
  const upload = page.getByLabel('Choose a photo')
  await upload.setInputFiles({
    name: 'bad.png',
    mimeType: 'image/png',
    buffer: Buffer.from('invalid image'),
  })
  await expect(page.getByRole('alert')).toContainText('valid still')
  await upload.setInputFiles('../contracts/lens-reference.png')
  await expect(page.getByRole('dialog')).toContainText('Mark base')
  const stage = page.locator('.stage')
  await stage.click({ position: { x: 125, y: 120 } })
  await expect(button(page, 'Base')).toHaveAttribute('aria-pressed', 'false')
  await button(page, 'Close').click()
  await button(page, 'Delete').click()
  await expect(page.locator('.photo-preview')).toHaveCount(0)
  await button(page, 'Load synthetic example').click()
  await button(page, 'Edit points').click()
  await shot(page, 'lens-calibration')
  await audit(page)
  await button(page, 'Rotate right').click()
  await button(page, 'Zoom into photo').click()
  await button(page, 'Pan').click()
  await stage.dragTo(stage, {
    sourcePosition: { x: 160, y: 170 },
    targetPosition: { x: 210, y: 200 },
  })
  await button(page, 'Use calibration').click()
  const estimate = response(page, 'lens/estimate')
  await button(page, 'Estimate time').click()
  const result = await estimate
  const body = result.request().postDataJSON() as LensInput
  expect(body.calibration).toEqual(reference.calibration)
  expect(JSON.stringify(body)).not.toMatch(/blob:|data:|image\/|base64|EXIF/i)
  const calculated = ((await result.json()) as Envelope<LensResult>).data
  expect(calculated).toEqual(referenceValues(lens))
  await button(page, 'Reconstruct in Twin').waitFor()
  await shot(page, 'lens-candidates')
  const active = page.waitForResponse(
    (r) =>
      r.url().endsWith('/simulation/winterverse') &&
      r.ok() &&
      r.request().postDataJSON().walk.departure === lens.candidates[0]!.time,
  )
  await button(page, 'Reconstruct in Twin').click()
  await active
  await expect(page.getByLabel('Departure time', { exact: true })).toHaveValue(
    lens.candidates[0]!.time.slice(11, 16),
  )
  await expect(page.getByText('Reconstructed shadow')).toBeVisible()
  await shot(page, 'lens-reconstruction')
  await button(page, 'Cold wave').click()
  await expect(page.getByText('Reconstructed shadow')).toBeVisible()
  await button(page, 'Share result back').click()
  await expect(page.getByRole('dialog')).toContainText('No photograph')
  await button(page, 'Close').click()
  await button(page, 'Next hour').click()
  await expect(page.getByText('Reconstructed shadow')).toHaveCount(0)
})

test('manual measurement preserves ambiguity, rejects invalid ranges and supports no match', async ({
  page,
}) => {
  await open(page, 'lens')
  await page.getByLabel('Height (m)').fill('1.2')
  await page.getByLabel('Shadow length (m)').fill('2.49')
  const until = page.getByLabel('Until (optional)')
  const estimates: string[] = []
  page.on('request', (request) => {
    if (request.url().endsWith('/lens/estimate')) estimates.push(request.method())
  })
  await until.fill('2026-12-29')
  await button(page, 'Estimate time').click()
  if (await until.evaluate((e: HTMLInputElement) => e.type === 'date')) {
    expect(await until.evaluate((e: HTMLInputElement) => e.validity.rangeOverflow)).toBe(true)
  } else {
    await expect(page.getByRole('alert')).toContainText('seven consecutive days')
    const day = page.getByLabel('Date (IST)', { exact: true })
    const previous = await day.inputValue()
    await day.fill('2026-')
    await button(page, 'Estimate time').click()
    await expect(page.getByRole('alert')).toContainText('valid date')
    await day.fill(previous)
  }
  expect(estimates).toHaveLength(0)
  await until.fill('')
  await button(page, 'Estimate time').click()
  await expect(button(page, 'Reconstruct in Twin')).toHaveCount(2)
  await page.getByLabel('True bearing (°)').fill('180')
  await button(page, 'Estimate time').click()
  await expect(page.getByRole('alert')).toContainText('No plausible match')
  await page.getByLabel('True bearing (°)').fill('')
  await page.getByLabel('Longitude (°E)').fill('72.83')
  await page.getByLabel('Latitude (°N)').fill('19.1')
  await button(page, 'Estimate time').click()
  await button(page, 'Reconstruct in Twin').first().click()
  await expect(page.getByText('Reference scene outside this map')).toBeVisible()
})

test('read-only transfer, encrypted reload, manual code, revocation and deletion', async ({
  page,
  browser,
}) => {
  const reader = await browser.newPage({ baseURL: 'http://127.0.0.1:4174' })
  countRequests(reader)
  let created: Saved | undefined
  let phase = 'startup'
  try {
    await open(page, 'twin')
    await button(page, 'Winterverse').click()
    await button(page, 'Cold wave').click()
    await button(page, '50-storey study').click()
    await button(page, 'Explore hourly effects').waitFor()
    phase = 'store'
    await button(page, 'Share scenario').click()
    const save = response(page, 'scenarios')
    await button(page, 'Create read-only link').click()
    created = ((await (await save).json()) as Envelope<Saved>).data
    await page.locator('.qr svg').waitFor()
    const token = await page.getByLabel('Manual code', { exact: true }).inputValue()
    const url = await page.getByLabel('Share link', { exact: true }).inputValue()
    if (!url.endsWith('/share#' + token) || url.includes(created.ownerKey))
      throw new Error('unsafe')
    phase = 'credential isolation'
    const cipher = await page.evaluate(() => JSON.stringify([localStorage, sessionStorage]))
    if (cipher.includes(token) || cipher.includes(created.ownerKey)) throw new Error('unsafe')
    phase = 'resolve and freeze'
    await reader.goto('/saved')
    await button(reader, 'Open shared snapshot').click()
    await reader.getByLabel('Share code or link').fill(url)
    const frozen = response(reader, 'shares/resolve')
    const simulations: string[] = []
    reader.on('request', (request) => {
      if (request.url().endsWith('/simulation/winterverse')) simulations.push('live')
    })
    await reader.getByRole('dialog').getByRole('button', { name: 'Open shared snapshot' }).click()
    const original = (await (await frozen).json()).data
    if (JSON.stringify(original) !== JSON.stringify(created.snapshot)) throw new Error('mismatch')
    await reader.getByText('Read-only snapshot', { exact: true }).waitFor()
    await reader.getByText('24-hour simulation').waitFor()
    if (simulations.length || !(await button(reader, 'Cold wave').isDisabled()))
      throw new Error('immutable')
    phase = 'edit a copy'
    await button(reader, 'Recalculate with current conditions').click()
    await expect(button(reader, 'Cold wave')).toBeEnabled()
    await expect(button(reader, '50-storey study')).toHaveAttribute('aria-pressed', 'true')
    phase = 'restore owner'
    await page.reload()
    await tab(page, 'Saved')
    await button(page, 'Revoke link').click()
    await button(page, 'Revoke link').waitFor({ state: 'detached' })
    const revoked = await reader.request.post('/api/v1/shares/resolve', { data: { token } })
    if (![404, 410].includes(revoked.status())) throw new Error('still resolves')
    await button(page, 'Open').click()
    await page.getByText('Read-only snapshot', { exact: true }).waitFor()
    await button(page, 'Launch Demo').click()
    await assertRoute(page)
    phase = 'delete'
    await tab(page, 'Saved')
    await button(page, 'Delete').click()
    await button(page, 'Confirm delete').click()
    await page.getByText(/No snapshots/).waitFor()
    created = undefined
  } catch {
    throw new Error(
      'Transfer test failed during ' + phase + '. Details withheld to avoid recording credentials.',
    )
  } finally {
    if (created) {
      await page.request.delete('/api/v1/scenarios/' + created.snapshot.id, {
        headers: { Authorization: 'Bearer ' + created.ownerKey },
      })
    }
    await reader.close()
    await page.close()
  }
})

intercepted(
  'two overlapping saves remain manageable after closing and reloading',
  async ({ page }) => {
    const created: Saved[] = []
    let cleaned = true
    let release!: () => void
    const delayed = new Promise<void>((resolve) => {
      release = resolve
    })
    let phase = 'startup'
    try {
      await open(page)
      await page.route('**/api/v1/scenarios', async (route) => {
        const upstream = await route.fetch()
        created.push(((await upstream.json()) as Envelope<Saved>).data)
        if (created.length === 1) await delayed
        await route.fulfill({ response: upstream })
      })
      phase = 'dismiss the first save while its response is pending'
      await button(page, 'Save').click()
      await button(page, 'Save snapshot').click()
      await expect.poll(() => created.length).toBe(1)
      await button(page, 'Close').click()
      phase = 'finish the second save first'
      await button(page, 'Save').click()
      await button(page, 'Save snapshot').click()
      await page.getByText(/Saved to this tab/).waitFor()
      await tab(page, 'Saved')
      const rows = page.getByRole('button', { name: 'Open', exact: true })
      await expect(rows).toHaveCount(1)
      const size = await page.evaluate(() => JSON.stringify(sessionStorage).length)
      phase = 'merge the late save into the owner list'
      release()
      await expect(rows).toHaveCount(2, { timeout: 5000 })
      await page.waitForFunction((first) => JSON.stringify(sessionStorage).length > first, size)
      phase = 'restore both records from encrypted tab storage'
      await page.reload()
      await expect(rows).toHaveCount(2)
    } catch {
      throw new Error('Concurrent save test failed during ' + phase + '. Details withheld.')
    } finally {
      release()
      for (const record of created) {
        const removed = await page.request
          .delete('/api/v1/scenarios/' + record.snapshot.id, {
            headers: { Authorization: 'Bearer ' + record.ownerKey },
          })
          .catch(() => null)
        if (!removed?.ok()) cleaned = false
      }
      await page.close()
    }
    expect(cleaned, 'Both temporary scenarios were removed').toBe(true)
  },
)

intercepted('check consent, expiry, invalid links and incompatible maps', async ({ page }) => {
  await open(page)
  await page.getByRole('button', { name: /Choose origin/ }).click()
  await page
    .getByRole('dialog')
    .getByRole('button', { name: /Gate No 2/ })
    .click()
  await button(page, 'Share walk').click()
  await expect(button(page, 'Create read-only link')).toBeDisabled()
  await page.getByLabel('Include my selected locations').check()
  await expect(button(page, 'Create read-only link')).toBeEnabled()
  await button(page, 'Close').click()
  await tab(page, 'Saved')
  await button(page, 'Open shared snapshot').click()
  const dialog = page.getByRole('dialog')
  const submit = () => dialog.getByRole('button', { name: 'Open shared snapshot' }).click()
  await page.getByLabel('Share code or link').fill('https://invalid.example/share#wrong')
  await submit()
  await expect(dialog).toContainText('43-character')
  let reply: 'expired' | 'missingArea' | 'differentMap' = 'expired'
  const datasetVersion = area.datasetVersion + '-mismatch'
  await page.route('**/api/v1/shares/resolve', (route) => {
    if (reply === 'expired') {
      return route.fulfill({ status: 410, json: { error: { message: 'This share expired.' } } })
    }
    const walk = reply === 'missingArea' ? {} : { ...area.demo, datasetVersion }
    return route.fulfill({
      json: {
        meta: { source: 'local', scenarioVersion: 1, calculationId: 'mock', datasetVersion },
        data: { datasetVersion, scenario: { walk } },
      },
    })
  })
  await page.getByLabel('Share code or link').fill('x'.repeat(43))
  await submit()
  await expect(dialog).toContainText('expired')
  reply = 'missingArea'
  await submit()
  await expect(dialog).toContainText('no neighbourhood')
  reply = 'differentMap'
  await submit()
  await expect(dialog).toContainText('different map')
  await button(page, 'Close').click()
})

intercepted(
  'Thermal recovers from one short gateway limit without a manual refresh',
  async ({ page }) => {
    const attempts: number[] = []
    await page.route('**/api/v1/thermal/grid', async (route) => {
      attempts.push(Date.now())
      if (attempts.length === 1) {
        await route.fulfill({ status: 429, json: { message: 'Too Many Requests' } })
      } else {
        await route.continue()
      }
    })
    await open(page)
    await tab(page, 'Thermal')
    await page.getByText(/Grid readings/).waitFor()
    expect(attempts).toHaveLength(2)
    expect(attempts[1]! - attempts[0]!).toBeGreaterThanOrEqual(900)
  },
)

test('public-only PWA caches the pristine demo, works after an offline reload and can be cleared', async ({
  page,
  context,
}) => {
  await open(page)
  await page.evaluate(() => navigator.serviceWorker.ready)
  await button(page, 'More detour').click()
  await button(page, 'Settings').click()
  await button(page, 'Save public demo').click()
  await page.getByText(/Public demo saved/).waitFor()
  await button(page, 'Done').click()
  const keys = await page.evaluate(async () => {
    const cacheNames = await caches.keys()
    return Promise.all(
      cacheNames.map(async (name) => ({
        name,
        paths: (await (await caches.open(name)).keys()).map((r) => new URL(r.url).pathname),
      })),
    )
  })
  expect(
    keys.every((k) => k.paths.every((p) => !p.startsWith('/api/') && !p.includes('/share'))),
  ).toBe(true)
  await context.setOffline(true)
  await page.reload()
  await expect(page.getByRole('alert')).toContainText('Offline')
  const notices = await page.evaluate(async () => (await fetch('/NOTICES.txt')).text())
  for (const term of ['Inter Project', 'Space Grotesk', 'JetBrains', 'Gary Court', 'OpenStreetMap'])
    expect(notices).toContain(term)
  await assertRoute(page)
  await expect(page.getByRole('spinbutton')).toHaveValue('3')
  await expect(page.getByRole('spinbutton')).toBeDisabled()
  for (const [width, height] of [
    [320, 568],
    [320, 640],
    [360, 740],
    [390, 844],
    [844, 390],
    [1440, 900],
  ] as const) {
    await page.setViewportSize({ width, height })
    const warning = page.getByRole('alert')
    await expect(warning).toBeInViewport({ ratio: 0.99 })
    await expect(page.locator('.solar-compass')).toBeInViewport({ ratio: 0.99 })
    await assertMapControls(page)
    if (width <= 645) await expect(button(page, 'Walk details')).toBeInViewport({ ratio: 0.98 })
    const bottom = await warning.evaluate((el) => el.getBoundingClientRect().bottom)
    const top = await page.getByRole('main').evaluate((el) => el.getBoundingClientRect().top)
    expect(
      bottom,
      `Offline warning covers the workspace at ${width} × ${height}`,
    ).toBeLessThanOrEqual(top)
  }
  await tab(page, 'Twin')
  await button(page, 'Winterverse').click()
  await expect(page.locator('.winter-summary')).toBeVisible()
  await expect(page.locator('.source-note')).toContainText('Offline copy')
  await shot(page, 'offline')
  await tab(page, 'Thermal')
  await page.getByText(/Grid readings/).waitFor()
  const refreshed = response(page, 'thermal/grid')
  await context.setOffline(false)
  await page.locator('.network-warning').waitFor({ state: 'hidden' })
  await refreshed
  await button(page, 'Settings').click()
  await button(page, 'Clear demo').click()
  await expect(button(page, 'Save public demo')).toBeVisible()
  expect(await page.evaluate(() => caches.has('helios-public-demo-v1'))).toBe(false)
})
