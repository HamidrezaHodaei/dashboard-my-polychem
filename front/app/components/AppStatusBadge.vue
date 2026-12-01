<script setup lang="ts">
type Tone = 'gain' | 'pending' | 'debt' | 'neutral'
withDefaults(defineProps<{ label: string; tone?: Tone }>(), { tone: 'neutral' })
const toneClass: Record<Tone, string> = {
  gain: 'bg-gain-50 text-gain-700',
  pending: 'bg-pending-50 text-pending-600',
  debt: 'bg-debt-50 text-debt-600',
  neutral: 'bg-paper-100 text-ink-700/70',
}
</script>

<template>
  <span class="rounded-lg px-2.5 py-1 text-xs font-medium border-2 border-[color-mix(in_oklab,var(--card)_84%,var(--foreground))] shadow-[0_1px_3px_color-mix(in_oklab,var(--foreground)_16%,transparent)]" :class="toneClass[tone]">{{ label }}</span>
</template>
