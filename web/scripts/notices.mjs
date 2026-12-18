import { readFile, readdir, writeFile } from 'node:fs/promises'

// Include the complete runtime dependency closure, even libraries removed by tree shaking.
const lock = JSON.parse(await readFile('package-lock.json', 'utf8'))
const sections = [
  'HELIOS web · third-party notices',
  'Map data © OpenStreetMap contributors · https://www.openstreetmap.org/copyright',
]
for (const [directory, pkg] of Object.entries(lock.packages)) {
  if (!directory || pkg.dev) continue
  const name = directory.split('node_modules/').at(-1)
  const notices = (await readdir(directory))
    .filter((file) => /^(licen[cs]e|copyrightnotice|notice)(\.|$)/i.test(file))
    .sort()
  const text = []
  for (const file of notices) text.push(await readFile(directory + '/' + file, 'utf8'))
  if (name === 'murmurhash-js' && !text.length) {
    const doc = await readFile(directory + '/README.md', 'utf8')
    const start = doc.indexOf('## License (MIT)')
    if (start >= 0) text.push(doc.slice(start))
  }
  if (!text.length) throw new Error('Missing third-party terms for ' + name)
  sections.push(name + '@' + pkg.version + ' · ' + pkg.license, ...text.map((v) => v.trim()))
}
await writeFile('dist/NOTICES.txt', sections.join('\n\n').replace(/\r\n/g, '\n') + '\n')
