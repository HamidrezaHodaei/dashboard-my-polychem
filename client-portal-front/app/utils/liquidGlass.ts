// Pure helpers behind the Liquid Glass effect (used by components/mobile/Filter.vue).
//
// The effect is the same technique as the reference component: an SVG filter that is applied through
// `backdrop-filter: url(#id)`. The filter needs two images:
//   * a displacement map  -> R/G channels hold the direction + strength of the refraction (Snell's law applied to
//                            the bezel profile of a convex piece of glass)
//   * a specular map      -> white rim highlight, strongest where the surface faces the light
// Both are drawn with a canvas and handed to the filter as data URLs. Nothing here touches the DOM except the
// canvas, so the functions can also be unit-tested outside of Vue.

export type BezelType = 'convex_circle' | 'convex_squircle'

export interface GlassMapOptions {
  width: number
  height: number
  /** corner radius of the (rounded-rect / pill) shape, px */
  radius: number
  /** width of the curved edge of the glass, px */
  bezelWidth: number
  /** virtual thickness of the glass, px (bigger = stronger bending) */
  glassThickness: number
  refractiveIndex: number
  bezelType: BezelType
  /** fraction of the maximum refraction that is really applied (see `scale` in the result) */
  scaleRatio: number
  /** canvas resolution multiplier (1 = CSS pixels) */
  pixelRatio?: number
}

export interface GlassMaps {
  displacementUrl: string
  specularUrl: string
  /** value for feDisplacementMap@scale */
  scale: number
}

const profiles: Record<BezelType, (t: number) => number> = {
  // quarter circle
  convex_circle: t => Math.sqrt(Math.max(0, 1 - (1 - t) ** 2)),
  // "squircle" (Apple-like, flatter top and a steeper rim)
  convex_squircle: t => Math.pow(Math.max(0, 1 - (1 - t) ** 4), 0.25),
}

/** Lateral shift (px) of a vertical ray after crossing the glass, for every position in the bezel (0 = rim, 1 = flat). */
function buildRefractionTable(opts: GlassMapOptions, samples = 128) {
  const h = profiles[opts.bezelType]
  const table = new Float32Array(samples)
  for (let i = 0; i < samples; i++) {
    const t = Math.min(0.999, Math.max(0.002, i / (samples - 1)))
    const e = 0.002
    const slope = (h(Math.min(1, t + e)) - h(Math.max(0, t - e))) / (Math.min(1, t + e) - Math.max(0, t - e))
    const theta1 = Math.atan(Math.max(0, slope)) // angle between the surface normal and the (vertical) ray
    const sin2 = Math.min(1, Math.sin(theta1) / opts.refractiveIndex) // Snell, air -> glass
    const theta2 = Math.asin(sin2)
    table[i] = opts.glassThickness * Math.tan(Math.max(0, theta1 - theta2))
  }
  return table
}

/** Signed distance helpers for a rounded rectangle centred in the canvas. Returns depth inside (px) and the outward normal. */
function roundedRectField(x: number, y: number, w: number, h: number, r: number) {
  const cx = w / 2
  const cy = h / 2
  const dx = x - cx
  const dy = y - cy
  const qx = Math.abs(dx) - (w / 2 - r)
  const qy = Math.abs(dy) - (h / 2 - r)
  const ox = Math.max(qx, 0)
  const oy = Math.max(qy, 0)
  const outside = Math.hypot(ox, oy)
  const sdf = outside + Math.min(Math.max(qx, qy), 0) - r // < 0 inside
  let nx: number
  let ny: number
  if (outside > 0) {
    nx = Math.sign(dx) * ox / outside
    ny = Math.sign(dy) * oy / outside
  }
  else if (qx > qy) {
    nx = Math.sign(dx) || 1
    ny = 0
  }
  else {
    nx = 0
    ny = Math.sign(dy) || 1
  }
  return { depth: -sdf, nx, ny }
}

export function buildGlassMaps(opts: GlassMapOptions): GlassMaps {
  const empty: GlassMaps = { displacementUrl: '', specularUrl: '', scale: 0 }
  if (typeof document === 'undefined') return empty

  const pr = Math.max(1, Math.min(2, opts.pixelRatio ?? 1))
  const W = Math.max(1, Math.round(opts.width * pr))
  const H = Math.max(1, Math.round(opts.height * pr))

  const dispCanvas = document.createElement('canvas')
  const specCanvas = document.createElement('canvas')
  dispCanvas.width = specCanvas.width = W
  dispCanvas.height = specCanvas.height = H
  const dctx = dispCanvas.getContext('2d')
  const sctx = specCanvas.getContext('2d')
  if (!dctx || !sctx) return empty

  const dispImg = dctx.createImageData(W, H)
  const specImg = sctx.createImageData(W, H)
  const table = buildRefractionTable(opts)
  let maxShift = 0
  for (let i = 0; i < table.length; i++) maxShift = Math.max(maxShift, table[i])
  maxShift = maxShift || 1

  const radius = Math.min(opts.radius, opts.width / 2, opts.height / 2)
  const bezel = Math.max(1, Math.min(opts.bezelWidth, Math.min(opts.width, opts.height) / 2))
  const rim = Math.min(bezel * 0.35, 2.2) // px, sharp highlight line
  // light comes from the top-left; rims facing it (and, weaker, the opposite ones) light up
  const lx = -Math.SQRT1_2
  const ly = -Math.SQRT1_2

  for (let py = 0; py < H; py++) {
    for (let px = 0; px < W; px++) {
      const x = (px + 0.5) / pr
      const y = (py + 0.5) / pr
      const { depth, nx, ny } = roundedRectField(x, y, opts.width, opts.height, radius)
      const o = (py * W + px) * 4

      // --- displacement (128 = no shift)
      let vx = 0
      let vy = 0
      if (depth > 0 && depth < bezel) {
        const t = depth / bezel
        const shift = table[Math.min(table.length - 1, Math.round(t * (table.length - 1)))] / maxShift
        // a ray at the rim is bent towards the centre of the glass -> sample the backdrop from the inside
        vx = -nx * shift
        vy = -ny * shift
      }
      dispImg.data[o] = Math.round(127.5 + vx * 127.5)
      dispImg.data[o + 1] = Math.round(127.5 + vy * 127.5)
      dispImg.data[o + 2] = 128
      dispImg.data[o + 3] = 255

      // --- specular rim
      if (depth > 0 && depth < bezel) {
        const facing = Math.abs(nx * lx + ny * ly)
        const sharp = Math.pow(Math.max(0, 1 - depth / rim), 1.6)
        const soft = 0.22 * Math.pow(1 - depth / bezel, 2)
        const a = Math.min(1, facing * (sharp + soft))
        specImg.data[o] = specImg.data[o + 1] = specImg.data[o + 2] = 255
        specImg.data[o + 3] = Math.round(a * 255)
      }
    }
  }
  dctx.putImageData(dispImg, 0, 0)
  sctx.putImageData(specImg, 0, 0)

  // feDisplacementMap moves a pixel by scale * (channel - 0.5) => the biggest shift is scale / 2
  const maxPx = Math.min(maxShift * opts.scaleRatio, bezel * 1.6)
  return {
    displacementUrl: dispCanvas.toDataURL('image/png'),
    specularUrl: specCanvas.toDataURL('image/png'),
    scale: maxPx * 2,
  }
}

let svgBackdropSupport: boolean | null = null

/**
 * `backdrop-filter: url(#svg-filter)` is only implemented by Chromium (Chrome, Edge, Samsung Internet, Android WebView).
 * Safari / every iOS browser / Firefox ignore it, so they get a plain blur + saturate glass instead.
 */
export function supportsSvgBackdropFilter(): boolean {
  if (svgBackdropSupport !== null) return svgBackdropSupport
  if (typeof navigator === 'undefined') return false
  const ua = navigator.userAgent || ''
  const brands = (navigator as any).userAgentData?.brands as Array<{ brand: string }> | undefined
  const iosEngine = /iPhone|iPad|iPod/.test(ua) // every browser on iOS is WebKit
  const chromium = !!brands?.some(b => /Chromium/i.test(b.brand)) || /Chrome\/\d+/.test(ua)
  svgBackdropSupport = !iosEngine && chromium && typeof CSS !== 'undefined' && CSS.supports('backdrop-filter', 'blur(1px)')
  return svgBackdropSupport
}
