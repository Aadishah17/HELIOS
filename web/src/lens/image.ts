export type ImageSize = { width: number; height: number }
export type LocalImage = ImageSize & { url: string; synthetic: boolean }
const limit = 12 * 1024 * 1024
const invalid = 'Choose a valid still JPEG, PNG or WebP image.'
function ensure(ok: boolean): asserts ok {
  if (!ok) throw new Error(invalid)
}
function checked(width: number, height: number) {
  if (width < 1 || height < 1 || width > 8192 || height > 8192 || width * height > 16000000)
    throw new Error('Choose a photo up to 16 megapixels and 8192 pixels per side.')
  return { width, height }
}

// Check encoded bounds before a browser decoder allocates the full bitmap.
export function dimensions(bytes: Uint8Array, mime: string): ImageSize {
  const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength)
  const tag = (i: number) => String.fromCharCode(...bytes.subarray(i, i + 4))
  const size = bytes.length
  if (size > limit) throw new Error('Keep the image below 12 MiB.')
  ensure(size >= 24)
  if (mime === 'image/png') {
    ensure(
      view.getUint32(0) === 0x89504e47 &&
        view.getUint32(4) === 0x0d0a1a0a &&
        view.getUint32(8) === 13 &&
        tag(12) === 'IHDR',
    )
    const bounds = checked(view.getUint32(16), view.getUint32(20))
    for (let i = 33; i + 12 <= size;) {
      const length = view.getUint32(i)
      ensure(length <= size - i - 12 && tag(i + 4) !== 'acTL')
      if (tag(i + 4) === 'IDAT') return bounds
      i += length + 12
    }
  }
  if (mime === 'image/jpeg') {
    ensure(view.getUint16(0) === 0xffd8)
    for (let i = 2; i + 4 <= size;) {
      ensure(bytes[i] === 0xff)
      while (bytes[i] === 0xff) i++
      const marker = bytes[i++]
      ensure(i + 2 <= size && marker !== 0xda && marker !== 0xd9)
      const length = view.getUint16(i)
      ensure(length >= 2 && length <= size - i)
      if (marker === 0xc0 || marker === 0xc1 || marker === 0xc2) {
        ensure(length >= 8)
        return checked(view.getUint16(i + 5), view.getUint16(i + 3))
      }
      i += length
    }
  }
  if (mime === 'image/webp') {
    ensure(tag(0) === 'RIFF' && tag(8) === 'WEBP' && view.getUint32(4, true) === size - 8)
    let canvas: ImageSize | undefined
    let frame: ImageSize | undefined
    for (let i = 12; i + 8 <= size;) {
      const chunk = tag(i),
        length = view.getUint32(i + 4, true),
        p = i + 8
      ensure(length <= size - p && chunk !== 'ANIM' && chunk !== 'ANMF')
      if (chunk === 'VP8X') {
        ensure(!canvas && length === 10 && (bytes[p]! & 2) === 0)
        const n = (j: number) => view.getUint16(j, true) + (bytes[j + 2]! << 16) + 1
        canvas = checked(n(p + 4), n(p + 7))
      }
      if (chunk === 'VP8 ') {
        ensure(!frame && length >= 10 && bytes[p + 3] === 0x9d && view.getUint16(p + 4) === 0x012a)
        frame = checked(view.getUint16(p + 6, true) & 0x3fff, view.getUint16(p + 8, true) & 0x3fff)
      }
      if (chunk === 'VP8L') {
        ensure(!frame && length >= 5 && bytes[p] === 0x2f)
        const packed = view.getUint32(p + 1, true)
        frame = checked((packed & 0x3fff) + 1, ((packed >>> 14) & 0x3fff) + 1)
      }
      i = p + length + (length & 1)
    }
    ensure(
      Boolean(frame) &&
        (!canvas || (canvas.width === frame?.width && canvas.height === frame.height)),
    )
    return frame!
  }
  throw new Error(invalid)
}

export async function decodeLocal(file: File): Promise<LocalImage> {
  if (file.size > limit) throw new Error('Keep the image below 12 MiB.')
  const bounds = dimensions(new Uint8Array(await file.arrayBuffer()), file.type)
  const url = URL.createObjectURL(file)
  try {
    const img = new Image()
    img.src = url
    await img.decode()
    const { width, height } = checked(img.naturalWidth, img.naturalHeight)
    // Browser EXIF orientation can transpose dimensions. Capture time is never read.
    ensure(
      (width === bounds.width && height === bounds.height) ||
        (height === bounds.width && width === bounds.height),
    )
    return { url, width, height, synthetic: false }
  } catch {
    URL.revokeObjectURL(url)
    throw new Error(invalid)
  }
}
