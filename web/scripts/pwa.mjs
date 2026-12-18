import { readFile, writeFile, readdir } from 'node:fs/promises'
import { createHash } from 'node:crypto'
const assets = (await readdir('dist/assets'))
  .filter((n) => /\.(?:m?js|css|woff2)$/.test(n))
  .sort()
  .map((n) => '/assets/' + n)
const shell = [
  '/',
  '/NOTICES.txt',
  '/helios.svg',
  '/lens-reference.svg',
  '/icon-192.png',
  '/icon-512.png',
  '/icon-maskable.png',
  '/apple-touch-icon.png',
  '/manifest.webmanifest',
]
const hash = createHash('sha256')
const worker = await readFile('scripts/service-worker.js', 'utf8')
hash.update(worker)
for (const path of shell)
  hash.update(await readFile(path === '/' ? 'dist/index.html' : 'dist' + path))
hash.update(JSON.stringify(assets))
const revision = hash.digest('hex').slice(0, 16)
await writeFile(
  'dist/sw.js',
  worker
    .replace('__REVISION__', revision)
    .replace('/* injected-assets */', JSON.stringify([...shell, ...assets])),
)
console.log('Public shell', revision, shell.length + assets.length, 'allowlisted assets')
