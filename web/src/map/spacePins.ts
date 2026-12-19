import type { PublicSpace } from '../contracts'
import type { Pixel, Project } from './geometry'

export const visiblePlaces = 10

// Many benches are only a few metres apart. Try the true position first, then
// short leader lines. Off-screen places stay available through the ranked list.
const offsets = [{ x: 0, y: 0 }]
for (const [radius, count] of [
  [43, 6],
  [78, 12],
  [105, 16],
] as const) {
  for (let i = 0; i < count; i++) {
    const angle = (2 * Math.PI * i) / count
    offsets.push({ x: Math.sin(angle) * radius, y: -Math.cos(angle) * radius })
  }
}

export function spacePins(
  places: PublicSpace[],
  activeId: string | undefined,
  project: Project,
  width: number,
  height: number,
  endpoints: Pixel[],
  tags: { x: number; y: number; width: number }[],
) {
  const compact = width < 500 || height < 370
  const occupied = endpoints.map((p) => ({ ...p, halfWidth: 22 }))
  const ranked = places.slice(0, visiblePlaces).map((place, i) => ({
    place,
    rank: i + 1,
    anchor: project(place.point),
    nearby: 0,
  }))
  // Give a selected location priority in tight views while preserving tab order.
  const selected = ranked.find((item) => item.place.id === activeId)
  const ordered = selected ? [selected, ...ranked.filter((item) => item !== selected)] : ranked
  const groups: typeof ordered = []
  for (const item of ordered) {
    const { anchor } = item
    if (anchor.x < 0 || anchor.x > width || anchor.y < 0 || anchor.y > height) continue
    const group =
      compact &&
      groups.find(
        (other) => (other.anchor.x - anchor.x) ** 2 + (other.anchor.y - anchor.y) ** 2 < 34 ** 2,
      )
    if (group) group.nearby++
    else groups.push(item)
  }
  const pins = []
  for (const item of groups) {
    const { anchor } = item
    const halfWidth = item.nearby ? 28 : 16
    for (const offset of offsets) {
      const x = anchor.x + offset.x,
        y = anchor.y + offset.y
      if (
        x < halfWidth + 5 ||
        x > width - halfWidth - (compact ? 54 : 66) ||
        y < (compact ? 75 : 109) ||
        y > height - 146
      )
        continue
      if (
        occupied.some(
          (p) => Math.abs(p.x - x) < p.halfWidth + halfWidth + 3 && Math.abs(p.y - y) < 36,
        )
      )
        continue
      if (
        tags.some(
          (tag) => Math.abs(tag.x - x) < tag.width / 2 + halfWidth + 6 && Math.abs(tag.y - y) < 40,
        )
      )
        continue
      occupied.push({ x, y, halfWidth })
      pins.push({ ...item, x, y })
      break
    }
  }
  return pins.sort((a, b) => a.rank - b.rank)
}
