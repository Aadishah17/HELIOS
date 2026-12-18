import { test as base, type Page } from '@playwright/test'

// The suite runs serially against the same loopback address. Record only times.
// Leave room for an entire case, including APIRequestContext and worker traffic.
const sent: number[] = []
const windowMs = 61_000
const reserveAt = 145

export function countRequests(page: Page) {
  page.on('request', (request) => {
    if (new URL(request.url()).pathname.startsWith('/api/v1/')) sent.push(Date.now())
  })
}

export const test = base.extend({
  page: async ({ page }, provide, info) => {
    while (sent.length >= reserveAt) {
      const until = sent[sent.length - reserveAt]! + windowMs
      const delay = until - Date.now()
      if (delay > 0) {
        info.setTimeout(info.timeout + delay)
        await new Promise((resolve) => setTimeout(resolve, delay))
      }
      while (sent.length && sent[0]! + windowMs <= Date.now()) sent.shift()
    }
    countRequests(page)
    await provide(page)
  },
})
