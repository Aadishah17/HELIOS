import { expect } from '@playwright/test'
import { test, countRequests } from './budget'
import { writeFileSync, mkdirSync } from 'node:fs'
import { button, response } from './helpers'

test.use({ reducedMotion: 'no-preference' })
test('record local readiness, warm walk latency and active map rendering cadence', async ({
  browser,
}) => {
  test.setTimeout(120000)
  const runs = []
  for (const [width, height] of [
    [1440, 900],
    [390, 844],
  ] as const) {
    const page = await browser.newPage({
      viewport: { width, height },
      deviceScaleFactor: 1,
      baseURL: 'http://127.0.0.1:4174',
    })
    countRequests(page)
    const result = response(page, 'routes/compare')
    await page.goto('/route')
    const compared = await result
    await page.waitForSelector('[data-engine=webgl]')
    await page.waitForSelector('.map-overlay g[data-route-id]')
    await page.waitForSelector('button.compare:not([disabled])')
    const sceneMs = await page.evaluate(
      () =>
        new Promise<number>((resolve) =>
          requestAnimationFrame(() =>
            requestAnimationFrame(() => resolve(Math.round(performance.now()))),
          ),
        ),
    )
    const renderer = await page.evaluate(() => {
      const gl = document.querySelector('canvas')?.getContext('webgl2')
      const extension = gl?.getExtension('WEBGL_debug_renderer_info')
      return extension ? String(gl!.getParameter(extension.UNMASKED_RENDERER_WEBGL)) : 'unavailable'
    })
    const warmMs: number[] = []
    for (let n = 0; n < 4; n++) {
      const result = response(page, 'routes/compare')
      const before = performance.now()
      await button(page, 'Compare walks').click()
      const request = await result
      await request.finished()
      await button(page, 'Compare walks').waitFor()
      warmMs.push(Math.round(performance.now() - before))
    }
    await page.waitForTimeout(550)
    // Count animation frames in which the WebGL context submitted a real clear/draw.
    // This is instrumented frame cadence during continuous zoom, not monitor scan-out FPS.
    const cadence = await page.evaluate(async () => {
      const canvas = document.querySelector('canvas')!
      const gl = canvas.getContext('webgl2')!
      let drawn = false
      const clear = gl.clear.bind(gl)
      gl.clear = (bits) => {
        drawn = true
        clear(bits)
      }
      const duration = 4300
      const times: number[] = []
      let latestStep = -1
      const started = performance.now()
      await new Promise<void>((resolve) => {
        function check(t: number) {
          if (drawn) times.push(t)
          drawn = false
          const elapsed = performance.now() - started
          if (elapsed >= duration) {
            resolve()
            return
          }
          const step = Math.floor(elapsed / 400)
          if (step !== latestStep) {
            latestStep = step
            const direction = step % 2 ? 'out' : 'in'
            document
              .querySelector<HTMLButtonElement>('[aria-label="Zoom ' + direction + '"]')!
              .click()
          }
          requestAnimationFrame(check)
        }
        requestAnimationFrame(check)
      })
      gl.clear = clear
      const elapsed = Math.round(performance.now() - started)
      const values = times
        .slice(1)
        .map((v, i) => v - times[i]!)
        .sort((a, b) => a - b)
      return {
        elapsedMs: elapsed,
        renderFrames: times.length,
        fps: Number(((1000 * times.length) / elapsed).toFixed(1)),
        medianGapMs: Math.round(values[Math.floor(values.length * 0.5)] ?? 0),
      }
    })
    expect(cadence.renderFrames).toBeGreaterThan(3)
    const meta = (await compared.json()).meta
    runs.push({
      viewport: [width, height],
      renderer,
      sceneMs,
      warmMs,
      cadence,
      source: meta.source,
      model: meta.modelVersion,
      dataset: meta.datasetVersion,
    })
    await page.close()
  }
  const summary = {
    capturedAt: new Date().toISOString(),
    client: 'Headless Chromium ' + browser.version(),
    device: 'Browser viewports at DPR 1 on ' + process.platform + ' ' + process.arch,
    method:
      'Navigation start to two animation frames after WebGL, route paths and Compare walks are present. Warm latency includes a Playwright click and the local HTTP response body. Cadence counts animation frames with a WebGL clear during alternating zoom controls, not physical display refresh.',
    runs,
  }
  console.log(JSON.stringify(summary))
  if (process.env.HELIOS_EVIDENCE === '1') {
    mkdirSync('../docs/evidence/web', { recursive: true })
    const name =
      process.env.HELIOS_FULL_CHROMIUM === '1' ? 'performance-full-chromium' : 'performance'
    writeFileSync('../docs/evidence/web/' + name + '.json', JSON.stringify(summary, null, 2) + '\n')
  }
})
