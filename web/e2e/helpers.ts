import { readFileSync } from 'node:fs'
import { expect, type Page } from '@playwright/test'
import { AxeBuilder } from '@axe-core/playwright'
import type { Area, Comparison, Envelope, WinterReport, LensResult } from '../src/contracts'
export const fixture = <T>(name: string): Envelope<T> =>
  JSON.parse(readFileSync('../contracts/fixtures/' + name + '.json', 'utf8'))
export const area = fixture<{ areas: Area[] }>('locations').data.areas[0]!
export const baseline = fixture<Comparison>('routes').data
export const winter = fixture<WinterReport>('cold-wave').data
export const lens = fixture<LensResult>('lens').data
// The service can run on a different OS than the fixture generator. Limit tolerance
// to fractional reference outputs. Counts, IDs, timestamps and array order stay exact.
export function referenceValues(value: unknown): unknown {
  if (typeof value === 'number' && !Number.isInteger(value)) return expect.closeTo(value, 7)
  if (Array.isArray(value)) return value.map(referenceValues)
  if (value && typeof value === 'object') {
    return Object.fromEntries(Object.entries(value).map(([k, v]) => [k, referenceValues(v)]))
  }
  return value
}
export const button = (page: Page, name: string) => page.getByRole('button', { name, exact: true })
export const tab = (page: Page, name: string) =>
  page.getByRole('link', { name, exact: true }).click()
export async function assertMapControls(page: Page) {
  const size = page.viewportSize()
  await expect
    .poll(
      () =>
        page.locator('.map').evaluate((map) => {
          const bounds = map.getBoundingClientRect()
          const boxes = Array.from(
            map.querySelectorAll('.map-tools button, .solar-compass, .attribution, .timeline'),
            (el) => ({
              name: el.getAttribute('aria-label') || el.className,
              box: el.getBoundingClientRect(),
            }),
          ).filter(({ box }) => box.width && box.height)
          const obscured = Array.from(map.querySelectorAll('.map-pin')).filter((el) => {
            const r = el.getBoundingClientRect()
            return (
              r.width &&
              !el.contains(document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2))
            )
          })
          const collisions = boxes.flatMap(({ name, box: a }, i) => {
            if (
              a.left < bounds.left - 1 ||
              a.top < bounds.top - 1 ||
              a.right > bounds.right + 1 ||
              a.bottom > bounds.bottom + 1
            )
              return [name + ' clipped']
            return boxes
              .slice(i + 1)
              .filter(
                ({ box: b }) =>
                  a.left < b.right - 1 &&
                  a.right > b.left + 1 &&
                  a.top < b.bottom - 1 &&
                  a.bottom > b.top + 1,
              )
              .map((other) => name + ' overlaps ' + other.name)
          })
          return [...collisions, ...obscured.map((el) => el.className + ' covered')]
        }),
      { message: `Map controls at ${size?.width} × ${size?.height}`, timeout: 2000 },
    )
    .toEqual([])
}
export async function open(page: Page, path = 'route') {
  await page.goto('/' + path)
  await page.locator('[data-engine=webgl],[data-engine=flat]').waitFor()
  await page.locator('.map-overlay g[data-route-id]').first().waitFor()
}
export async function audit(page: Page) {
  await page.evaluate(() => document.fonts.ready)
  const result = await new AxeBuilder({ page })
    .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa'])
    .analyze()
  const issues = result.violations.map((v) => [
    v.id,
    v.nodes.length,
    v.nodes.slice(0, 2).map((n) => [n.target, n.failureSummary]),
  ])
  expect(issues).toEqual([])
}
export async function shot(page: Page, name: string) {
  if (process.env.HELIOS_EVIDENCE !== '1') return
  await page.evaluate(() => document.fonts.ready)
  await page.locator('.computing').waitFor({ state: 'hidden' })
  await page.waitForTimeout(430)
  await page.screenshot({ path: '../docs/evidence/web/' + name + '.png', animations: 'disabled' })
}
export const response = (page: Page, path: string) =>
  page.waitForResponse((r) => r.url().endsWith('/api/v1/' + path) && r.ok())
export async function assertRoute(page: Page) {
  const seen = page.locator('.map-overlay g[data-route-id]')
  const best = baseline.routes.find((r) => r.preference === baseline.recommended)!
  await expect(seen).toHaveCount(2)
  await expect(seen.nth(0)).toHaveAttribute('data-route-id', baseline.routes[0]!.id)
  await expect(seen.nth(1)).toHaveAttribute('data-route-id', best.id)
  if (await page.locator('.panel[data-tool=route]').count())
    await expect(page.locator('.walk-rows .walk-row')).toHaveCount(2)
}
