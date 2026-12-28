<template>
  <div />
</template>

<script setup lang="ts">
// merged into the «گزارش مدیریتی» sub-tab of «گزارشات خرید»
definePageMeta({ middleware: () => navigateTo('/procurement/purchases?tab=report', { replace: true }) })
</script>
