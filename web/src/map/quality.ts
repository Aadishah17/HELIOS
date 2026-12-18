export function softwareRenderer(canvas: HTMLCanvasElement) {
  const gl = canvas.getContext('webgl2')
  const info = gl?.getExtension('WEBGL_debug_renderer_info')
  // Only the local rendering policy consumes this hint. Never store or send it.
  return (
    !!info &&
    /swiftshader|llvmpipe|software|softpipe|lavapipe/i.test(
      String(gl?.getParameter(info.UNMASKED_RENDERER_WEBGL)),
    )
  )
}

// CSS geometry, SVG paths and controls always use the original viewport.
// Bound supersampling on large screens and avoid downsampling tiny maps needlessly.
export function mapRatio(
  width: number,
  height: number,
  dpr: number,
  lowPower: boolean,
  preview = false,
) {
  const pixels = Math.max(1, width * height)
  if (preview) return Math.max(0.55, Math.min(1, Math.sqrt(300_000 / pixels)))
  if (lowPower) return 1
  const preferred = Math.min(1.8, Math.max(1.5, dpr))
  return Math.max(1, Math.min(preferred, Math.sqrt(4_000_000 / pixels)))
}
