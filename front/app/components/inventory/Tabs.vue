<!-- <InventoryTabs /> : sub-tabs of the warehouse section (purchase requests / product management). -->
<template>
  <nav v-if="tabs.length > 1" class="flex flex-wrap gap-2" dir="rtl" aria-label="بخش‌های انبار">
    <NuxtLink
      v-for="t in tabs" :key="t.to" :to="t.to"
      class="rounded-full border px-4 py-1.5 text-sm transition-colors hover:bg-muted"
      :class="route.path === t.to && 'border-primary bg-primary/10 font-semibold'"
      :aria-current="route.path === t.to ? 'page' : undefined"
    >{{ t.label }}</NuxtLink>
  </nav>
</template>

<script setup lang="ts">
const route = useRoute()
const auth = useAuthStore()
const tabs = computed(() => [
  ...(auth.navigationKeys.has('purchase_warehouse') ? [{ to: '/inventory', label: 'درخواست‌های خرید' }] : []),
  ...(auth.hasPermission('procurement.purchase.manage_catalog') ? [{ to: '/inventory/products', label: 'مدیریت کالا' }] : []),
])
</script>
