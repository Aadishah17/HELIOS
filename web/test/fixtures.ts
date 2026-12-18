import { readFileSync } from 'node:fs'
import type { Area, Comparison, Envelope, Snapshot, WinterReport } from '../src/contracts'
import type { paths } from '../src/api-schema'
export function fixture<T>(name: string): Envelope<T> {
  return JSON.parse(readFileSync('../contracts/fixtures/' + name + '.json', 'utf8'))
}
export const areas = fixture<{ areas: Area[] }>('locations')
export const area = areas.data.areas[0]!
export const walks = fixture<Comparison>('routes')
export const normal = fixture<WinterReport>('winterverse')
export const cold = fixture<WinterReport>('cold-wave')
export const snapshot: Envelope<Snapshot> = {
  meta: walks.meta,
  data: {
    id: 'test-snapshot',
    comparison: walks.data,
    createdAt: walks.meta.generatedAt,
    datasetVersion: area.datasetVersion,
    modelVersion: walks.meta.modelVersion,
    scenarioVersion: 1,
    winterverse: normal.data,
    scenario: {
      walk: area.demo,
      point: area.inspection,
      winter: normal.data.settings,
      layer: 'twin',
      lens: null,
      camera: { center: area.center, zoom: 16, pitch: 43, bearing: -17 },
    },
  },
}
export const resources = {
  '/api/v1/locations': 'locations',
  '/api/v1/geography/buildings': 'buildings',
  '/api/v1/geography/network': 'network',
  '/api/v1/routes/compare': 'routes',
  '/api/v1/solar/position': 'solar',
  '/api/v1/shadows/calculate': 'shadows',
  '/api/v1/thermal/point': 'point',
  '/api/v1/thermal/grid': 'thermal',
  '/api/v1/thermal/discover': 'discover',
  '/api/v1/lens/estimate': 'lens',
  '/api/v1/simulation/compare': 'study',
  '/api/v1/simulation/winterverse': 'winterverse',
} satisfies Partial<Record<keyof paths, string>>
