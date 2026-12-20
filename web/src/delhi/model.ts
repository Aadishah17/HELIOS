import { ServiceError } from '../api'
import type { Coord, DelhiIndex, DelhiRoute, Place } from '../contracts'
import { inside } from '../map/geometry'

export type Spot = Pick<Place, 'name' | 'point'>

export function areaCode([lon, lat]: Coord) {
  return 'delhi-' + Math.round(lon * 1000) + '-' + Math.round(lat * 1000)
}

function validPoint(point: Coord) {
  return (
    Array.isArray(point) &&
    point.length === 2 &&
    point.every(Number.isFinite) &&
    inside(point, [68, 6, 98, 38])
  )
}

export function checkIndex(index: DelhiIndex, version: string) {
  if (
    !version ||
    version !== index.version ||
    !Array.isArray(index.bounds) ||
    index.bounds.length !== 4 ||
    !validPoint([index.bounds[0], index.bounds[1]]) ||
    !validPoint([index.bounds[2], index.bounds[3]]) ||
    index.bounds[0] >= index.bounds[2] ||
    index.bounds[1] >= index.bounds[3] ||
    !Array.isArray(index.boundary) ||
    index.boundary.length === 0 ||
    !index.boundary.every(
      (ring) => Array.isArray(ring) && ring.length >= 3 && ring.every(validPoint),
    ) ||
    !Array.isArray(index.places) ||
    !index.places.every(
      (p) =>
        p &&
        typeof p.name === 'string' &&
        typeof p.id === 'string' &&
        typeof p.kind === 'string' &&
        validPoint(p.point),
    )
  )
    throw new ServiceError(
      'The Delhi map is incomplete or out of date. Refresh it to continue.',
      409,
    )
  return index
}

export function checkRoute(route: DelhiRoute) {
  if (
    !Array.isArray(route.line) ||
    route.line.length < 2 ||
    !route.line.every(validPoint) ||
    ![route.distanceM, route.durationSeconds, route.originSnapM, route.destinationSnapM].every(
      (n) => Number.isFinite(n) && n >= 0,
    )
  )
    throw new ServiceError('The mapped walk is incomplete. Try another endpoint.', 502)
  return route
}

// The service supplies exterior rings. A point may belong to any one of them.
// Check the actual outline for feedback before sending a rounded neighbourhood ID.
export function inDelhi(index: DelhiIndex, point: Coord) {
  if (!inside(point, index.bounds)) return false
  const [x, y] = point
  return index.boundary.some((ring) => {
    let within = false
    let [ax, ay] = ring[ring.length - 1]!
    for (const [bx, by] of ring) {
      if (
        x >= Math.min(ax, bx) &&
        x <= Math.max(ax, bx) &&
        y >= Math.min(ay, by) &&
        y <= Math.max(ay, by) &&
        Math.abs((bx - ax) * (y - ay) - (by - ay) * (x - ax)) < 1e-12
      )
        return true
      if (by > y !== ay > y && x < ((ax - bx) * (y - by)) / (ay - by) + bx) within = !within
      ax = bx
      ay = by
    }
    return within
  })
}

const priorities = [
  'Dwarka',
  'Rohini',
  'Shahdara',
  'Mehrauli',
  'Najafgarh',
  'Narela',
  'Saket',
  'Karol Bagh',
  'Lajpat Nagar',
  'Chandni Chowk',
  'Connaught Place',
  'Janakpuri',
  'Vasant Kunj',
  'Pitampura',
  'Delhi',
  'New Delhi',
  'Civil Lines',
  'Hauz Khas',
  'Mayur Vihar',
  'Kalkaji',
  'Bawana',
].map(normalise)

function normalise(value: string) {
  // Keep combining marks so native-script names are searchable as supplied.
  return value
    .normalize('NFKC')
    .toLowerCase()
    .replace(/[^\p{L}\p{M}\p{N}]+/gu, ' ')
    .trim()
}

export function makeIndex(places: Place[]) {
  const entries = places
    .map((place) => {
      const name = normalise(place.name)
      const rank = priorities.indexOf(name)
      const locality =
        /^(city|town|suburb|neighbourhood|village|locality|district|quarter|hamlet)$/.test(
          place.kind,
        )
      return {
        place,
        name,
        text: name + ' ' + normalise(place.kind),
        priority: 2 * (rank < 0 ? priorities.length : rank) + (locality ? 0 : 1),
      }
    })
    .sort((a, b) => a.priority - b.priority || a.name.localeCompare(b.name))
  const prominent = new Set<string>()
  const popular: Place[] = []
  for (const item of entries) {
    if (!item.name || prominent.has(item.name)) continue
    prominent.add(item.name)
    popular.push(item.place)
    if (popular.length === 6) break
  }
  return {
    sorted: entries.map(({ place }) => place),
    popular,
    search: (term: string) => {
      const query = normalise(term)
      if (!query) return popular
      const words = query.split(' ')
      const exact: Place[] = [],
        start: Place[] = [],
        other: Place[] = []
      for (const item of entries) {
        if (item.name === query) exact.push(item.place)
        else if (item.name.startsWith(query)) start.push(item.place)
        else if (words.every((word) => item.text.includes(word))) other.push(item.place)
      }
      return exact.concat(start, other)
    },
  }
}

export function walkingTime(seconds: number) {
  const minutes = Math.max(1, Math.round(seconds / 60))
  const remainder = minutes % 60
  if (minutes < 60) return minutes + ' min'
  return Math.floor(minutes / 60) + ' h' + (remainder ? ' ' + remainder + ' min' : '')
}

export function pinName(places: Place[], [lon, lat]: Coord) {
  let nearest = Infinity
  let name = ''
  for (const place of places) {
    const distance =
      ((place.point[0] - lon) * Math.cos((lat * Math.PI) / 180)) ** 2 + (place.point[1] - lat) ** 2
    if (distance < nearest) {
      name = place.name
      nearest = distance
    }
  }
  return name && nearest < 0.025 ** 2 ? 'Pin near ' + name : 'Dropped pin'
}
