import { chromium } from '@playwright/test'
import { readFile, writeFile } from 'node:fs/promises'
const mark = await readFile('public/helios.svg', 'utf8')
const browser = await chromium.launch()
try {
  const page = await browser.newPage()
  for (const [file, size, margin] of [
    ['apple-touch-icon', 180, 14],
    ['icon-192', 192, 14],
    ['icon-512', 512, 38],
    ['icon-maskable', 512, 75],
  ]) {
    const result = await page.evaluate(
      async ({ mark, size, margin }) => {
        const canvas = document.createElement('canvas')
        canvas.width = canvas.height = size
        const context = canvas.getContext('2d')
        context.fillStyle = '#000000'
        context.fillRect(0, 0, size, size)
        const image = new Image()
        image.src =
          'data:image/svg+xml,' +
          encodeURIComponent(mark.replace('viewBox=', 'width="1024" height="1024" viewBox='))
        await image.decode()
        context.drawImage(image, margin, margin, size - 2 * margin, size - 2 * margin)
        return canvas.toDataURL('image/png').split(',')[1]
      },
      { mark, size, margin },
    )
    await writeFile('public/' + file + '.png', Buffer.from(result, 'base64'))
  }
} finally {
  await browser.close()
}
