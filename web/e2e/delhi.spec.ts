import { expect, type Page } from '@playwright/test'
import { test, intercepted } from './budget'
import { assertRoute, audit, button, open, shot, tab } from './helpers'
import type { Area, DelhiRoute, Envelope } from '../src/contracts'
import { distance } from '../src/format'

async function discover(page: Page) {
  const search = page.getByRole('button', { name: /Search Delhi and nearby places/ })
  const currentArea = await search.locator('.truncate').innerText()
  await expect(search).toHaveAccessibleName(
    'Delhi ' + currentArea + '. Search Delhi and nearby places',
  )
  await search.click()
  await expect(page.getByRole('searchbox', { name: 'Search all of Delhi' })).toBeVisible()
  await expect(page.locator('.delhi-surface polygon').first()).toBeVisible()
}

async function layout(page: Page) {
  const dialog = page.getByRole('dialog')
  await expect(dialog).toBeInViewport({ ratio: 0.99 })
  await expect
    .poll(() =>
      dialog.evaluate((el) => {
        const tooWide = Array.from(
          el.querySelectorAll<HTMLElement>(
            '.delhi-grid,.delhi-list,.delhi-action,.delhi-modes,.delhi-endpoints',
          ),
        )
          .filter((e) => e.scrollWidth > e.clientWidth + 1)
          .map((e) => e.className)
        const boxes = Array.from(
          el.querySelectorAll('.delhi-map,.delhi-input,.delhi-list,.delhi-action'),
        ).map((e) => e.getBoundingClientRect())
        return {
          overflow:
            el.scrollWidth > el.clientWidth + 1 ||
            document.documentElement.scrollWidth > innerWidth,
          tooWide,
          overlap: boxes.some((a, i) =>
            boxes
              .slice(i + 1)
              .some(
                (b) =>
                  a.x < b.right - 1 &&
                  a.right > b.x + 1 &&
                  a.y < b.bottom - 1 &&
                  a.bottom > b.y + 1,
              ),
          ),
        }
      }),
    )
    .toEqual({ overflow: false, tooWide: [], overlap: false })
}

async function select(page: Page, term: string, name: string) {
  await page.getByRole('searchbox').fill(term)
  await button(page, name).click()
}

test('searches the Delhi index, opens Dwarka, uses a local Winter Walk and restores the public demo', async ({
  page,
}) => {
  await open(page)
  await discover(page)
  await layout(page)
  await audit(page)
  const map = button(page, 'Pick a point on the Delhi map')
  const boundary = page.locator('.delhi-surface polygon').first()
  const start = await boundary.getAttribute('points')
  await map.focus()
  await page.keyboard.press('+')
  await expect(boundary).not.toHaveAttribute('points', start!)
  await page.keyboard.press('ArrowRight')
  await page.keyboard.press('Home')
  await expect(boundary).toHaveAttribute('points', start!)
  await map.click({ position: { x: 7, y: 48 } })
  await expect(page.getByRole('alert')).toContainText('inside the Delhi NCT boundary')
  await select(page, 'dwarka', 'Dwarka suburb')
  const requested = page.waitForResponse((r) =>
    r.url().endsWith('/locations?areaId=delhi-77043-28601'),
  )
  const features = ['network', 'buildings'].map((layer) =>
    page.waitForResponse((r) =>
      r.url().endsWith('/geography/' + layer + '?areaId=delhi-77043-28601'),
    ),
  )
  await button(page, 'Open neighbourhood').click()
  const { data } = (await (await requested).json()) as Envelope<{ areas: Area[] }>
  const active = data.areas[0]!
  expect(active.routingAvailable).toBe(true)
  for (const r of await Promise.all(features)) expect(r.ok()).toBe(true)
  await expect(page.getByRole('heading', { name: active.name, exact: true })).toBeVisible()
  await expect(page.getByText('Sun position', { exact: true })).toBeVisible()
  await expect(page.locator('.map-overlay g[data-route-id]').first()).toBeVisible()
  await tab(page, 'Route')
  const winter = page.waitForResponse(
    (r) => r.url().endsWith('/routes/compare') && r.request().postDataJSON().winterWalk,
  )
  await button(page, 'Winter Walk').click()
  const response = await winter
  expect(response.ok()).toBe(true)
  expect(response.request().postDataJSON()).toMatchObject({
    areaId: active.areaId,
    datasetVersion: active.datasetVersion,
  })
  await expect(page.locator('.ww-card').first()).toBeVisible()
  await button(page, 'Launch Demo').click()
  await assertRoute(page)
  await expect(page.locator('.search-place')).toContainText('Connaught Place')
})

test('uses mapped walking estimates, endpoint gaps and local-only sunlight guidance on desktop and compact screens', async ({
  page,
}) => {
  await open(page)
  await button(page, 'City walk').click()
  await page.getByRole('button', { name: /Change city walk start/ }).click()
  await select(page, 'khan market', 'Khan Market landmark')
  await select(page, 'lodhi gardens', 'Lodhi Gardens park')
  const result = page.waitForResponse((r) => r.url().endsWith('/routes/delhi'))
  await button(page, 'Find city walk').click()
  const res = await result
  expect(res.ok()).toBe(true)
  const { data } = (await res.json()) as Envelope<DelhiRoute>
  const overview = page.locator('.delhi-overview')
  await expect(overview).toContainText(distance(data.distanceM))
  await expect(overview).toContainText(Math.round(data.durationSeconds / 60) + ' min')
  await expect(overview).toContainText(distance(data.originSnapM) + ' from A')
  await expect(overview).toContainText(distance(data.destinationSnapM) + ' from B')
  await expect(overview).toContainText('bridge access')
  await expect(overview).toContainText('Sunlight comparisons are local only.')
  await expect(page.locator('.city-line')).toBeVisible()
  await layout(page)
  await shot(page, 'delhi-walk')
  await audit(page)
  for (const [width, height] of [
    [320, 568],
    [390, 844],
    [768, 1024],
    [844, 390],
    [900, 700],
    [1280, 720],
  ] as const) {
    await page.setViewportSize({ width, height })
    await layout(page)
  }
  await button(page, 'Swap city walk endpoints').click()
  await expect(page.locator('.city-line')).toHaveCount(0)
  await button(page, 'Close').click()
  await expect(button(page, 'City walk')).toBeFocused()
  await assertRoute(page)
})

intercepted.describe('narrow and touch screens in Delhi', () => {
  intercepted.use({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true })
  intercepted(
    'retries city errors, drops a pin by touch and retains local search',
    async ({ page }) => {
      let attempts = 0
      await page.route('**/api/v1/geography/delhi', async (route) => {
        if (attempts++ === 0)
          return route.fulfill({ status: 503, json: { error: { message: 'Map unavailable.' } } })
        return route.continue()
      })
      await open(page)
      await page.locator('.search-place').tap()
      await expect(page.getByRole('alert')).toContainText('Map unavailable.')
      await button(page, 'Retry').tap()
      await expect(page.locator('.delhi-surface')).toBeVisible()
      await layout(page)
      await audit(page)
      await button(page, 'Zoom in on Delhi').tap()
      await expect(button(page, 'Zoom out of Delhi')).toBeEnabled()
      await button(page, 'Pick a point on the Delhi map').tap()
      await expect(page.locator('.delhi-selection')).not.toContainText('Connaught Place')
      await button(page, 'Nearby').tap()
      await page.getByRole('searchbox').fill('Palika')
      await expect(page.getByRole('button', { name: /Walk to Palika Park/ })).toBeVisible()
      await button(page, 'Close').tap()
      await assertRoute(page)
    },
  )
})
