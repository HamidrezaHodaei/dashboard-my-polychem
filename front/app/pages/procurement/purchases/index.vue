<template>
  <ContainerWrapper class="space-y-6 py-6 md:py-8">
    <AccessPageHeader
      title="گزارشات خرید"
      description="کارتابل تدارکات، تایید مدیر، همهٔ درخواست‌ها، گزارش مدیریتی و تنظیمات در همین صفحه."
      section="تدارکات و لجستیک"
    />

    <PurchasesReminders v-if="p.procure || p.settings" base="/procurement/purchases/flow" />

    <!-- sub-tabs on the right (a scrollable row on phones); the content changes in place -->
    <div class="flex flex-col gap-4 lg:flex-row lg:items-start" dir="rtl">
      <div class="flex gap-2 overflow-x-auto pb-1 lg:sticky lg:top-20 lg:w-48 lg:shrink-0 lg:flex-col lg:overflow-visible lg:border-l lg:pb-0 lg:pl-3" role="tablist" aria-label="بخش‌های گزارشات خرید">
        <button
          v-for="t in tabs"
          :key="t.value"
          type="button"
          role="tab"
          :aria-selected="tab === t.value"
          class="shrink-0 whitespace-nowrap rounded-lg border px-4 py-2 text-right text-sm transition-colors hover:bg-muted"
          :class="tab === t.value && 'border-primary bg-primary/10 font-semibold'"
          @click="setTab(t.value)"
        >{{ t.label }}</button>
      </div>

      <div class="min-w-0 flex-1" role="tabpanel">
        <PurchasesFlowList v-if="tab === 'cartable'" key="cartable" base="/procurement/purchases/flow" queue="open" />
        <PurchasesFlowList v-else-if="tab === 'manager'" key="manager" base="/procurement/purchases/flow" queue="manager" />
        <PurchasesFlowList v-else-if="tab === 'all'" key="all" base="/procurement/purchases/flow" sync-query />
        <!-- the two former management reports, merged -->
        <div v-else-if="tab === 'report'" key="report" class="space-y-8">
          <section class="space-y-4">
            <h2 class="text-lg font-semibold">وضعیت درخواست‌ها و زمان‌بندی تامین</h2>
            <PurchasesFlowReport part="report" />
          </section>
          <PurchasesLegacyReport v-if="p.read" mode="management" />
        </div>
        <PurchasesLegacyReport v-else-if="tab === 'history'" key="history" mode="legacy" />
        <PurchasesFlowReport v-else key="settings" part="settings" />
      </div>
    </div>
  </ContainerWrapper>
</template>

<script setup lang="ts">
const store = usePurchaseFlowStore()
const route = useRoute()
const router = useRouter()
await store.loadMeta()
const p = store.meta!.my_permissions
const tabs = [
  ...(p.procure || p.read ? [{ value: 'cartable', label: 'کارتابل تدارکات' }] : []),
  ...(p.manager ? [{ value: 'manager', label: 'تایید مدیر' }] : []),
  ...(p.procure || p.read || p.manager ? [{ value: 'all', label: 'همهٔ درخواست‌ها' }] : []),
  { value: 'report', label: 'گزارش مدیریتی' },
  ...(p.settings ? [{ value: 'settings', label: 'تنظیمات' }] : []),
  ...(p.read ? [{ value: 'history', label: 'سوابق قبلی و خرید مستقیم' }] : []),
]
// the tab lives in the URL (?tab=) so it survives refresh, can be linked, and dashboard drill-downs can switch it
const fromRoute = () => (tabs.some(t => t.value === route.query.tab) ? String(route.query.tab) : tabs[0]!.value)
const tab = ref(fromRoute())
watch(() => route.query.tab, () => { if (route.path === '/procurement/purchases') tab.value = fromRoute() })
const setTab = (v: string) => { tab.value = v; router.replace({ query: { ...route.query, tab: v } }) }
</script>
