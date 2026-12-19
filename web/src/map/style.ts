import type { StyleSpecification } from 'maplibre-gl'
import type { Buildings, Network } from '../contracts'

export const empty = { type: 'FeatureCollection' as const, features: [] }
export const roads = [
  'motorway',
  'trunk',
  'primary',
  'secondary',
  'tertiary',
  'residential',
  'unclassified',
  'living_street',
  'service',
  'motorway_link',
  'trunk_link',
  'primary_link',
  'secondary_link',
  'tertiary_link',
]
export const streetColor = '#465970'
export const thermalOpacity = 0.42
const font = ['Inter', 'Arial']
export function parkLabels(network: Network) {
  const labels: GeoJSON.FeatureCollection<GeoJSON.Point, { name: string }> = {
    type: 'FeatureCollection',
    features: [],
  }
  for (const {
    properties: { name },
    geometry,
  } of network.features) {
    if (!name || geometry.type !== 'Polygon' || !geometry.coordinates[0]?.length) continue
    const ring = geometry.coordinates[0]
    const [ox, oy] = ring[0]!
    let x = 0,
      y = 0,
      a = 0
    for (let i = 1; i < ring.length; i++) {
      const p = ring[i - 1]!,
        q = ring[i]!
      const dx = p[0]! - ox!,
        dy = p[1]! - oy!,
        ex = q[0]! - ox!,
        ey = q[1]! - oy!
      const cross = dx * ey - dy * ex
      x += (dx + ex) * cross
      y += (dy + ey) * cross
      a += cross
    }
    if (a)
      labels.features.push({
        type: 'Feature',
        properties: { name },
        geometry: { type: 'Point', coordinates: [ox! + x / (3 * a), oy! + y / (3 * a)] },
      })
  }
  return labels
}
export function cityStyle(network: Network, buildings: Buildings): StyleSpecification {
  return {
    version: 8,
    sources: {
      streets: { type: 'geojson', data: network, tolerance: 0.15 },
      parks: { type: 'geojson', data: parkLabels(network) },
      buildings: { type: 'geojson', data: buildings, tolerance: 0.1 },
      edits: { type: 'geojson', data: empty },
      shadow: { type: 'geojson', data: empty },
      thermal: { type: 'geojson', data: empty },
    },
    layers: [
      { id: 'city', type: 'background', paint: { 'background-color': '#162332' } },
      {
        id: 'parks',
        source: 'streets',
        type: 'fill',
        filter: ['==', ['geometry-type'], 'Polygon'],
        paint: { 'fill-color': '#15534b', 'fill-outline-color': '#3a766c' },
      },
      {
        id: 'park-edge',
        source: 'streets',
        type: 'line',
        filter: ['==', ['geometry-type'], 'Polygon'],
        paint: { 'line-color': '#3b6961', 'line-width': 1.5 },
      },
      {
        id: 'street-edge',
        source: 'streets',
        type: 'line',
        filter: ['in', ['get', 'kind'], ['literal', roads]],
        layout: { 'line-cap': 'round', 'line-join': 'round' },
        paint: {
          'line-color': '#162332',
          'line-width': [
            'interpolate',
            ['exponential', 2],
            ['zoom'],
            14,
            2,
            17,
            [
              'match',
              ['get', 'kind'],
              ['primary', 'secondary', 'trunk', 'motorway'],
              26,
              ['tertiary', 'residential'],
              17,
              10,
            ],
            20,
            74,
          ],
        },
      },
      {
        id: 'street',
        source: 'streets',
        type: 'line',
        filter: ['in', ['get', 'kind'], ['literal', roads]],
        layout: { 'line-cap': 'round', 'line-join': 'round' },
        paint: {
          'line-color': [
            'match',
            ['get', 'kind'],
            ['primary', 'secondary', 'trunk', 'motorway'],
            streetColor,
            ['tertiary', 'residential'],
            '#415266',
            '#35495e',
          ],
          'line-width': [
            'interpolate',
            ['exponential', 2],
            ['zoom'],
            14,
            1,
            17,
            [
              'match',
              ['get', 'kind'],
              ['primary', 'secondary', 'trunk', 'motorway'],
              23,
              ['tertiary', 'residential'],
              14,
              8,
            ],
            20,
            71,
          ],
        },
      },
      {
        id: 'lane',
        minzoom: 15.5,
        source: 'streets',
        type: 'line',
        filter: ['in', ['get', 'kind'], ['literal', roads.slice(0, 5)]],
        paint: {
          'line-color': '#8798a6',
          'line-width': 0.8,
          'line-dasharray': [6, 8],
          'line-opacity': 0.6,
        },
      },
      {
        id: 'paths',
        source: 'streets',
        type: 'line',
        filter: [
          'all',
          ['==', ['geometry-type'], 'LineString'],
          ['!', ['in', ['get', 'kind'], ['literal', roads]]],
        ],
        layout: { 'line-cap': 'round', 'line-join': 'round' },
        paint: {
          'line-color': '#8495a1',
          'line-opacity': 0.63,
          'line-width': ['interpolate', ['exponential', 2], ['zoom'], 14, 0.5, 17, 2.8, 20, 14],
        },
      },
      {
        id: 'crossings',
        minzoom: 17,
        source: 'streets',
        type: 'circle',
        filter: ['==', ['get', 'kind'], 'crossing'],
        paint: { 'circle-color': '#d9e7f2', 'circle-opacity': 0.8, 'circle-radius': 2 },
      },
      {
        id: 'benches',
        minzoom: 16,
        source: 'streets',
        type: 'circle',
        filter: ['==', ['get', 'kind'], 'bench'],
        paint: {
          'circle-color': '#5ccbb0',
          'circle-radius': 3,
          'circle-stroke-color': '#101827',
          'circle-stroke-width': 1,
        },
      },
      {
        id: 'thermal',
        source: 'thermal',
        type: 'fill',
        paint: { 'fill-color': ['get', 'color'], 'fill-opacity': thermalOpacity },
      },
      {
        id: 'shadow',
        source: 'shadow',
        type: 'fill',
        paint: { 'fill-color': '#071431', 'fill-opacity': 0.75 },
      },
      {
        id: 'footprints',
        source: 'buildings',
        type: 'fill',
        paint: { 'fill-color': '#61738b', 'fill-opacity': 0.9, 'fill-outline-color': '#9eacb6' },
      },
      {
        id: 'proposed',
        source: 'edits',
        type: 'fill',
        paint: { 'fill-color': '#ffb547', 'fill-outline-color': '#ffe7b5' },
      },
      {
        id: 'park-names',
        source: 'parks',
        type: 'symbol',
        layout: {
          'text-field': ['get', 'name'],
          'text-font': font,
          'text-size': 13,
          'text-letter-spacing': 0.05,
          'text-max-width': 11,
        },
        paint: { 'text-color': '#e1fff3', 'text-halo-color': '#031d1e', 'text-halo-width': 2.15 },
      },
      {
        id: 'roads',
        source: 'streets',
        type: 'symbol',
        filter: ['all', ['in', ['get', 'kind'], ['literal', roads]], ['!=', ['get', 'name'], '']],
        layout: {
          'text-field': ['get', 'name'],
          'text-font': font,
          'text-size': ['interpolate', ['linear'], ['zoom'], 14, 11, 18, 13],
          'text-letter-spacing': 0.035,
          'symbol-placement': 'line',
          'text-pitch-alignment': 'viewport',
          'text-max-angle': 25,
          'symbol-spacing': 330,
          'text-padding': 11,
        },
        paint: { 'text-color': '#dce8f7', 'text-halo-color': '#132438', 'text-halo-width': 2.1 },
      },
    ],
  }
}
