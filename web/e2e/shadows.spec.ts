import { expect, type Page } from '@playwright/test'
import { test } from './budget'
import { button, open, response } from './helpers'
import { writeFileSync, mkdirSync } from 'node:fs'

async function measure(page: Page) {
  await page.locator('.computing').waitFor({ state: 'hidden' })
  await page.waitForTimeout(450)
  const point = await page.locator('.map-overlay svg>g:last-child').evaluate((node) => {
    const transform = (node as SVGGElement).getScreenCTM()!
    return { x: Math.round(transform.e), y: Math.round(transform.f) }
  })
  const frame = await page.screenshot({
    clip: { x: point.x - 2, y: point.y - 2, width: 5, height: 5 },
  })
  return page.evaluate(async (encoded) => {
    const img = new Image()
    img.src = 'data:image/png;base64,' + encoded
    await img.decode()
    const canvas = document.createElement('canvas')
    canvas.width = img.width
    canvas.height = img.height
    const ctx = canvas.getContext('2d')!
    ctx.drawImage(img, 0, 0)
    const { data } = ctx.getImageData(0, 0, img.width, img.height)
    let sum = 0
    for (let i = 0; i < data.length; i += 4)
      sum += 0.2126 * data[i]! + 0.7152 * data[i + 1]! + 0.0722 * data[i + 2]!
    return Number((sum / (img.width * img.height)).toFixed(3))
  }, frame.toString('base64'))
}

async function shade(page: Page, show: boolean) {
  await button(page, 'Map layers').click()
  await page.getByRole('checkbox', { name: 'Ground shadows' }).setChecked(show)
  await button(page, 'Done').click()
}

test('rendered 3D and analytical 2D shadows track the same outdoor probe as the API', async ({
  page,
}) => {
  await open(page, 'twin')
  await expect(page.locator('.map-canvas')).toHaveAttribute('data-engine', 'webgl')
  await button(page, 'Map layers').click()
  for (const name of ['Walks and endpoints', 'Street and route names']) {
    await page.getByRole('checkbox', { name }).uncheck()
  }
  await button(page, 'Done').click()
  // Keep the selected marker projected for sampling, but remove its ink and coordinate labels.
  await page.addStyleTag({ content: '.map-overlay {opacity:0!important}' })
  const before3d = await measure(page)
  await button(page, 'Switch to 2D').click()
  const before2d = await measure(page)
  await button(page, 'Switch to 3D').click()
  const result = response(page, 'simulation/compare')
  await button(page, 'Add demo tower').click()
  const study = (await (await result).json()).data
  expect(study.before.point.state).toBe('sun')
  expect(study.after.point.state).toBe('shade')
  const after3d = await measure(page)
  await shade(page, false)
  const neutral3d = await measure(page)
  await button(page, 'Switch to 2D').click()
  const neutral2d = await measure(page)
  await shade(page, true)
  const after2d = await measure(page)
  const metrics = {
    method:
      'Mean Rec.709-weighted sRGB channel value in a 5 × 5 CSS pixel crop at the public acceptance probe. Used for QA only.',
    modelBefore: study.before.point.state,
    modelAfter: study.after.point.state,
    before3d,
    after3d,
    neutral3d,
    before2d,
    after2d,
    neutral2d,
  }
  console.log('Shadow probe', metrics)
  expect(before3d).toBeGreaterThan(after3d)
  expect(before2d).toBeGreaterThan(after2d)
  expect(after3d).toBeLessThan(neutral3d * 0.8)
  expect(after2d).toBeLessThan(neutral2d * 0.8)
  if (process.env.HELIOS_EVIDENCE === '1') {
    mkdirSync('../docs/evidence/web', { recursive: true })
    writeFileSync('../docs/evidence/web/shadow-probe.json', JSON.stringify(metrics, null, 2) + '\n')
  }
})
