/* Generated in dist with a closed list of versioned, same-origin public assets. */
const prefix = 'helios-shell-'
const version = prefix + '__REVISION__'
const files = new Set(/* injected-assets */)
const routes = new Set(['/', '/route', '/twin', '/thermal', '/explore', '/lens', '/saved'])
self.addEventListener('install', (event) => {
  event.waitUntil(
    caches
      .open(version)
      .then((cache) =>
        cache.addAll(
          Array.from(
            files,
            (path) =>
              new Request(path, { cache: 'reload', credentials: 'omit', redirect: 'error' }),
          ),
        ),
      ),
  )
})
self.addEventListener('activate', (event) => {
  event.waitUntil(
    (async () => {
      for (const key of await caches.keys()) {
        if (key.startsWith(prefix) && key !== version) await caches.delete(key)
      }
      await self.clients.claim()
    })(),
  )
})
self.addEventListener('fetch', (event) => {
  const request = event.request
  if (request.method !== 'GET' || request.headers.has('Authorization')) return
  const url = new URL(request.url)
  if (url.origin !== self.location.origin || url.search || url.hash) return
  if (request.mode === 'navigate' && url.pathname !== '/NOTICES.txt') {
    if (routes.has(url.pathname)) {
      event.respondWith(
        fetch(request).catch(async () => {
          const cache = await caches.open(version)
          return (await cache.match('/')) ?? Response.error()
        }),
      )
    }
    return
  }
  if (!files.has(url.pathname)) return
  event.respondWith(
    (async () => {
      const cache = await caches.open(version)
      return (await cache.match(url.pathname)) ?? fetch(request)
    })(),
  )
})
