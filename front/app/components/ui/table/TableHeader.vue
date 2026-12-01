<script setup lang="ts">
import type { HTMLAttributes } from 'vue'
import { cn } from '@/utils/lib/utils'

const props = defineProps<{
  class?: HTMLAttributes['class']
}>()
</script>

<template>
  <thead
    data-slot="table-header"
    :class="cn('bg-muted/60 [&_tr]:border-b [&_tr]:border-border', props.class)"
  >
    <slot />
  </thead>
</template>
