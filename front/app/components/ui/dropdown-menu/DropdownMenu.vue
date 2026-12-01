<script setup lang="ts">
import type { DropdownMenuRootEmits, DropdownMenuRootProps } from 'reka-ui'
import { DropdownMenuRoot, useForwardPropsEmits } from 'reka-ui'

// reka-ui stamps the ROOT's `dir` (default ltr) onto the menu content, which overrode the RTL set on the content
// itself: that is why the items were not right-aligned. The panel is RTL, so the root defaults to rtl.
const props = withDefaults(defineProps<DropdownMenuRootProps>(), { dir: 'rtl' })
const emits = defineEmits<DropdownMenuRootEmits>()

const forwarded = useForwardPropsEmits(props, emits)
</script>

<template>
  <DropdownMenuRoot
    v-slot="slotProps"
    data-slot="dropdown-menu"
    v-bind="forwarded"
  >
    <slot v-bind="slotProps" />
  </DropdownMenuRoot>
</template>
