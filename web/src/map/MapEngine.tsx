import { useEffect, useRef, useState } from 'react'
import { Map as MapLibre, setWorkerCount, setWorkerUrl, type GeoJSONSource } from 'maplibre-gl'
import worker from 'maplibre-gl/dist/maplibre-gl-worker.mjs?url'
import 'maplibre-gl/dist/maplibre-gl.css'
import { useData } from '../data'
import { useSpace } from '../state'
import { cityLayer, type CitySettings } from './city'
import { cityStyle, empty } from './style'
import { mapRatio, softwareRenderer } from './quality'
import { cellTiles, editBuildings, fittedCamera, type Project } from './geometry'
import Overlay from './Overlay'
import type { SurfaceProps } from './types'

setWorkerUrl(worker)
setWorkerCount(2)

type Engine = {
  map: MapLibre
  city: ReturnType<typeof cityLayer>
  project: Project
  refreshResolution: () => void
}

export default function MapEngine({
  network,
  buildings,
  onPick,
  width,
  height,
  onFail,
}: SurfaceProps) {
  const container = useRef<HTMLDivElement>(null)
  const [engine, setEngine] = useState<Engine>()
  const [, redraw] = useState(0)
  const { shadows, preview, page, grid, walk, comparison } = useData()
  const area = useSpace((s) => s.area)
  const set = useSpace((s) => s.set)
  const command = useSpace((s) => s.command)
  const lowPower = useSpace((s) => s.lowPower)
  const mode3d = useSpace((s) => s.mode3d)
  const layers = useSpace((s) => s.layers)
  const thermal = useSpace((s) => s.thermal)
  const settings: CitySettings = {
    sun: preview,
    edits: walk.edits,
    visible: layers.buildings && mode3d,
    shadow: layers.shadows,
    cloud: walk.weather.cloudPct,
    lowPower,
  }
  const latest = useRef({
    onPick,
    onFail,
    width,
    height,
    walk,
    comparison,
    mode3d,
    settings,
    command,
  })
  useEffect(() => {
    latest.current = { onPick, onFail, width, height, walk, comparison, mode3d, settings, command }
  })
  useEffect(() => {
    const el = container.current
    if (!el) return
    let map: MapLibre | undefined
    let done = false
    const fail = () => {
      if (!done) latest.current.onFail()
    }
    try {
      const first = latest.current
      const camera = fittedCamera(
        area,
        first.walk,
        first.width,
        first.height,
        first.comparison,
        first.mode3d,
      )
      const created = new MapLibre({
        container: el,
        style: cityStyle(network, buildings),
        attributionControl: false,
        ...camera,
        minZoom: 13.2,
        maxZoom: 20,
        maxPitch: 68,
        renderWorldCopies: false,
        pixelRatio: mapRatio(
          first.width,
          first.height,
          window.devicePixelRatio,
          first.settings.lowPower,
        ),
        canvasContextAttributes: {
          antialias: false,
          preserveDrawingBuffer: false,
        },
        fadeDuration: 0,
      })
      map = created
      const canvas = created.getCanvas()
      canvas.setAttribute(
        'aria-label',
        'Neighbourhood map. Pan with arrows, zoom with plus or minus. Shift and arrows turn the camera.',
      )
      const software = softwareRenderer(canvas)
      const city = cityLayer(area, buildings, first.settings)
      let restore: number | undefined
      let resizing = false
      const resolution = (moving: boolean) => {
        const { width, height, settings } = latest.current
        const preview = moving && (software || settings.lowPower)
        const desired = mapRatio(width, height, window.devicePixelRatio, settings.lowPower, preview)
        if (resizing || done) return
        const changed = city.setPreview(preview)
        if (created.getPixelRatio() === desired) {
          if (changed) created.triggerRepaint()
          return
        }
        // setPixelRatio performs a resize, which itself can emit movement events.
        resizing = true
        try {
          created.setPixelRatio(desired)
        } finally {
          resizing = false
        }
      }
      created.on('movestart', () => {
        if (resizing || !created.isMoving()) return
        window.clearTimeout(restore)
        resolution(true)
      })
      created.on('remove', () => window.clearTimeout(restore))
      created.on('webglcontextlost', fail)
      created.on('error', fail)
      created.on('load', () => {
        if (done) return
        try {
          created.addLayer(city.layer, 'park-names')
          setEngine({
            map: created,
            city,
            project: (point) => created.project(point),
            refreshResolution: () => resolution(created.isMoving()),
          })
        } catch {
          fail()
        }
      })
      created.on('click', (e) => {
        const ctx = latest.current
        const building = ctx.mode3d
          ? city.pick(e.point, ctx.width, ctx.height)
          : created.queryRenderedFeatures(e.point, { layers: ['footprints'] })[0]?.properties
        ctx.onPick(e.lngLat.toArray(), building as Parameters<SurfaceProps['onPick']>[1])
      })
      created.on('move', () => redraw((n) => n + 1))
      created.on('moveend', () => {
        if (resizing) return
        window.clearTimeout(restore)
        restore = window.setTimeout(() => {
          if (!done && !created.isMoving()) resolution(false)
        }, 130)
        const center = created.getCenter()
        set({
          camera: {
            center: center.toArray(),
            pitch: created.getPitch(),
            bearing: created.getBearing(),
            zoom: created.getZoom(),
          },
        })
      })
    } catch {
      fail()
    }
    return () => {
      done = true
      map?.remove()
    }
  }, [area, network, buildings, set])
  useEffect(() => {
    engine?.refreshResolution()
  }, [engine, width, height, lowPower])
  useEffect(() => {
    if (!engine) return
    const { map, city } = engine
    city.update(latest.current.settings)
    map.triggerRepaint()
  }, [engine, preview, walk.edits, walk.weather.cloudPct, layers, mode3d, lowPower])
  useEffect(() => {
    if (!engine) return
    const { map } = engine
    if (command.type !== 'reset' && command.type !== 'fit') return
    const c = latest.current
    const fit = fittedCamera(area, c.walk, width, height, c.comparison, c.mode3d)
    map.jumpTo(fit)
  }, [engine, width, height, area, command])
  useEffect(() => {
    if (!engine) return
    const { map } = engine
    const duration = window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 0 : 420
    switch (command.type) {
      case 'closer':
        map.zoomIn({ duration })
        break
      case 'further':
        map.zoomOut({ duration })
        break
      case 'north':
        map.resetNorth({ duration })
        break
      case 'rotateLeft':
      case 'rotateRight':
        map.rotateTo(map.getBearing() + (command.type === 'rotateLeft' ? -30 : 30), { duration })
        break
      case 'tilt':
        map.easeTo({ pitch: 49, duration })
        break
      case 'flat':
        map.easeTo({ pitch: 0, bearing: 0, duration })
        break
      case 'focus':
        map.easeTo({ center: command.point, zoom: Math.max(map.getZoom(), 17.25), duration })
        break
      case 'restore':
        map.jumpTo(command.camera)
        break
    }
  }, [engine, command])
  useEffect(() => {
    if (!engine) return
    const { map } = engine
    const show = (key: string, on: boolean) =>
      map.setLayoutProperty(key, 'visibility', on ? 'visible' : 'none')
    show('paths', layers.paths)
    show('crossings', layers.paths)
    show('footprints', !mode3d && layers.buildings)
    show('proposed', !mode3d && layers.buildings)
    show('roads', layers.labels)
    show('park-names', layers.labels)
    show('shadow', !mode3d && layers.shadows)
    if (mode3d) {
      map.dragRotate.enable()
      map.touchPitch.enable()
    } else {
      map.dragRotate.disable()
      map.touchPitch.disable()
    }
  }, [engine, layers, mode3d])
  useEffect(() => {
    engine?.map.getSource<GeoJSONSource>('edits')?.setData(editBuildings(walk.edits))
  }, [engine, walk.edits])
  useEffect(() => {
    engine?.map
      .getSource<GeoJSONSource>('shadow')
      ?.setData(!mode3d && shadows.data ? shadows.data.data.polygons : empty)
  }, [engine, shadows.data, mode3d])
  useEffect(() => {
    engine?.map
      .getSource<GeoJSONSource>('thermal')
      ?.setData(page === 'thermal' && grid.data ? cellTiles(grid.data.data, thermal) : empty)
  }, [engine, grid.data, page, thermal])
  return (
    <>
      <div className="map-canvas" ref={container} data-engine={engine ? 'webgl' : 'loading'} />
      {engine && (
        <Overlay
          project={engine.project}
          {...(mode3d && { projectRoof: engine.city.projectRoof })}
          width={width}
          height={height}
        />
      )}
    </>
  )
}
