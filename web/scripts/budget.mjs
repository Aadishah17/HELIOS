import { gzipSync } from 'node:zlib'
import { readFileSync } from 'node:fs'

const manifest = JSON.parse(readFileSync('dist/.vite/manifest.json', 'utf8'))
function measure(id, seen) {
  if (seen.has(id)) return 0
  seen.add(id)
  const chunk = manifest[id]
  const bytes = /\.js$/.test(chunk.file) ? gzipSync(readFileSync('dist/' + chunk.file)).length : 0
  return (chunk.imports || []).reduce((sum, dep) => sum + measure(dep, seen), bytes)
}
function check(id, size, limit) {
  console.log(id + ' ' + (size / 1024).toFixed(1) + ' / ' + limit + ' KiB gzip')
  if (size > limit * 1024) process.exitCode = 1
}
const seen = new Set()
check('Initial UI', measure('index.html', seen), 200)
for (const [id, entry] of Object.entries(manifest)) {
  if (!entry.isDynamicEntry) continue
  const deferredMap = id.includes('MapEngine') || id.includes('three') || id.includes('maplibre')
  check(id, measure(id, new Set(seen)), deferredMap ? 850 : 80)
}
