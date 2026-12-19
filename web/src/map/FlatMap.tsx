import { useEffect, useRef, useMemo, type PointerEvent } from 'react'
import type { Building, Coord } from '../contracts'
import { useData } from '../data'
import { useSpace } from '../state'
import {
  cellTiles,
  clamp,
  editBuildings,
  fittedCamera,
  flatProjector,
  type Pixel,
} from './geometry'
import { roads, streetColor, thermalOpacity } from './style'
import Overlay from './Overlay'
import type { SurfaceProps } from './types'

export default function FlatMap({ network, buildings, onPick, width, height }: SurfaceProps) {
  const canvas = useRef<HTMLCanvasElement>(null)
  const camera = useSpace((s) => s.camera)
  const command = useSpace((s) => s.command)
  const area = useSpace((s) => s.area)
  const layers = useSpace((s) => s.layers)
  const set = useSpace((s) => s.set)
  const thermal = useSpace((s) => s.thermal)
  const { walk, comparison, grid, page, shadows } = useData()
  const { project, unproject } = useMemo(
    () => flatProjector(camera, width, height),
    [camera, width, height],
  )
  const objects = useRef<{ building: Building; shape: Path2D }[]>([])
  const latest = useRef({ camera, walk, comparison })
  useEffect(() => {
    latest.current = { camera, walk, comparison }
  })
  useEffect(() => {
    const c = latest.current
    const current = c.camera
    switch (command.type) {
      case 'closer':
      case 'further':
        set({
          camera: {
            ...current,
            zoom: clamp(current.zoom + (command.type === 'closer' ? 1 : -1), 13, 20),
          },
        })
        break
      case 'focus':
        set({ camera: { ...current, center: command.point, zoom: Math.max(17, current.zoom) } })
        break
      case 'restore':
        set({ camera: { ...command.camera, pitch: 0, bearing: 0 } })
        break
      case 'fit':
      case 'reset':
        set({ camera: fittedCamera(area, c.walk, width, height, c.comparison, false) })
        break
    }
  }, [command, set, area, width, height])

  useEffect(() => {
    const target = canvas.current
    if (!target) return
    const wheel = (e: WheelEvent) => {
      e.preventDefault()
      const current = latest.current.camera
      set({ camera: { ...current, zoom: clamp(current.zoom - e.deltaY / 500, 13, 20) } })
    }
    target.addEventListener('wheel', wheel, { passive: false })
    return () => target.removeEventListener('wheel', wheel)
  }, [set])
  useEffect(() => {
    const ctx = canvas.current?.getContext('2d')
    if (!ctx) return
    const scale = Math.min(window.devicePixelRatio, 1.6)
    ctx.canvas.width = Math.round(width * scale)
    ctx.canvas.height = Math.round(height * scale)
    ctx.scale(scale, scale)
    const line = (coords: number[][], p: Path2D) => {
      coords.forEach((v, i) => {
        const { x, y } = project(v as Coord)
        if (!i) p.moveTo(x, y)
        else p.lineTo(x, y)
      })
    }
    const polygon = (rings: number[][][], fill: string, stroke?: string) => {
      const p = new Path2D()
      rings.forEach((ring) => {
        line(ring, p)
        p.closePath()
      })
      ctx.fillStyle = fill
      ctx.fill(p, 'evenodd')
      if (stroke) {
        ctx.lineWidth = 1
        ctx.strokeStyle = stroke
        ctx.stroke(p)
      }
      return p
    }
    ctx.fillStyle = '#162332'
    ctx.fillRect(0, 0, width, height)
    const labels = new Map<string, Pixel>()
    const scaleBars = Math.pow(2, clamp(camera.zoom - 16, -2.2, 3))
    ctx.lineCap = 'round'
    ctx.lineJoin = 'round'
    for (const { geometry: g, properties: p } of network.features) {
      if (g.type === 'Polygon') {
        polygon(g.coordinates, '#15534b', '#3b6961')
        if (p.name && g.coordinates[0]?.length)
          labels.set(p.name, project(g.coordinates[0][0] as Coord))
      }
    }
    for (const { geometry: g, properties: p } of network.features) {
      if (g.type === 'LineString') {
        const main = roads.includes(p.kind)
        if (!main && !layers.paths) continue
        const path = new Path2D()
        line(g.coordinates, path)
        ctx.strokeStyle = main ? streetColor : '#6b8191'
        ctx.lineWidth = Math.max(
          0.5,
          scaleBars * (main ? (roads.indexOf(p.kind) < 5 ? 11 : 5) : 1.35),
        )
        ctx.stroke(path)
        if (main && p.name && !labels.has(p.name)) {
          const pos = project(g.coordinates[Math.floor(g.coordinates.length * 0.5)] as Coord)
          if (pos.x > 0 && pos.x < width && pos.y > 0 && pos.y < height) labels.set(p.name, pos)
        }
      }
    }
    if (page === 'thermal' && grid.data) {
      ctx.globalAlpha = thermalOpacity
      for (const tile of cellTiles(grid.data.data, thermal).features)
        polygon(tile.geometry.coordinates, tile.properties.color)
      ctx.globalAlpha = 1
    }
    if (layers.shadows && shadows.data)
      for (const s of shadows.data.data.polygons.features)
        polygon(s.geometry.coordinates, '#091835c4')
    objects.current = []
    if (layers.buildings) {
      for (const f of [...buildings.features, ...editBuildings(walk.edits).features]) {
        const edit = f.properties.kind === 'virtual'
        const shape = polygon(
          f.geometry.coordinates,
          edit ? '#ffaa4f' : '#546984',
          edit ? '#ffe2a6' : '#7a8da4',
        )
        objects.current.push({ shape, building: f.properties })
      }
    }
    if (!layers.labels) return
    const seen: Pixel[] = []
    ctx.font = '500 12px Inter,sans-serif'
    ctx.lineWidth = 3
    ctx.strokeStyle = '#1b2b3d'
    ctx.fillStyle = '#d1dcea'
    ctx.textAlign = 'center'
    for (const [text, p] of labels) {
      if (seen.some((o) => Math.abs(o.x - p.x) < 170 && Math.abs(o.y - p.y) < 63)) continue
      ctx.strokeText(text, p.x, p.y, 170)
      ctx.fillText(text, p.x, p.y, 170)
      seen.push(p)
    }
  }, [
    network,
    buildings,
    project,
    width,
    height,
    walk.edits,
    camera.zoom,
    layers,
    shadows.data,
    page,
    grid.data,
    thermal,
  ])
  const fingers = useRef(new Map<number, Pixel>())
  const moved = useRef(false)
  const local = (e: PointerEvent<HTMLCanvasElement>) => {
    const rect = e.currentTarget.getBoundingClientRect()
    return { x: e.clientX - rect.x, y: e.clientY - rect.y }
  }
  const up = (e: PointerEvent<HTMLCanvasElement>) => {
    fingers.current.delete(e.pointerId)
    if (moved.current || fingers.current.size) return
    const p = local(e)
    const ctx = canvas.current!.getContext('2d')
    const dpr = Math.min(window.devicePixelRatio, 1.6)
    const found = objects.current.find((f) =>
      ctx?.isPointInPath(f.shape, p.x * dpr, p.y * dpr, 'evenodd'),
    )
    onPick(unproject(p), found?.building)
  }
  const pan = (x: number, y: number) =>
    set({ camera: { ...camera, center: unproject({ x: width / 2 + x, y: height / 2 + y }) } })
  return (
    <>
      <canvas
        className="map-canvas flat"
        ref={canvas}
        data-engine="flat"
        tabIndex={0}
        aria-label="Flat street map. Pan with arrow keys and zoom with plus or minus."
        onKeyDown={(e) => {
          const steps: Record<string, Coord> = {
            ArrowUp: [0, -65],
            ArrowDown: [0, 65],
            ArrowLeft: [-65, 0],
            ArrowRight: [65, 0],
          }
          if (steps[e.key]) {
            e.preventDefault()
            pan(...steps[e.key]!)
          }
          if (e.key === '+' || e.key === '-') {
            e.preventDefault()
            set({ command: { type: e.key === '+' ? 'closer' : 'further' } })
          }
        }}
        onPointerDown={(e) => {
          e.currentTarget.setPointerCapture(e.pointerId)
          fingers.current.set(e.pointerId, local(e))
          moved.current = fingers.current.size > 1
        }}
        onPointerMove={(e) => {
          const prev = fingers.current.get(e.pointerId)
          if (!prev) return
          const p = local(e)
          const other = [...fingers.current.entries()].find(([key]) => key !== e.pointerId)?.[1]
          if (other) {
            const d1 = Math.hypot(other.x - prev.x, other.y - prev.y),
              d2 = Math.hypot(other.x - p.x, other.y - p.y)
            if (d1 > 5 && d2 > 5)
              set({ camera: { ...camera, zoom: clamp(camera.zoom + Math.log2(d2 / d1), 13, 20) } })
          } else if (moved.current || Math.hypot(prev.x - p.x, prev.y - p.y) > 4) {
            moved.current = true
            pan(prev.x - p.x, prev.y - p.y)
          } else return
          fingers.current.set(e.pointerId, p)
        }}
        onPointerUp={up}
        onPointerCancel={(e) => {
          fingers.current.delete(e.pointerId)
          moved.current = true
        }}
      />
      <Overlay project={project} width={width} height={height} />
    </>
  )
}
