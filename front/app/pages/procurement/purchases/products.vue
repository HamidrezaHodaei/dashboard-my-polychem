<template>
  <div />
</template>

<script setup lang="ts">
// «مدیریت کالا» moved to the warehouse; old links and bookmarks keep working
definePageMeta({ middleware: () => navigateTo('/inventory/products', { replace: true }) })
</script>
