import {
  AmbientLight,
  BackSide,
  BufferGeometry,
  Camera,
  Color,
  DirectionalLight,
  DoubleSide,
  Float32BufferAttribute,
  LineBasicMaterial,
  LineSegments,
  Matrix4,
  Mesh,
  MeshLambertMaterial,
  PCFShadowMap,
  PlaneGeometry,
  Raycaster,
  Scene,
  ShadowMaterial,
  ShapeUtils,
  Vector2,
  Vector3,
  WebGLRenderer,
} from 'three'
import type { CustomLayerInterface } from 'maplibre-gl'
import type { Position } from 'geojson'
import type { Area, Building, Buildings, Coord, Edit, Sun } from '../contracts'
import { clamp, editBuildings, metreAt, projectWorld, type Pixel } from './geometry'

type Block = {
  roof: LineSegments<BufferGeometry, LineBasicMaterial>
  solid: Mesh<BufferGeometry, MeshLambertMaterial>
  triangles: Building[]
}
type SunAngles = Pick<Sun, 'azimuthDeg' | 'elevationDeg'>
export type CitySettings = {
  sun: SunAngles | undefined
  edits: Edit[]
  visible: boolean
  shadow: boolean
  cloud: number
  lowPower: boolean
}

function createBlock(features: Buildings['features'], origin: Coord, unit: number): Block {
  const pos: number[] = [],
    edges: number[] = [],
    colors: number[] = [],
    uv: number[] = [],
    triangles: Building[] = []
  const xy = (coord: Position) => {
    const p = projectWorld(coord)
    return new Vector2((p[0] - origin[0]) / unit, (origin[1] - p[1]) / unit)
  }
  const vertex = (p: Vector2, z: number, color: Color, u: number, v: number) => {
    pos.push(p.x, p.y, z)
    colors.push(color.r, color.g, color.b)
    uv.push(u, v)
  }
  for (const { geometry, properties: building } of features) {
    const rings = geometry.coordinates.map((ring, i) => {
      const points = ring.slice(0, -1).map(xy)
      if (ShapeUtils.isClockWise(points) === (i === 0)) points.reverse()
      return points
    })
    if (!rings[0]?.length) continue
    const h = building.heightM
    const virtual = building.kind === 'virtual'
    const variation = 0.88 + Math.abs(Math.sin(h * 19 + rings[0][0]!.x)) * 0.24
    const roof = new Color(virtual ? '#ffcb6e' : '#c5cbd4').multiplyScalar(variation)
    const facade = new Color(virtual ? '#f99e3e' : '#a8afbb').multiplyScalar(variation)
    const base = facade.clone().multiplyScalar(0.58)
    const faces = ShapeUtils.triangulateShape(rings[0], rings.slice(1))
    const points = rings.flat()
    for (const face of faces) {
      for (const i of face) vertex(points[i]!, h, roof, 0, -1)
      triangles.push(building)
    }
    for (const ring of rings) {
      for (let i = 0; i < ring.length; i++) {
        const p = ring[i]!,
          q = ring[(i + 1) % ring.length]!
        const length = p.distanceTo(q)
        edges.push(p.x, p.y, h + 0.08, q.x, q.y, h + 0.08)
        vertex(p, 0, base, 0, 0)
        vertex(q, 0, base, length, 0)
        vertex(q, h, facade, length, h)
        vertex(p, 0, base, 0, 0)
        vertex(q, h, facade, length, h)
        vertex(p, h, facade, 0, h)
        triangles.push(building, building)
      }
    }
  }
  const geo = new BufferGeometry()
  geo.setAttribute('position', new Float32BufferAttribute(pos, 3))
  geo.setAttribute('uv', new Float32BufferAttribute(uv, 2))
  geo.setAttribute('color', new Float32BufferAttribute(colors, 3))
  geo.computeVertexNormals()
  const material = new MeshLambertMaterial({ vertexColors: true, side: DoubleSide })
  material.shadowSide = BackSide
  // A subdued facade scale cue fades out at distance. It carries no inferred floor counts.
  material.onBeforeCompile = (shader) => {
    shader.vertexShader =
      'varying vec2 elevationUV;\n' +
      shader.vertexShader.replace('#include <uv_vertex>', '#include <uv_vertex>\nelevationUV=uv;')
    shader.fragmentShader =
      'varying vec2 elevationUV;\n' +
      shader.fragmentShader.replace(
        '#include <color_fragment>',
        `
      #include <color_fragment>
      vec2 cells = elevationUV / vec2(3.2,3.6);
      vec2 inset = abs(fract(cells) - 0.5);
      float lod = (1.0 - smoothstep(0.22,0.48, length(fwidth(cells)))) * step(0.0, elevationUV.y);
      float glass = 1.0 - smoothstep(0.26,0.38,max(inset.x,inset.y));
      diffuseColor.rgb *= 1.0 - 0.58 * glass * lod;
    `,
      )
    // The projection mirrors Y. Keep our explicitly outward ENU normals for double-sided faces.
    shader.fragmentShader = shader.fragmentShader.replace(
      '#include <normal_fragment_begin>',
      '#include <normal_fragment_begin>\nnormal *= faceDirection;',
    )
  }
  const solid = new Mesh(geo, material)
  solid.castShadow = true
  solid.receiveShadow = true
  const border = new BufferGeometry()
  border.setAttribute('position', new Float32BufferAttribute(edges, 3))
  const roof = new LineSegments(
    border,
    new LineBasicMaterial({
      color: '#eee2cc',
      transparent: true,
      opacity: 0.27,
      depthWrite: false,
    }),
  )
  return { solid, roof, triangles }
}
function disposeBlock(block: Block) {
  for (const item of [block.roof, block.solid]) {
    item.removeFromParent()
    item.geometry.dispose()
    item.material.dispose()
  }
}

export function cityLayer(area: Area, buildings: Buildings, settings: CitySettings) {
  const origin = projectWorld(area.center),
    unit = metreAt(area.center[1])
  const transform = new Matrix4()
    .makeTranslation(origin[0], origin[1], 0)
    .scale(new Vector3(unit, -unit, unit))
  const scene = new Scene(),
    camera = new Camera()
  const blocks = createBlock(buildings.features, origin, unit)
  const ground = new Mesh(
    new PlaneGeometry(4200, 4200),
    new ShadowMaterial({
      color: '#071433',
      opacity: 0.78,
      transparent: true,
      depthWrite: false,
      side: DoubleSide,
    }),
  )
  ground.receiveShadow = true
  ground.material.forceSinglePass = true
  const ambient = new AmbientLight('#b1cfff', 1.32)
  const sun = new DirectionalLight('#ffd399', 3.3)
  sun.castShadow = true
  sun.shadow.mapSize.set(settings.lowPower ? 1024 : 2048, settings.lowPower ? 1024 : 2048)
  sun.shadow.camera.up.set(0, 0, 1)
  Object.assign(sun.shadow.camera, {
    left: -1200,
    right: 1200,
    top: 1200,
    bottom: -1200,
    near: 5,
    far: 6000,
  })
  sun.shadow.camera.updateProjectionMatrix()
  sun.shadow.bias = -0.00009
  sun.shadow.normalBias = 0.18
  sun.shadow.radius = 1.2
  scene.add(ground, blocks.solid, blocks.roof, ambient, sun, sun.target)
  let renderer: WebGLRenderer | undefined
  let proposed: Block | undefined
  let edits: Edit[] | undefined
  let visible = settings.visible
  let shadow = settings.shadow
  let lowPower = settings.lowPower
  let preview = false
  let lastSun = ''
  const update = (config: CitySettings) => {
    visible = config.visible
    shadow = config.shadow
    if (lowPower !== config.lowPower) {
      lowPower = config.lowPower
      const size = lowPower ? 1024 : 2048
      sun.shadow.mapSize.set(size, size)
      sun.shadow.map?.dispose()
      sun.shadow.map = null
    }
    const elevation = config.sun?.elevationDeg ?? 18
    const azimuth = config.sun?.azimuthDeg ?? 130
    const key = [elevation, azimuth, shadow, visible, lowPower].join('/')
    const dirty = edits !== config.edits || lastSun !== key
    lastSun = key
    if (edits !== config.edits) {
      edits = config.edits
      if (proposed) {
        disposeBlock(proposed)
        proposed = undefined
      }
      if (edits.length) {
        proposed = createBlock(editBuildings(edits).features, origin, unit)
        scene.add(proposed.solid, proposed.roof)
      }
    }
    const elev = (Math.max(0.5, elevation) * Math.PI) / 180
    const az = (azimuth * Math.PI) / 180
    sun.position
      .set(Math.sin(az) * Math.cos(elev), Math.cos(az) * Math.cos(elev), Math.sin(elev))
      .multiplyScalar(3000)
    // Fit the shadow frustum to the foreshortened ground plane at low elevations.
    const extent = 1050 * Math.sin(elev)
    sun.shadow.camera.bottom = -extent - 10
    sun.shadow.camera.top = extent + 215
    sun.shadow.camera.updateProjectionMatrix()
    const daylight = clamp(elevation / 6, 0, 1)
    const attenuation = 1 - 0.007 * config.cloud
    sun.intensity = daylight * attenuation * (3.5 + 5.5 * clamp((28 - elevation) / 20, 0, 1))
    sun.color.set(elevation < 15 ? '#ffb05c' : elevation < 38 ? '#ffd398' : '#fff1d3')
    ambient.intensity = 0.47 + 0.73 * daylight
    ground.visible = shadow && elevation > 0
    ground.material.opacity = 0.8 * attenuation
    if (renderer) {
      renderer.shadowMap.enabled = shadow && elevation > 0
      if (dirty) renderer.shadowMap.needsUpdate = true
    }
  }
  update(settings)
  function pick(pixel: Pixel, w: number, h: number) {
    if (!visible) return
    const near = new Vector3((2 * pixel.x) / w - 1, 1 - (2 * pixel.y) / h, -1).applyMatrix4(
      camera.projectionMatrixInverse,
    )
    const far = new Vector3((2 * pixel.x) / w - 1, 1 - (2 * pixel.y) / h, 1).applyMatrix4(
      camera.projectionMatrixInverse,
    )
    const ray = new Raycaster(near, far.sub(near).normalize())
    const hit = ray.intersectObjects(
      proposed ? [proposed.solid, blocks.solid] : [blocks.solid],
      false,
    )[0]
    if (hit?.faceIndex == null) return
    return hit.object === blocks.solid
      ? blocks.triangles[hit.faceIndex]
      : proposed?.triangles[hit.faceIndex]
  }
  const layer: CustomLayerInterface = {
    id: 'sunlit-city',
    type: 'custom',
    renderingMode: '3d',
    onAdd(map, gl) {
      renderer = new WebGLRenderer({ canvas: map.getCanvas(), context: gl })
      renderer.autoClear = false
      renderer.shadowMap.enabled = ground.visible
      renderer.shadowMap.type = PCFShadowMap
      renderer.shadowMap.autoUpdate = false
      renderer.shadowMap.needsUpdate = true
    },
    render(gl, options) {
      if (!visible || !renderer) return
      camera.projectionMatrix
        .fromArray(options.defaultProjectionData.mainMatrix)
        .multiply(transform)
      camera.projectionMatrixInverse.copy(camera.projectionMatrix).invert()
      blocks.roof.visible = !lowPower && !preview
      if (proposed) proposed.roof.visible = blocks.roof.visible
      renderer.resetState()
      renderer.setViewport(0, 0, gl.drawingBufferWidth, gl.drawingBufferHeight)
      renderer.render(scene, camera)
      renderer.resetState()
    },
    onRemove() {
      disposeBlock(blocks)
      if (proposed) disposeBlock(proposed)
      ground.geometry.dispose()
      ground.material.dispose()
      sun.shadow.dispose()
      renderer?.dispose()
      renderer = undefined
    },
  }
  return {
    layer,
    update,
    pick,
    projectRoof(edit: Edit, width: number, height: number): Pixel | undefined {
      if (!visible || !renderer) return
      const [x, y] = projectWorld(edit.center)
      // Match the metre-scale building mesh, including perspective at high pitch.
      const roof = new Vector3(
        (x - origin[0]) / unit,
        (origin[1] - y) / unit,
        edit.heightM,
      ).applyMatrix4(camera.projectionMatrix)
      if (Math.abs(roof.z) > 1) return
      return { x: ((roof.x + 1) * width) / 2, y: ((1 - roof.y) * height) / 2 }
    },
    setPreview: (active: boolean) => {
      if (preview === active) return false
      preview = active
      return true
    },
  }
}
