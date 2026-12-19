import { expect } from '@playwright/test'
import { test } from './budget'
import type { Comparison, Envelope, WinterReport, Change } from '../src/contracts'
import {
  area,
  assertRoute,
  audit,
  baseline,
  button,
  open,
  referenceValues,
  response,
  shot,
  tab,
  winter,
} from './helpers'
import { duration } from '../src/format'
import { present } from '../src/winter/model'

test('closing a dialog restores keyboard focus to the opener', async ({ page }) => {
  await open(page)
  const help = button(page, 'Help')
  await help.focus()
  for (const key of ['Escape', 'Enter']) {
    await page.keyboard.press('Enter')
    await expect(button(page, 'Close')).toBeFocused()
    await page.keyboard.press(key)
    await expect(page.getByRole('dialog')).toHaveCount(0)
    await expect(help).toBeFocused()
  }
  await page.getByRole('button', { name: /Choose origin/ }).click()
  await button(page, 'Set on map').click()
  await help.click()
  await expect(button(page, 'Close')).toBeFocused()
  await page.keyboard.press('Escape')
  await expect(button(page, 'Cancel selection')).toBeVisible()
  await page.keyboard.press('Escape')
  await expect(button(page, 'Cancel selection')).toHaveCount(0)
  await expect(page.locator('.panel')).toHaveClass(/normal/)
})

test('incomplete clock edits preserve the last valid walk', async ({ page }) => {
  await open(page)
  for (const [label, draft] of [
    ['Local date', '2026-02-31'],
    ['Departure time', '08:7'],
  ] as const) {
    const input = page.getByLabel(label, { exact: true })
    const previous = await input.inputValue()
    const text = await input.evaluate((e: HTMLInputElement) => e.type === 'text')
    await input.fill(text ? draft : '')
    if (text) await expect(input).toHaveAttribute('aria-invalid', 'true')
    await input.blur()
    await expect(input).toHaveValue(previous)
  }
  await assertRoute(page)
})

test('live route, endpoint selection, budget, input updates, playback, nighttime and recovery', async ({
  page,
}) => {
  const errors: string[] = []
  page.on('pageerror', (error) => errors.push(error.name))
  await open(page)
  await expect(page.locator('.map-canvas[data-engine]')).toHaveAttribute('data-engine', 'webgl')
  await assertRoute(page)
  const best = baseline.routes.find((r) => r.preference === baseline.recommended)!
  await expect(page.locator('.panel-body .gain')).toContainText(duration(best.gainedSunSeconds))
  await expect(page.locator('.panel-body .gain')).toContainText(duration(best.addedSeconds))
  await shot(page, 'desktop')
  await audit(page)
  await page.getByRole('button', { name: /Choose origin/ }).click()
  await page.getByRole('searchbox').fill('Gate No 3')
  await page
    .getByRole('dialog')
    .getByRole('button', { name: /Rajiv Chowk Metro Gate No 3/ })
    .click()
  await page.getByRole('button', { name: /Choose destination/ }).click()
  await page.getByRole('searchbox').fill('Palika')
  await page
    .getByRole('dialog')
    .getByRole('button', { name: /Palika Park/ })
    .click()
  const compare = response(page, 'routes/compare')
  await button(page, 'Compare walks').click()
  expect((await (await compare).json()).data).toEqual(referenceValues(baseline))
  await button(page, 'Swap endpoints').click()
  await expect(page.locator('.endpoint').first()).toContainText('Palika')
  await button(page, 'Swap endpoints').click()
  await button(page, 'Use 25% instead').click()
  await expect(page.getByRole('spinbutton')).toHaveValue('25')
  const noBudget = response(page, 'routes/compare')
  await page.getByRole('spinbutton').fill('0')
  const payload = (await (await noBudget).json()) as Envelope<Comparison>
  expect(payload.data.routes.every((r) => r.addedSeconds < 1e-6)).toBe(true)
  await button(page, 'Use 3 min instead').click()
  for (const name of ['Balanced', 'Shaded', 'Fastest', 'Sunniest']) {
    await button(page, name).click()
    await expect(button(page, name)).toHaveAttribute('aria-pressed', 'true')
  }
  await button(page, 'Show sun & shade').click()
  await expect(page.locator('.exposure-key')).toBeVisible()
  await page.getByTitle('View Sunniest route details').click()
  await expect(page.getByRole('dialog')).toContainText(best.id)
  await page.keyboard.press('Escape')
  await expect(page.getByRole('dialog')).toHaveCount(0)
  const morning = page.locator('.panel-body .gain')
  const change = response(page, 'routes/compare')
  await page.getByLabel('Local time', { exact: true }).fill('870')
  const afternoon = await (await change).json()
  expect(afternoon.data.routes[0].sunSeconds).not.toBe(baseline.routes[0]!.sunSeconds)
  await expect(morning).toBeVisible()
  await button(page, 'Play sunlight').click()
  await expect
    .poll(() => page.getByLabel('Local time', { exact: true }).inputValue())
    .not.toBe('870')
  await button(page, 'Pause playback').click()
  await page.getByLabel('Departure time', { exact: true }).fill('22:00')
  await expect(morning).toContainText('No daylight')
  await expect(page.locator('.walk-row')).toHaveCount(1)
  await page.getByTitle('View Fastest route details').click()
  await expect(page.getByRole('dialog')).toContainText('Night')
  await button(page, 'Close').click()
  await button(page, 'Launch Demo').click()
  await assertRoute(page)
  await button(page, 'Switch to 2D').click()
  await expect(button(page, 'Switch to 3D')).toBeVisible()
  await button(page, 'Map layers').click()
  await page.getByRole('checkbox', { name: 'Walks and endpoints' }).uncheck()
  await button(page, 'Done').click()
  await expect(page.locator('.map-pin')).toHaveCount(0)
  await button(page, 'Launch Demo').click()
  await expect(button(page, 'Switch to 2D')).toBeVisible()
  expect(errors).toEqual([])
})

test('Twin tower and undo restore matching analytical results', async ({ page }) => {
  await open(page, 'twin')
  const changed = response(page, 'simulation/compare')
  await button(page, 'Add demo tower').click()
  const { data } = (await (await changed).json()) as Envelope<Change>
  expect(data.fixedAfter.sunSeconds).toBeLessThanOrEqual(data.fixedBefore.sunSeconds + 1e-6)
  expect(data.after.point.dailySunMinutes).toBeLessThan(data.before.point.dailySunMinutes)
  await expect(page.getByText('Skyline impact', { exact: true })).toBeVisible()
  const comfort = page.locator('.impact tr').filter({ hasText: 'Point comfort' })
  await expect(comfort.locator('td')).toHaveText([
    data.before.point.comfort.toFixed(1) + '/100',
    data.after.point.comfort.toFixed(1) + '/100',
  ])
  await shot(page, 'twin')
  await button(page, 'Undo').click()
  await expect(button(page, 'Add demo tower')).toBeVisible()
  await assertRoute(page)
  await button(page, 'Redo').click()
  await expect(page.locator('#heightM')).toHaveValue(String(area.parcel.heightM))
  await page.locator('#heightM').fill('85')
  await page.locator('#rotationDeg').fill('27')
  await page.getByText('Fine-tune position').click()
  await button(page, 'North').click()
  await button(page, 'Reset skyline').click()
  await expect(page.getByText('Skyline impact', { exact: true })).toHaveCount(0)
  await button(page, 'Launch Demo').click()
  await assertRoute(page)
})

test('Winterverse shows the three matched runs, 24 hours, grid constraints, lag and capacity', async ({
  page,
}) => {
  await open(page, 'twin')
  await button(page, 'Winterverse').click()
  await button(page, 'Cold wave').click()
  const result = page.waitForResponse(
    (r) =>
      r.url().endsWith('/simulation/winterverse') &&
      r.request().postDataJSON().walk.edits[0]?.heightM === 160 &&
      r.ok(),
  )
  await button(page, '50-storey study').click()
  const actual = ((await (await result).json()) as Envelope<WinterReport>).data
  expect(actual).toEqual(referenceValues(winter))
  await expect(page.locator('.winter-summary')).toContainText(
    present(Math.round(winter.scenario.totals.heatDemandKwh)),
  )
  await expect(page.locator('.winter-summary')).toContainText('15.0 min')
  await expect(button(page, 'Explore hourly effects')).toBeInViewport({ ratio: 0.99 })
  await shot(page, 'winterverse')
  await audit(page)
  await button(page, 'Explore hourly effects').click()
  const dialog = page.getByRole('dialog')
  await expect(dialog).toContainText(present(Math.round(winter.scenario.totals.vehicleDelayHours)))
  await expect(dialog).toContainText('Palika Park')
  await shot(page, 'hourly')
  await audit(page)
  await dialog.getByRole('button', { name: 'Skyline change' }).press('Enter')
  await expect(dialog.getByRole('slider')).toHaveAttribute('aria-valuetext', /\+0\.17 kWh heat/)
  await dialog.getByLabel('Hourly measure').selectOption('solarGainKwh')
  await expect(dialog.getByRole('slider')).toHaveAttribute('aria-valuetext', /−0\.17 kWh heat/)
  await audit(page)
  await dialog.getByLabel('Hourly measure').selectOption('occupancy')
  await dialog.getByRole('slider').fill('11')
  await button(page, 'All hours').click()
  const scroller = dialog.getByRole('region', { name: 'Simulation values by run' })
  await expect(scroller).toHaveAttribute('data-more', '')
  await scroller.focus()
  await scroller.press('End')
  await expect(scroller).not.toHaveAttribute('data-more', '')
  await expect
    .poll(() => scroller.evaluate((el) => el.scrollHeight - el.scrollTop - el.clientHeight))
    .toBeLessThanOrEqual(1)
  await expect(dialog.locator('.winter-table tbody tr')).toHaveCount(24)
  await dialog.getByRole('button', { name: 'All runs' }).click()
  await expect(dialog).toContainText('12 / 24')
  await button(page, 'Hour 12').click()
  await expect(dialog).toContainText('Departures')
  await button(page, 'Close').click()
  await button(page, 'Assumptions').click()
  await page.getByLabel('Shelter places').fill('60')
  await button(page, 'Apply settings').click()
  await expect(dialog).toContainText('exceeds shelter capacity')
  await page.getByLabel('Shelter places').fill('120')
  await button(page, 'Apply settings').click()
  await expect(page.locator('.winter-summary')).toContainText('120 / 120')
  await button(page, 'Explore hourly effects').click()
  await expect(
    dialog.locator('tr').filter({ hasText: 'Peak waiting' }).locator('td').nth(2),
  ).not.toHaveText('0')
  await button(page, 'Close').click()
  await button(page, 'Assumptions').click()
  await page.getByLabel('Reference air (°C)').fill('9.5')
  await button(page, 'Apply settings').click()
  const fog = page.waitForResponse(
    (r) =>
      r.url().endsWith('/simulation/winterverse') &&
      r.ok() &&
      r.request().postDataJSON().walk.weather.airC === 9.5 &&
      r.request().postDataJSON().walk.weather.fogPct === 90,
  )
  await button(page, 'Fog only · 9.5 °C').click()
  const fogRun = ((await (await fog).json()) as Envelope<WinterReport>).data
  expect(fogRun.settings.baselineC).toBe(9.5)
  expect(fogRun.weatherOnly.hours[0]!.airC).toBe(9.5)
  await button(page, 'Cold wave').click()
  await expect(button(page, '9.5 °C reference')).toBeVisible()
  await expect(page.locator('.winter-summary')).toBeVisible()
  await button(page, 'Reset study').click()
  await expect(button(page, '15 °C reference')).toHaveAttribute('aria-pressed', 'true')
  await button(page, 'Undo skyline change').click()
  await expect(page.locator('.winter-summary')).toBeVisible()
  await button(page, 'Launch Demo').click()
  await assertRoute(page)
})

test('Thermal ranks public places, exposes numeric grid cells and starts a walk', async ({
  page,
}) => {
  await open(page, 'thermal')
  await expect(page.getByText('Calculating grid…')).toHaveCount(0)
  await page.getByText(/Grid readings/).waitFor()
  await expect(button(page, 'Walk to this spot')).toBeVisible()
  await shot(page, 'thermal')
  await audit(page)
  for (const layer of ['direct', 'shade', 'daily', 'summer', 'winter', 'comfort']) {
    await page.getByLabel('Heatmap layer').selectOption(layer)
    await expect(page.getByLabel('Heatmap layer')).toHaveValue(layer)
  }
  await page.getByText(/Grid readings/).click()
  expect(await page.locator('details[open] li').count()).toBeGreaterThan(80)
  await page.getByLabel('Rank public spaces').selectOption('daily')
  const choice = page.locator('.space-list strong').first()
  await choice.waitFor()
  await choice.click()
  const route = response(page, 'routes/compare')
  await button(page, 'Walk to this spot').click()
  await expect(page).toHaveURL(/\/route$/)
  const origin = (await route).request().postDataJSON().origin
  expect(origin).toEqual(area.demo.origin)
  await expect(page.locator('.panel-body .gain')).toBeVisible()
  await tab(page, 'Explore')
  await expect(page.getByRole('heading', { name: 'Connaught Place' })).toBeVisible()
})
