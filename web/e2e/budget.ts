import { test as base, type Page } from '@playwright/test'
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'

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
    // Playwright replaces the worker between browser projects, but the API
    // retains the same per-address limit. Share only recent request times.
    const history = join(info.project.outputDir, 'request-times.json')
    const multiple = info.config.projects.length > 1
    if (multiple && !sent.length && existsSync(history)) {
      const previous: number[] = JSON.parse(readFileSync(history, 'utf8'))
      sent.push(...previous.filter((time) => time + windowMs > Date.now()))
    }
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
    try {
      await provide(page)
    } finally {
      if (multiple) {
        mkdirSync(info.project.outputDir, { recursive: true })
        const recent = sent.filter((time) => time + windowMs > Date.now())
        writeFileSync(history, JSON.stringify(recent))
      }
    }
  },
})

// A service worker can handle requests before Playwright's route handlers see them.
// Only tests that intercept responses opt out of the real offline worker.
export const intercepted = test.extend({ serviceWorkers: 'block' })
