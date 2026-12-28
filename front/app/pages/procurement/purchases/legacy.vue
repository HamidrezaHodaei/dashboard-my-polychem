<template>
  <div />
</template>

<script setup lang="ts">
definePageMeta({ middleware: () => navigateTo('/procurement/purchases?tab=history', { replace: true }) })
</script>
