import { expect, type Page } from '@playwright/test'
import { test } from './budget'
import { area, audit, button, open, response, tab } from './helpers'
import { duration } from '../src/format'
import type { Comparison, Envelope } from '../src/contracts'

async function verifyPair(page: Page, data: Comparison) {
  const decision = data.winterWalk!
  const cards = page.locator('.ww-card')
  const lines = page.locator('.map-overlay g[data-route-id]')
  const ids = [decision.fastestRouteId, decision.sunnierRouteId].filter(Boolean) as string[]
  await expect(page.locator('.winter-walk [aria-busy]')).toHaveAttribute('aria-busy', 'false')
  await expect(cards).toHaveCount(ids.length)
  await expect(lines).toHaveCount(ids.length)
  for (const [i, id] of ids.entries()) {
    await expect(cards.nth(i)).toHaveAttribute('data-route-id', id)
    await expect(lines.nth(i)).toHaveAttribute('data-route-id', id)
    await expect(cards.nth(i)).toContainText(duration(data.routes[i]!.sunSeconds))
  }
  await expect(page.locator('.ww-card[data-recommended=true]')).toHaveAttribute(
    'data-route-id',
    decision.recommendedRouteId,
  )
  await expect(page.locator('.ww-reason')).toHaveText(decision.reason)
}

test('Winter Walk keeps clear-sky paths through fog, time changes, tower edits and night', async ({
  page,
}) => {
  await open(page)
  const compare = async (action: () => Promise<void>) => {
    const pending = response(page, 'routes/compare')
    await action()
    const reply = await pending
    const request = reply.request().postDataJSON()
    expect(request.origin).toEqual(area.demo.origin)
    expect(request.destination).toEqual(area.demo.destination)
    const envelope = (await reply.json()) as Envelope<Comparison>
    await verifyPair(page, envelope.data)
    return { request, data: envelope.data }
  }
  const clear = await compare(() => button(page, 'Winter Walk').click())
  expect(clear.data.winterWalk?.reasonCode).toBe('SUN_GAIN')
  await expect(page.getByText('Simulated fog · not live weather')).toBeVisible()
  await expect(page.locator('.ww-deltas')).toContainText(
    duration(clear.data.routes[1]!.gainedSunSeconds),
  )
  await audit(page)
  const fog = await compare(() => button(page, 'Fog').click())
  expect(fog.data.winterWalk?.reasonCode).toBe('FOG')
  expect(fog.data.routes).toEqual(clear.data.routes)
  await button(page, 'Clear').click()
  await verifyPair(page, clear.data)
  await tab(page, 'Twin')
  const changeTime = (time: string) => page.getByLabel('Departure time', { exact: true }).fill(time)
  const later = await compare(() => changeTime('08:30'))
  expect(later.data.routes).not.toEqual(clear.data.routes)
  const edited = await compare(() => button(page, 'Add demo tower').click())
  expect(edited.request.edits).toEqual([area.parcel])
  expect(edited.data.routes[1]!.sunSeconds).not.toBe(later.data.routes[1]!.sunSeconds)
  const gap = await compare(() => changeTime('07:30'))
  expect(gap.data.winterWalk?.reasonCode).toBe('INCOMPLETE')
  await expect(page.locator('.ww-caution')).toContainText('Unknown time')
  const night = await compare(() => changeTime('22:00'))
  expect(night.data.winterWalk?.reasonCode).toBe('NIGHT')
  await expect(page.locator('.ww-deltas')).toHaveCount(0)
  await tab(page, 'Route')
  await verifyPair(page, night.data)
})

test('Winter Walk labels pending results, ignores a late Twin response and surfaces server failure', async ({
  page,
}) => {
  await open(page)
  await button(page, 'Winter Walk').click()
  await expect(page.locator('.ww-card')).toHaveCount(2)
  await tab(page, 'Twin')
  let release!: () => void
  const delayed = new Promise<void>((resolve) => {
    release = resolve
  })
  let finish!: () => void
  const done = new Promise<void>((resolve) => {
    finish = resolve
  })
  await page.route('**/api/v1/routes/compare', async (route) => {
    const time = route.request().postDataJSON().departure.slice(11, 16)
    if (time === '08:20') {
      const upstream = await route.fetch()
      await delayed
      try {
        await route.fulfill({ response: upstream })
      } finally {
        finish()
      }
    } else if (time === '10:00') {
      await route.fulfill({
        status: 503,
        json: { error: { message: 'Study service unavailable.' } },
      })
    } else await route.continue()
  })
  const time = page.getByLabel('Departure time', { exact: true })
  const started = page.waitForRequest(
    (r) => r.url().endsWith('/routes/compare') && r.postDataJSON().departure.includes('T08:20:'),
  )
  await time.fill('08:20')
  await started
  await expect(page.getByText(/showing previous comparison/)).toBeVisible()
  const current = response(page, 'routes/compare')
  await time.fill('09:05')
  const latest = ((await (await current).json()) as Envelope<Comparison>).data
  await verifyPair(page, latest)
  release()
  await done
  await verifyPair(page, latest)
  await expect(page.locator('.ww-caption').last()).toContainText('9:05 AM')
  await time.fill('10:00')
  await expect(page.locator('.winter-walk [role=alert]')).toContainText(
    'Study service unavailable.',
  )
  await expect(page.locator('.ww-card')).toHaveCount(0)
  await expect(page.locator('.map-overlay g[data-route-id]')).toHaveCount(0)
})

test('Winter Walk remains usable on a narrow screen', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await open(page)
  await button(page, 'Adjust walk').click()
  await button(page, 'Winter Walk').click()
  await button(page, 'Fog').click()
  await expect(page.locator('.ww-card[data-recommended=true]')).toHaveAccessibleName('Fastest')
  expect(
    await page.locator('.winter-walk').evaluate((el) => el.scrollWidth <= el.clientWidth),
  ).toBe(true)
  await button(page, 'All routes').click()
  await expect(button(page, 'Compare walks')).toBeEnabled()
})
