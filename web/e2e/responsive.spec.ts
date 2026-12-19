import { expect } from '@playwright/test'
import { intercepted, test } from './budget'
import { assertMapControls, assertRoute, audit, button, open, shot, tab } from './helpers'

test.describe('narrow and touch screens', () => {
  test.use({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true })
  test('essential journey stays visible on a phone and landscape', async ({ page }) => {
    await open(page)
    await assertRoute(page)
    await expect(button(page, 'Compare walks')).toBeInViewport({ ratio: 0.92 })
    await expect(page.locator('.sheet-summary .gain')).toBeInViewport({ ratio: 0.98 })
    await expect(button(page, 'Fullscreen map')).toBeInViewport()
    for (const key of ['.origin', '.destination']) {
      const button = page.locator('.map-pin' + key)
      await expect(button).toBeInViewport({ ratio: 0.98 })
      expect(
        await button.evaluate((el) => {
          const b = el.getBoundingClientRect()
          return el.contains(document.elementFromPoint(b.x + b.width / 2, b.y + b.height / 2))
        }),
      ).toBe(true)
    }
    await shot(page, 'mobile')
    await audit(page)
    await button(page, 'Compare walks').tap()
    await button(page, 'Adjust walk').tap()
    await expect(page.locator('.endpoint').first()).toBeInViewport({ ratio: 0.98 })
    await expect(page.locator('.endpoint').last()).toBeInViewport({ ratio: 0.98 })
    await button(page, 'Swap endpoints').tap()
    await expect(page.locator('.endpoint').first()).toContainText('Palika')
    await button(page, 'Swap endpoints').tap()
    await button(page, 'More detour').tap()
    await expect(page.getByRole('spinbutton')).toHaveValue('4')
    await button(page, 'Less detour').tap()
    await button(page, 'Reduce panel').tap()
    await button(page, 'Minimize controls').tap()
    await button(page, 'Show controls').tap()
    await tab(page, 'Twin')
    await button(page, 'Expand panel').tap()
    await button(page, 'Add demo tower').tap()
    await expect(page.getByText('Skyline impact', { exact: true })).toBeVisible()
    await button(page, 'Winterverse').tap()
    await button(page, 'Cold wave').tap()
    await button(page, '50-storey study').tap()
    await button(page, 'Explore hourly effects').tap()
    await expect(page.getByRole('dialog')).toContainText('24-hour totals')
    const report = page.getByRole('dialog')
    await expect(report).toHaveAttribute('data-more', '')
    await shot(page, 'mobile-study')
    await audit(page)
    await report.evaluate((el) => el.scrollTo(0, el.scrollHeight))
    await expect(report).not.toHaveAttribute('data-more', '')
    await button(page, 'Close').tap()
    await tab(page, 'Thermal')
    await button(page, 'Walk to this spot').tap()
    await expect(page).toHaveURL(/\/route$/)
    await tab(page, 'Lens')
    await button(page, 'Expand panel').tap()
    await button(page, 'Photo').tap()
    await button(page, 'Load synthetic example').tap()
    await button(page, 'Edit points').tap()
    await button(page, 'Use calibration').tap()
    await button(page, 'Estimate time').tap()
    await button(page, 'Reconstruct in Twin').tap()
    await expect(page.getByText('Reconstructed shadow')).toBeVisible()
    await button(page, 'Launch Demo').tap()
    await assertRoute(page)
    if (await button(page, 'Dismiss').isVisible()) await button(page, 'Dismiss').tap()
    await page.setViewportSize({ width: 844, height: 390 })
    await expect(page.locator('.panel-body .gain')).toBeInViewport({ ratio: 0.98 })
    await expect(page.locator('.map-pin.destination')).toBeInViewport({ ratio: 0.98 })
    await expect(button(page, 'Compare walks')).toBeInViewport({ ratio: 0.98 })
    await shot(page, 'landscape')
    await audit(page)
  })
  test('small, tablet and desktop widths have no horizontal document overflow or header collisions', async ({
    page,
  }) => {
    await open(page)
    for (const [width, height] of [
      [320, 568],
      [320, 640],
      [360, 740],
      [390, 844],
      [768, 1024],
      [900, 700],
      [1024, 768],
      [1280, 720],
      [1366, 768],
    ] as const) {
      await page.setViewportSize({ width, height })
      await page.waitForTimeout(120)
      for (const label of ['Local date', 'Departure time']) {
        const field = page.getByLabel(label, { exact: true })
        if (await field.evaluate((el: HTMLInputElement) => el.type === 'text')) {
          await field.focus()
          await expect(field).toHaveClass(/clock-text/)
          const clipped = await field.evaluate((el) => el.scrollWidth > el.clientWidth + 1)
          expect(clipped, `editable ${label} at ${width} px`).toBe(false)
          await field.blur()
        }
      }
      await assertMapControls(page)
      const clipped = await page
        .locator('.walk-line, .row-metrics, .service')
        .evaluateAll((rows) =>
          rows.filter((el) => el.scrollWidth > el.clientWidth + 1).map((el) => el.textContent),
        )
      expect(clipped, 'clipped results at ' + width + ' px').toEqual([])
      await expect(button(page, 'Compare walks')).toBeInViewport({ ratio: 0.96, timeout: 1500 })
      if (width <= 880) {
        await expect(button(page, 'Adjust walk')).toBeInViewport({ ratio: 0.96, timeout: 1500 })
        await expect(page.locator('.endpoint').first()).not.toBeInViewport({ timeout: 1500 })
      }
      const layout = await page.evaluate(() => {
        const controls = Array.from(document.querySelectorAll('.top-bar button,.date-input,.brand'))
        const rects = controls.map((el) => el.getBoundingClientRect())
        const overlaps = rects.some((a, i) =>
          rects.some(
            (b, j) =>
              i !== j &&
              a.x < b.right - 1 &&
              a.right > b.x + 1 &&
              a.y < b.bottom - 1 &&
              a.bottom > b.y + 1,
          ),
        )
        return {
          overflow: document.documentElement.scrollWidth > innerWidth,
          overlaps,
          offscreen: rects.some((r) => r.right > innerWidth + 1 || r.left < 0),
        }
      })
      expect(layout, 'at ' + width + ' × ' + height).toEqual({
        overflow: false,
        overlaps: false,
        offscreen: false,
      })
    }
    await shot(page, 'laptop')
  })
})

test('WebGL failure leaves an interactive 2D analytical map and keyboard controls', async ({
  page,
}) => {
  await page.addInitScript(() => {
    const original = HTMLCanvasElement.prototype.getContext
    Object.defineProperty(HTMLCanvasElement.prototype, 'getContext', {
      value: function (type: string, ...args: unknown[]) {
        return type.includes('webgl') ? null : Reflect.apply(original, this, [type, ...args])
      },
    })
  })
  await open(page)
  await expect(page.locator('.map-canvas')).toHaveAttribute('data-engine', 'flat')
  await expect(button(page, '2D flat map only')).toBeDisabled()
  await shot(page, 'fallback')
  const pin = page.locator('.map-pin.origin')
  const start = await pin.boundingBox()
  await page.locator('.map-canvas').focus()
  await page.keyboard.press('ArrowLeft')
  await expect.poll(async () => (await pin.boundingBox())?.x).not.toBe(start?.x)
  await button(page, 'Fit walk and reset camera').click()
  await assertRoute(page)
  await audit(page)
})

intercepted('recover from a geography error and ignore a stale time change', async ({ page }) => {
  let failed = false
  await page.route('**/api/v1/geography/buildings', (route) => {
    if (failed) return route.continue()
    failed = true
    return route.fulfill({
      status: 503,
      json: { error: { message: 'Map temporarily unavailable' } },
    })
  })
  await page.goto('/route')
  await expect(page.getByRole('alert')).toContainText('Map temporarily unavailable')
  await button(page, 'Retry').click()
  await assertRoute(page)
  let obsolete = false
  await page.route('**/api/v1/routes/compare', async (route) => {
    if (route.request().postDataJSON().departure.includes('T10:')) {
      obsolete = true
      const old = await route.fetch()
      await new Promise((resolve) => setTimeout(resolve, 1000))
      await route.fulfill({ response: old }).catch(() => {})
    } else await route.continue()
  })
  const time = page.getByLabel('Departure time', { exact: true })
  await time.fill('10:20')
  await expect.poll(() => obsolete).toBe(true)
  await time.fill('23:14')
  await expect(page.locator('.panel-body .gain')).toContainText('No daylight')
  await page.waitForTimeout(1250)
  await expect(page.locator('.panel-body .gain')).toContainText('No daylight')
  await expect(time).toHaveValue('23:14')
  await button(page, 'Launch Demo').click()
  await assertRoute(page)
})
