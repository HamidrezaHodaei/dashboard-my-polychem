<script setup lang="ts">
// SVG filter used by LiquidGlassBottomNavBar through `backdrop-filter: url(#id)`.
// It renders no visible pixels itself, only the <filter> definition (see utils/liquidGlass.ts for the maths).
import { computed } from 'vue'
import { buildGlassMaps, type BezelType } from '~/utils/liquidGlass'

const props = withDefaults(defineProps<{
  id: string
  width: number
  height: number
  radius: number
  bezelWidth: number
  glassThickness: number
  refractiveIndex?: number
  bezelType?: BezelType
  shape?: 'pill' | 'rect'
  blur?: number
  scaleRatio?: number
  specularOpacity?: number
  specularSaturation?: number
}>(), {
  refractiveIndex: 1.5,
  bezelType: 'convex_circle',
  shape: 'pill',
  blur: 0,
  scaleRatio: 0.2,
  specularOpacity: 0.5,
  specularSaturation: 6,
})

// The maps are rebuilt whenever a size changes (the nav bar re-fits itself to the screen width).
const maps = computed(() => buildGlassMaps({
  width: props.width,
  height: props.height,
  radius: props.shape === 'pill' ? props.height / 2 : props.radius,
  bezelWidth: props.bezelWidth,
  glassThickness: props.glassThickness,
  refractiveIndex: props.refractiveIndex,
  bezelType: props.bezelType,
  scaleRatio: props.scaleRatio,
  pixelRatio: typeof window !== 'undefined' ? window.devicePixelRatio : 1,
}))

// feGaussianBlur with 0 is not portable, so it is left out when there is nothing to blur
const refractionInput = computed(() => (props.blur > 0 ? 'blurred' : 'SourceGraphic'))
</script>

<template>
  <svg
    width="0"
    height="0"
    aria-hidden="true"
    focusable="false"
    style="position: absolute; pointer-events: none"
  >
    <defs>
      <filter
        :id="id"
        filterUnits="userSpaceOnUse"
        primitiveUnits="userSpaceOnUse"
        x="0"
        y="0"
        :width="width"
        :height="height"
        color-interpolation-filters="sRGB"
      >
        <feGaussianBlur v-if="blur > 0" in="SourceGraphic" :stdDeviation="blur" result="blurred" />

        <feImage :href="maps.displacementUrl" x="0" y="0" :width="width" :height="height" preserveAspectRatio="none" result="displacementMap" />
        <feDisplacementMap
          :in="refractionInput"
          in2="displacementMap"
          :scale="maps.scale"
          xChannelSelector="R"
          yChannelSelector="G"
          result="displaced"
        />

        <!-- saturate the refracted backdrop where the highlight is -->
        <feColorMatrix in="displaced" type="saturate" :values="String(specularSaturation)" result="displacedSaturated" />
        <feImage :href="maps.specularUrl" x="0" y="0" :width="width" :height="height" preserveAspectRatio="none" result="specularLayer" />
        <feComposite in="displacedSaturated" in2="specularLayer" operator="in" result="specularSaturated" />
        <feComponentTransfer in="specularLayer" result="specularFaded">
          <feFuncA type="linear" :slope="specularOpacity" />
        </feComponentTransfer>
        <feBlend in="specularSaturated" in2="displaced" mode="normal" result="withSaturation" />
        <feBlend in="specularFaded" in2="withSaturation" mode="normal" />
      </filter>
    </defs>
  </svg>
</template>
