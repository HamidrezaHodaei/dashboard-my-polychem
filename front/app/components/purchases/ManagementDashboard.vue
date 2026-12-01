<!-- <PurchasesManagementDashboard /> : analytical dashboard of the purchase requests -- open requests by urgency,
     in inquiry, awaiting payment, in transit. Every figure is a real count from /purchases/flow/analytics (same
     visibility as the lists); clicking a figure opens the matching list (drill-down). Filters: period + unit. -->
<template>
  <section class="space-y-4" aria-label="داشبورد درخواست‌ها">
    <div class="flex flex-wrap items-end gap-3 rounded-xl border p-3">
      <PurchasesField label="از تاریخ درخواست"><JalaliDateInput v-model="f.date_from" /></PurchasesField>
      <PurchasesField label="تا تاریخ درخواست"><JalaliDateInput v-model="f.date_to" /></PurchasesField>
      <PurchasesField label="واحد درخواست‌کننده">
        <select v-model="f.unit" class="h-9 w-full min-w-40 rounded-md border border-input bg-transparent px-3 text-sm">
          <option value="">همهٔ واحدها</option>
          <option v-for="u in store.meta?.units ?? []" :key="u" :value="u">{{ u }}</option>
        </select>
      </PurchasesField>
      <Button variant="outline" class="h-10 sm:h-9" :disabled="loading" @click="load">{{ loading ? 'در حال بارگذاری…' : 'اعمال' }}</Button>
      <Button v-if="f.date_from || f.date_to || f.unit" variant="ghost" class="h-10 sm:h-9" @click="reset">حذف فیلترها</Button>
    </div>
    <p v-if="error" class="text-sm text-destructive">{{ error }}</p>

    <template v-if="d">
      <!-- open requests: ONE rectangle split by urgency, the value written beside each part -->
      <div class="space-y-3 rounded-xl border p-4 md:p-5">
        <div class="flex items-baseline justify-between gap-2">
          <h3 class="text-base font-semibold">درخواست‌های باز</h3>
          <button type="button" class="text-2xl font-semibold tabular-nums hover:underline" @click="drill({})">{{ fa(d.open.requests) }}</button>
        </div>
        <div v-if="openTotal" class="flex h-12 w-full overflow-hidden rounded-lg border-2 border-[color-mix(in_oklab,var(--card)_84%,var(--foreground))]" dir="rtl" role="img" :aria-label="`درخواست‌های باز بر اساس فوریت: ${d.open.by_priority.map(p => `${p.label} ${p.requests}`).join('، ')}`">
          <button
            v-for="p in d.open.by_priority.filter(x => x.items > 0)"
            :key="p.value"
            type="button"
            class="flex min-w-0 items-center justify-center gap-1.5 px-2 text-sm font-medium text-white transition-opacity hover:opacity-90"
            :class="PRIO[p.value]"
            :style="{ width: `${(p.items / openTotal) * 100}%` }"
            :title="`${p.label}: ${p.requests} درخواست`"
            @click="drill({ priority: p.value })"
          >
            <span class="truncate">{{ p.label }}</span><span class="tabular-nums">{{ fa(p.requests) }}</span>
          </button>
        </div>
        <p v-else class="text-sm text-muted-foreground">درخواست بازی وجود ندارد.</p>
        <ul class="flex flex-wrap gap-x-5 gap-y-1 text-xs text-muted-foreground">
          <li v-for="p in d.open.by_priority" :key="p.value" class="flex items-center gap-1.5">
            <span class="inline-block size-3 rounded-sm" :class="PRIO[p.value]" aria-hidden="true" />{{ p.label }}: <b class="text-foreground">{{ fa(p.requests) }}</b> درخواست ({{ fa(p.items) }} قلم)
          </li>
        </ul>
      </div>

      <div class="grid gap-4 md:grid-cols-3">
        <!-- inquiring -->
        <div class="space-y-2 rounded-xl border p-4">
          <h3 class="text-base font-semibold">در حال استعلام</h3>
          <button type="button" class="text-3xl font-semibold tabular-nums hover:underline" @click="drill({ item_status: 'INQUIRY' })">{{ fa(d.inquiring.requests) }}</button>
          <p class="text-xs text-muted-foreground">درخواست · {{ fa(d.inquiring.items) }} قلم. منتظر تایید مدیر: {{ fa(d.inquiring.awaiting_manager_requests) }} درخواست
            <button v-if="d.inquiring.awaiting_manager_requests" type="button" class="text-primary hover:underline" @click="drill({ item_status: 'AWAITING_APPROVAL' })">(مشاهده)</button>
          </p>
          <ul v-if="d.inquiring.by_unit.length" class="space-y-1 pt-1 text-xs">
            <li v-for="u in d.inquiring.by_unit" :key="u.unit" class="flex items-center gap-2">
              <span class="w-24 shrink-0 truncate">{{ u.unit }}</span>
              <span class="h-2 flex-1 overflow-hidden rounded-full bg-muted"><span class="block h-full bg-blue-500" :style="{ width: `${(u.requests / maxUnit) * 100}%` }" /></span>
              <span class="w-6 tabular-nums">{{ fa(u.requests) }}</span>
            </li>
          </ul>
        </div>
        <!-- awaiting payment -->
        <div class="space-y-2 rounded-xl border p-4">
          <h3 class="text-base font-semibold">در انتظار پرداخت</h3>
          <button type="button" class="text-3xl font-semibold tabular-nums hover:underline" @click="drill({ item_status: 'IN_FINANCE' })">{{ fa(d.awaiting_payment.requests) }}</button>
          <p class="text-xs text-muted-foreground">درخواست · {{ fa(d.awaiting_payment.items) }} قلم<template v-if="d.awaiting_payment.balance"> · مانده قابل پرداخت {{ fa(d.awaiting_payment.balance.toLocaleString('en-US')) }} ریال</template></p>
          <ul v-if="d.awaiting_payment.by_status.length" class="space-y-1 pt-1 text-xs">
            <li v-for="s in d.awaiting_payment.by_status" :key="s.value" class="flex justify-between border-b py-1"><span>{{ s.label }}</span><b class="tabular-nums">{{ fa(s.items) }} قلم</b></li>
          </ul>
        </div>
        <!-- in transit -->
        <div class="space-y-2 rounded-xl border p-4">
          <h3 class="text-base font-semibold">در حال حمل</h3>
          <button type="button" class="text-3xl font-semibold tabular-nums hover:underline" @click="drill({ item_status: 'SHIPPING' })">{{ fa(d.in_transit.requests) }}</button>
          <p class="text-xs text-muted-foreground">درخواست · {{ fa(d.in_transit.items) }} قلم</p>
          <ul v-if="d.in_transit.rows.length" class="max-h-40 space-y-1 overflow-auto pt-1 text-xs">
            <li v-for="r in d.in_transit.rows" :key="`${r.request_id}-${r.item}`">
              <NuxtLink :to="`/procurement/purchases/flow/${r.request_id}`" class="flex justify-between gap-2 hover:underline"><span class="truncate">{{ r.item }}</span><span class="shrink-0 text-muted-foreground" dir="ltr">{{ r.request_no }}</span></NuxtLink>
            </li>
          </ul>
        </div>
      </div>
    </template>
    <p v-else-if="loading" class="p-6 text-center text-sm text-muted-foreground">در حال بارگذاری…</p>
  </section>
</template>

<script setup lang="ts">
import { ApiError, apiFetch } from '~/services/backendApi'

interface Analytics {
  open: { requests: number, items: number, by_priority: { value: string, label: string, requests: number, items: number }[] }
  inquiring: { requests: number, items: number, awaiting_manager_requests: number, awaiting_manager_items: number, by_unit: { unit: string, requests: number }[] }
  awaiting_payment: { requests: number, items: number, balance: number, by_status: { value: string, label: string, items: number }[] }
  in_transit: { requests: number, items: number, rows: { request_id: number, request_no: string, item: string }[] }
}

const store = usePurchaseFlowStore()
const f = reactive({ date_from: '', date_to: '', unit: '' })
const d = ref<Analytics | null>(null)
const loading = ref(false)
const error = ref('')
const fa = (n: number | string) => toPersianDigits(n)
// urgency colours: normal blue, urgent amber, very urgent red -- one family of the panel's status colours
const PRIO: Record<string, string> = { NORMAL: 'bg-sky-600', URGENT: 'bg-amber-500', EMERGENCY: 'bg-red-600' }
const openTotal = computed(() => d.value?.open.by_priority.reduce((n, p) => n + p.items, 0) ?? 0)
const maxUnit = computed(() => Math.max(1, ...(d.value?.inquiring.by_unit.map(u => u.requests) ?? [1])))

async function load() {
  loading.value = true
  error.value = ''
  try { d.value = await apiFetch<Analytics>('/purchases/flow/analytics', { query: { date_from: f.date_from || undefined, date_to: f.date_to || undefined, unit: f.unit || undefined } }) }
  catch (e) { error.value = e instanceof ApiError ? e.message : 'بارگذاری داشبورد انجام نشد.' }
  finally { loading.value = false }
}
function reset() { Object.assign(f, { date_from: '', date_to: '', unit: '' }); load() }
// drill-down: the list of requests behind the figure, with the same period / unit filters
function drill(extra: Record<string, string>) {
  navigateTo({ path: '/procurement/purchases', query: { tab: 'all', ...extra, date_from: f.date_from || undefined, date_to: f.date_to || undefined, unit: f.unit || undefined } })
}
onMounted(async () => { await store.loadMeta().catch(() => {}); await load() })
</script>
