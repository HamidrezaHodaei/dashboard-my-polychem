<script setup lang="ts">
// «مدیریت پرتال مشتریان» -- one screen, four sections; each section only for holders of its portal.* permission.
definePageMeta({ title: 'مدیریت پرتال مشتریان' })
const { api, can } = usePortalAdmin()

const sections = computed(() => [
  { id: 'customers', label: 'مشتریان و حساب‌ها', show: can('portal.customer.read') },
  { id: 'prices', label: 'قیمت‌ها', show: can('portal.price.read') },
  { id: 'orders', label: 'سفارش‌ها', show: can('portal.order.read') },
  { id: 'tickets', label: 'تیکت‌ها', show: can('portal.ticket.read') },
].filter(s => s.show))

const route = useRoute()
const active = ref(String(route.query.tab || ''))
watch(() => route.query.tab, (t) => { if (t) active.value = String(t) })
watchEffect(() => {
  if (!sections.value.some(s => s.id === active.value)) active.value = sections.value[0]?.id ?? ''
})
// keep the URL (and so the sidebar highlight) in step with the selected section, whichever way it was chosen
const router = useRouter()
watch(active, (id) => {
  if (id && String(route.query.tab || '') !== id) router.replace({ query: { ...route.query, tab: id } })
}, { immediate: true })

const stats = ref<Record<string, number>>({})
onMounted(async () => {
  if (can('portal.customer.read')) stats.value = await api.stats().catch(() => ({}))
})
</script>

<template>
  <ContainerWrapper class="space-y-6 py-6 md:py-8">
    <AccessPageHeader
      title="مدیریت پرتال مشتریان"
      description="حساب‌های کاربری، قیمت‌ها، سفارش‌ها و تیکت‌های پرتال portal.polychemmb.com از اینجا مدیریت می‌شود."
      section="پرتال مشتریان"
    />

    <div v-if="can('portal.customer.read')" class="grid gap-4 sm:grid-cols-2 xl:grid-cols-5">
      <AccessStat label="حساب‌های فعال" :value="stats.active_accounts ?? 0" icon="lucide:users" />
      <AccessStat label="شرکت‌های دارای پرتال" :value="stats.customers_with_account ?? 0" icon="lucide:building-2" />
      <AccessStat label="ورودهای امروز" :value="stats.logins_today ?? 0" icon="lucide:log-in" />
      <AccessStat label="سفارش‌های جاری" :value="stats.open_orders ?? 0" icon="lucide:package" />
      <AccessStat label="تیکت‌های باز" :value="stats.open_tickets ?? 0" icon="lucide:message-square" />
    </div>

    <div v-if="!sections.length" class="rounded-xl border p-8 text-center text-sm text-muted-foreground">
      دسترسی به هیچ بخشی از مدیریت پرتال مشتریان ندارید.
    </div>
    <template v-else>
      <div class="flex flex-wrap gap-2" role="tablist">
        <button
          v-for="s in sections" :key="s.id" type="button" role="tab" :aria-selected="active === s.id"
          class="rounded-full border px-4 py-1.5 text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          :class="active === s.id ? 'border-primary bg-primary text-primary-foreground' : 'border-border hover:bg-muted'"
          @click="active = s.id"
        >
          {{ s.label }}
        </button>
      </div>
      <PortalAdminCustomers v-if="active === 'customers'" />
      <PortalAdminPrices v-else-if="active === 'prices'" />
      <PortalAdminOrders v-else-if="active === 'orders'" />
      <PortalAdminTickets v-else-if="active === 'tickets'" />
    </template>
  </ContainerWrapper>
</template>
