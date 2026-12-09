<script setup lang="ts">
// LiquidGlassBottomNavBar -- ported from the reference component (Vue 3 + TS) into the portal.
// What differs from the reference, on purpose:
//   * the width follows the screen (`fitWidth`) so five tabs fit a 320px phone, and the glass maps are rebuilt for it
//   * pointer events instead of mouse + touch pairs, plus pointercancel handling
//   * the click targets are real <button>s (keyboard / screen reader), the bar is a <nav>
//   * browsers without SVG backdrop-filter (Safari, every iOS browser, Firefox) get a blur+saturate fallback
//   * colours come from CSS variables (dark smoked glass keeps white labels legible over white cards)
//   * the reference's Tailwind `bg-[var(--glass-rgb)]/[var(--glass-bg-alpha)]` classes are plain CSS here
import { ref, computed, onMounted, onUnmounted, watch } from 'vue'
import Filter from './Filter.vue'
import { supportsSvgBackdropFilter } from '~/utils/liquidGlass'

// Types
interface NavItem {
  id: string
  label: string
  icon?: string // static SVG markup (never user input)
}

// Props
const props = withDefaults(defineProps<{
  modelValue: string
  items: NavItem[]
  size?: 'small' | 'medium' | 'large' | 'XL'
  disabled?: boolean
  // Glass customization props
  specularOpacity?: number
  specularSaturation?: number
  blur?: number
  baseRefraction?: number
  color?: string
  alwaysShowGlass?: boolean
  /** maximum total width in px (the bar shrinks its items to fit) */
  fitWidth?: number
}>(), {
  modelValue: '',
  size: 'medium',
  disabled: false,
  specularOpacity: 0.4,
  specularSaturation: 10,
  blur: 0,
  baseRefraction: -0.4,
  color: '#FFCD05',
  alwaysShowGlass: false,
  fitWidth: 0,
})

// Emits
const emit = defineEmits<{
  'update:modelValue': [value: string]
}>()

// Size presets
const sizePresets = {
  small: {
    height: 42,
    itemWidth: 60,
    thumbHeight: 38,
    bezelWidth: 6,
    bazelWidthBg: 15,
    glassThickness: 100,
    fontSize: '0.5rem',
    iconSize: 16,
    thumbScale: 1.4,
    thumbScaleY: 1.2,
  },
  medium: {
    height: 54,
    itemWidth: 80,
    thumbHeight: 50,
    bezelWidth: 8,
    bazelWidthBg: 30,
    glassThickness: 110,
    fontSize: '0.625rem', // 10px: the reference's 0.57rem is too small for Persian labels
    iconSize: 20,
    thumbScale: 1.3,
    thumbScaleY: 1.1,
  },
  large: {
    height: 67,
    itemWidth: 100,
    thumbHeight: 62,
    bezelWidth: 13,
    bazelWidthBg: 30,
    glassThickness: 120,
    fontSize: '0.675rem',
    iconSize: 24,
    thumbScale: 1.3,
    thumbScaleY: 1.1,
  },
  XL: {
    height: 80,
    itemWidth: 120,
    thumbHeight: 72,
    bezelWidth: 15,
    bazelWidthBg: 30,
    glassThickness: 160,
    fontSize: '0.8rem',
    iconSize: 28,
    thumbScale: 1.3,
    thumbScaleY: 1.25,
  },
}

// Computed dimensions
const dimensions = computed(() => sizePresets[props.size])
const sliderHeight = computed(() => dimensions.value.height)
const itemWidth = computed(() => {
  const base = dimensions.value.itemWidth
  if (props.fitWidth > 0 && props.items.length > 0) {
    return Math.max(44, Math.min(base, Math.floor(props.fitWidth / props.items.length)))
  }
  return base
})
const sliderWidth = computed(() => itemWidth.value * props.items.length)
const thumbWidth = computed(() => itemWidth.value - 4) // Slightly smaller than item
const thumbHeight = computed(() => dimensions.value.thumbHeight)
const thumbRadius = computed(() => thumbHeight.value / 2)
const bezelWidth = computed(() => dimensions.value.bezelWidth)
const bazelWidthBg = computed(() => dimensions.value.bazelWidthBg)
const glassThickness = computed(() => dimensions.value.glassThickness)

// Generate unique filter ID
const filterId = `liquid-glass-navbar-${Math.random().toString(36).slice(2, 11)}`
const bgFilterId = `liquid-glass-navbar-bg-${Math.random().toString(36).slice(2, 11)}`

// Real SVG-filter glass only where the browser can render it
const useSvgGlass = supportsSvgBackdropFilter()

// Constants for animation
const THUMB_REST_SCALE = 1
const THUMB_ACTIVE_SCALE = computed(() => dimensions.value.thumbScale)
const THUMB_ACTIVE_SCALE_Y = computed(() => dimensions.value.thumbScaleY)

const reducedMotion = typeof window !== 'undefined' && !!window.matchMedia?.('(prefers-reduced-motion: reduce)').matches

// Internal state
const internalValue = ref(props.modelValue)
const selectedIndex = computed(() => props.items.findIndex(item => item.id === internalValue.value))
const pointerDown = ref(0)
const initialPointerX = ref(0)
const initialThumbX = ref(0) // Thumb position at start of drag
const currentThumbX = ref(0) // Current visual position (px)
const isMounted = ref(false)

onMounted(() => {
  isMounted.value = true
})

function restX(index: number) {
  const centerOffset = (itemWidth.value - thumbWidth.value) / 2
  return (index === -1 ? 0 : index) * itemWidth.value + centerOffset
}

function targetThumbX(index: number) {
  currentThumbX.value = restX(index)
}

// Initialize position
watch(() => props.modelValue, (newVal) => {
  internalValue.value = newVal
  const index = props.items.findIndex(item => item.id === newVal)
  // Only snap on initial load. Subsequent updates should animate via selectedIndex watch.
  if (index !== -1 && pointerDown.value === 0 && !isMounted.value) {
    targetThumbX(index)
  }
}, { immediate: true })

// The bar was re-fitted to another screen width: put the thumb back on its item
watch(itemWidth, () => {
  cancelAnimationFrame(animationFrame)
  wobbleScaleX.value = 1
  wobbleScaleY.value = 1
  targetThumbX(selectedIndex.value)
})

// Physics Loop
const isAnimating = ref(false)
let animationFrame = 0

// Glass visibility with fast fadeout (280ms max)
const glassVisible = ref(false)
let hideGlassTimeout: ReturnType<typeof setTimeout> | null = null

function flashGlass() {
  if (hideGlassTimeout) clearTimeout(hideGlassTimeout)
  glassVisible.value = true
  hideGlassTimeout = setTimeout(() => {
    glassVisible.value = false
  }, 280)
}

// Wobble state
const wobbleScaleX = ref(1)
const wobbleScaleY = ref(1)

function lerp(start: number, end: number, t: number) {
  return start * (1 - t) + end * t
}

function updatePhysics() {
  if (pointerDown.value > 0) {
    // Reset wobble when dragging manually
    wobbleScaleX.value = lerp(wobbleScaleX.value, 1, 0.2)
    wobbleScaleY.value = lerp(wobbleScaleY.value, 1, 0.2)
    return
  }

  const dest = restX(selectedIndex.value)

  if (reducedMotion) {
    currentThumbX.value = dest
    wobbleScaleX.value = 1
    wobbleScaleY.value = 1
    isAnimating.value = false
    return
  }

  // Spring-ish lerp for position
  const diff = dest - currentThumbX.value
  const newVelocity = diff * 0.5

  // Update position
  currentThumbX.value += newVelocity

  // Calculate Wobble (Squash & Stretch): higher velocity = more stretch in X, squash in Y
  const speed = Math.abs(newVelocity)
  const stretchFactor = 1 + Math.min(speed * 0.02, 0.5)
  const squashFactor = 1 / stretchFactor // Preserve area/volume roughly

  // Lerp wobble scales towards target (reacts fast to speed, settles dampened -> "jelly")
  wobbleScaleX.value = lerp(wobbleScaleX.value, stretchFactor, 0.2)
  wobbleScaleY.value = lerp(wobbleScaleY.value, squashFactor, 0.2)

  const isSettled = Math.abs(diff) < 0.1 && Math.abs(wobbleScaleX.value - 1) < 0.01

  if (isSettled) {
    currentThumbX.value = dest
    wobbleScaleX.value = 1
    wobbleScaleY.value = 1
    isAnimating.value = false
    return
  }

  animationFrame = requestAnimationFrame(updatePhysics)
}

watch(selectedIndex, () => {
  if (pointerDown.value === 0) {
    isAnimating.value = true
    cancelAnimationFrame(animationFrame)
    updatePhysics()
  }
})

// A change that did not come from touching the bar (browser back, a link inside a page): show the glass for a moment
watch(() => props.modelValue, (v) => {
  if (isMounted.value && v !== lastEmitted) flashGlass()
})
let lastEmitted = ''

// Visual Computed Props
// Glass effect is controlled by glassVisible (fast fadeout) not isAnimating
// If alwaysShowGlass is true, glass is always visible
const isActive = computed(() => props.alwaysShowGlass || pointerDown.value > 0.5 || glassVisible.value)

// Scale Effect (Base Scale * Wobble)
const thumbScale = computed(() => {
  const base = THUMB_REST_SCALE + (THUMB_ACTIVE_SCALE.value - THUMB_REST_SCALE) * (isActive.value ? 1 : 0)
  return base * wobbleScaleX.value
})

const thumbScaleY = computed(() => {
  const base = THUMB_REST_SCALE + (THUMB_ACTIVE_SCALE_Y.value - THUMB_REST_SCALE) * (isActive.value ? 1 : 0)
  return base * wobbleScaleY.value
})

// Distortion intensity of the filters (kept subtle: the labels must stay readable)
const scaleRatio = computed(() => 0.1)

function select(item: NavItem) {
  internalValue.value = item.id
  lastEmitted = item.id
  emit('update:modelValue', item.id)
}

// Event handlers
const handlePointerDown = (e: PointerEvent) => {
  if (props.disabled) return

  pointerDown.value = 1
  initialPointerX.value = e.clientX
  initialThumbX.value = currentThumbX.value

  // Show glass immediately, cancel any pending hide
  if (hideGlassTimeout) clearTimeout(hideGlassTimeout)
  glassVisible.value = true

  isAnimating.value = false
  cancelAnimationFrame(animationFrame)

  // Window listeners for drag/up
  window.addEventListener('pointermove', handlePointerMove)
  window.addEventListener('pointerup', handlePointerUp)
  window.addEventListener('pointercancel', handlePointerUp)
}

const handlePointerMove = (e: PointerEvent) => {
  if (pointerDown.value === 0) return

  const delta = e.clientX - initialPointerX.value
  let newPos = initialThumbX.value + delta

  // Constrain with elasticity
  const maxPos = sliderWidth.value - thumbWidth.value - (itemWidth.value - thumbWidth.value) / 2
  const minPos = (itemWidth.value - thumbWidth.value) / 2

  // Damping at edges
  if (newPos < minPos) {
    const overflow = minPos - newPos
    newPos = minPos - (overflow / 3) // 1/3 damping
  }
  if (newPos > maxPos) {
    const overflow = newPos - maxPos
    newPos = maxPos + (overflow / 3)
  }

  // Manual drag velocity adds wobble during the drag
  const speed = Math.abs(newPos - currentThumbX.value)
  const stretchFactor = 1 + Math.min(speed * 0.05, 0.4)
  const squashFactor = 1 / stretchFactor

  wobbleScaleX.value = lerp(wobbleScaleX.value, stretchFactor, 0.2)
  wobbleScaleY.value = lerp(wobbleScaleY.value, squashFactor, 0.2)

  currentThumbX.value = newPos
}

const handlePointerUp = () => {
  pointerDown.value = 0

  // Cleanup listeners
  window.removeEventListener('pointermove', handlePointerMove)
  window.removeEventListener('pointerup', handlePointerUp)
  window.removeEventListener('pointercancel', handlePointerUp)

  // Determine selection
  const thumbCenter = currentThumbX.value + thumbWidth.value / 2
  let index = Math.floor(thumbCenter / itemWidth.value)
  index = Math.max(0, Math.min(index, props.items.length - 1))

  const newItem = props.items[index]
  if (newItem && newItem.id !== internalValue.value) {
    select(newItem)
  }
  // Even if the value didn't change, the thumb has to snap back
  isAnimating.value = true
  cancelAnimationFrame(animationFrame)
  updatePhysics()

  // Hide glass quickly (280ms) regardless of animation state
  if (hideGlassTimeout) clearTimeout(hideGlassTimeout)
  hideGlassTimeout = setTimeout(() => {
    glassVisible.value = false
  }, 280)
}

const handleItemClick = (item: NavItem) => {
  if (props.disabled) return
  // An item that is not selected (so not covered by the thumb) is switched to directly.
  if (internalValue.value !== item.id) {
    select(item)
    flashGlass()
  }
}

onUnmounted(() => {
  cancelAnimationFrame(animationFrame)
  if (hideGlassTimeout) clearTimeout(hideGlassTimeout)
  window.removeEventListener('pointermove', handlePointerMove)
  window.removeEventListener('pointerup', handlePointerUp)
  window.removeEventListener('pointercancel', handlePointerUp)
})
</script>

<template>
  <nav
    dir="ltr"
    class="lgnav"
    :class="{ 'lgnav--disabled': disabled }"
    :style="{
      transform: isActive ? 'scale(1.05)' : 'scale(1)',
      transition: 'transform 0.1s ease-out',
    }"
    aria-label="ناوبری اصلی"
  >
    <div
      class="relative"
      :style="{
        width: `${sliderWidth}px`,
        height: `${sliderHeight}px`,
        borderRadius: `${sliderHeight / 2}px`,
      }"
    >
      <!-- Background Filter -->
      <Filter
        v-if="useSvgGlass"
        :id="bgFilterId"
        :width="sliderWidth"
        :height="sliderHeight"
        :radius="sliderHeight / 2"
        :bezel-width="bazelWidthBg"
        :glass-thickness="190"
        :refractive-index="1.3"
        bezel-type="convex_squircle"
        shape="pill"
        :blur="2"
        :scale-ratio="0.4"
        :specular-opacity="1"
        :specular-saturation="19"
      />

      <!-- Glass Background -->
      <div
        class="lgnav__bg"
        :class="{ 'lgnav__glass-fallback': !useSvgGlass }"
        :style="{
          borderRadius: `${sliderHeight / 2}px`,
          backdropFilter: useSvgGlass ? `url(#${bgFilterId})` : undefined,
        }"
      ></div>

      <!-- Click Targets (Z-Index 30: Below Thumb but above background) -->
      <div class="absolute inset-0 flex z-30">
        <button
          v-for="item in items"
          :key="item.id"
          type="button"
          class="lgnav__target"
          :style="{ width: `${itemWidth}px` }"
          :aria-label="item.label"
          :aria-current="internalValue === item.id ? 'page' : undefined"
          :disabled="disabled"
          @pointerdown="handleItemClick(item)"
          @click="handleItemClick(item)"
        ></button>
      </div>

      <!-- The Glass Thumb (Z-Index 40: Above Click Targets, Below Text at rest) -->
      <div
        class="lgnav__thumb"
        :style="{
          height: `${thumbHeight}px`,
          width: `${thumbWidth}px`,
          transform: `translateX(${currentThumbX}px) translateY(-50%) scale(${thumbScale}) scaleY(${thumbScaleY})`,
          top: `${sliderHeight / 2}px`,
          left: 0,
        }"
        @pointerdown="handlePointerDown"
      >
        <div class="relative w-full h-full">
          <Filter
            v-if="useSvgGlass"
            :id="filterId"
            :width="thumbWidth"
            :height="thumbHeight"
            :radius="thumbRadius"
            :bezel-width="bezelWidth"
            :glass-thickness="glassThickness"
            :refractive-index="1.5"
            bezel-type="convex_circle"
            shape="pill"
            :blur="blur"
            :scale-ratio="scaleRatio"
            :specular-opacity="specularOpacity"
            :specular-saturation="specularSaturation"
          />

          <!-- Thumb Body -->
          <div
            class="lgnav__thumb-body"
            :class="{
              'lgnav__thumb-body--rest': !isActive,
              'lgnav__glass-fallback': !useSvgGlass && isActive,
            }"
            :style="{
              borderRadius: `${thumbRadius}px`,
              backdropFilter: useSvgGlass ? `url(#${filterId})` : undefined,
            }"
          ></div>
        </div>
      </div>

      <!-- Items Layer (Dynamic Z-Index) -->
      <!-- At Rest: z-50 (above the thumb, which is a light tint) -->
      <!-- Dragging: z-20 (below the thumb) so the glass thumb distorts the labels -->
      <div
        class="absolute inset-0 flex items-center justify-between pointer-events-none"
        :class="isActive ? 'z-20' : 'z-50'"
      >
        <div
          v-for="item in items"
          :key="item.id"
          class="lgnav__item"
          :style="{
            width: `${itemWidth}px`,
            opacity: internalValue === item.id ? 1 : 0.78,
            transform: internalValue === item.id ? 'scale(1.05)' : 'scale(1)',
          }"
        >
          <div
            v-if="item.icon"
            class="lgnav__icon"
            :style="{
              color: internalValue === item.id ? color : 'white',
              width: `${dimensions.iconSize}px`,
              height: `${dimensions.iconSize}px`,
            }"
            v-html="item.icon"
          ></div>
          <span
            class="lgnav__label"
            :style="{ fontSize: dimensions.fontSize, color: internalValue === item.id ? color : 'white' }"
          >{{ item.label }}</span>
        </div>
      </div>
    </div>
  </nav>
</template>

<style scoped>
.lgnav {
  --glass-rgb: 20 20 22;
  --glass-bg-alpha: 0.66;
  --glass-thumb-rgb: 255 255 255;
  --glass-thumb-alpha: 0.16;
  display: inline-block;
  user-select: none;
  -webkit-user-select: none;
  touch-action: none;
  -webkit-tap-highlight-color: transparent;
}
.lgnav--disabled { opacity: 0.5; cursor: not-allowed; }

.lgnav__bg {
  position: absolute;
  inset: 0;
  background-color: rgb(var(--glass-rgb) / var(--glass-bg-alpha));
  box-shadow: 0 4px 20px rgba(0, 0, 0, 0.18), inset 0 0 0 1px rgba(255, 255, 255, 0.12);
}

/* Safari / iOS / Firefox: no SVG backdrop filters -> frosted glass instead of refraction */
.lgnav__glass-fallback {
  -webkit-backdrop-filter: blur(18px) saturate(1.7);
  backdrop-filter: blur(18px) saturate(1.7);
}

.lgnav__target {
  height: 100%;
  background: transparent;
  border: 0;
  padding: 0;
  cursor: pointer;
  min-height: 0;
}
.lgnav__target:focus-visible { outline: 2px solid #FFCD05; outline-offset: -4px; border-radius: 9999px; }

.lgnav__thumb {
  position: absolute;
  z-index: 40;
  cursor: pointer;
  pointer-events: auto;
  transition: transform 0.1s ease-out;
  will-change: transform;
}
.lgnav__thumb-body {
  position: absolute;
  inset: 0;
  transition: background-color 0.1s ease, box-shadow 0.1s ease;
}
.lgnav__thumb-body--rest {
  background-color: rgb(var(--glass-thumb-rgb) / var(--glass-thumb-alpha));
  box-shadow: inset 0 0 0 1px rgba(255, 255, 255, 0.2), inset 0 1px 0 rgba(255, 255, 255, 0.28);
}

.lgnav__item {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  height: 100%;
  transition: opacity 0.1s, transform 0.1s;
}
.lgnav__icon { margin-bottom: 4px; transition: color 0.1s; }
.lgnav__icon :deep(svg) { display: block; width: 100%; height: 100%; }
.lgnav__label {
  font-weight: 500;
  line-height: 1;
  text-align: center;
  max-width: 100%;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  transition: color 0.1s;
  text-shadow: 0 1px 2px rgba(0, 0, 0, 0.35);
}
</style>
