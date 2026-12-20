import type { Area, Coord, DelhiIndex, DelhiRoute, Place } from '../src/contracts'
import { areaCode } from '../src/delhi/model'
import { area } from './fixtures'

const origin: Coord = [77.0703009, 28.591678]
const end: Coord = [77.1302, 28.7827]

const places: Place[] = [
  { id: '1', name: 'Dwarka Gate', point: [77.072, 28.59], kind: 'subway_entrance' },
  { id: '2', name: 'Dwarka', point: origin, kind: 'suburb' },
  { id: '3', name: 'झील', point: [77.208, 28.55], kind: 'locality' },
  { id: '4', name: 'Khan Market', point: [77.2264906, 28.6001354], kind: 'market' },
  { id: '5', name: 'Rohini', point: end, kind: 'neighbourhood' },
  { id: '6', name: 'Shahdara', point: [77.289, 28.66], kind: 'neighbourhood' },
  { id: '7', name: 'Najafgarh', point: [76.999, 28.61], kind: 'neighbourhood' },
]

// Synthetic test geometry, kept separate from the real OpenStreetMap index.
export const city: DelhiIndex = {
  version: 'delhi-test',
  bounds: [76.9, 28.4, 77.4, 28.9],
  boundary: [
    [
      [76.9, 28.45],
      [77.18, 28.4],
      [77.4, 28.52],
      [77.3, 28.9],
      [77.05, 28.87],
      [76.9, 28.45],
    ],
  ],
  places,
}

export const cityRoute: DelhiRoute = {
  line: [origin, [77.085, 28.63], [77.116, 28.701], end],
  distanceM: 23750,
  durationSeconds: 18000,
  originSnapM: 15,
  destinationSnapM: 24,
}

function selectedArea(name: string, point: Coord, available: boolean): Area {
  const areaId = areaCode(point)
  const datasetVersion = city.version + '-' + areaId
  const [lon, lat] = point.map((v) => Math.round(v * 1000) / 1000) as Coord
  const center: Coord = [lon, lat]
  const destination: Coord = available ? [lon + 0.002, lat + 0.001] : center
  return {
    ...area,
    areaId,
    name,
    datasetVersion,
    center,
    city: 'Delhi',
    demo: { ...area.demo, areaId, datasetVersion, origin: center, destination },
    bounds: [lon - 0.006, lat - 0.006, lon + 0.006, lat + 0.006],
    parcel: { ...area.parcel, id: 'tower-' + areaId, center: [lon + 0.001, lat - 0.001] },
    places: available
      ? [
          { id: 'start', point: center, name: 'Local start', kind: 'path' },
          { id: 'end', point: destination, name: 'Local destination', kind: 'street' },
        ]
      : [],
    inspection: [lon - 0.001, lat - 0.001],
    routingAvailable: available,
    coverageNote: available
      ? 'Some mapped heights are estimated.'
      : 'No connected walk is mapped here.',
  }
}
export const dwarka = selectedArea('Dwarka', origin, true)
export const sparse = selectedArea('Rohini', end, false)
