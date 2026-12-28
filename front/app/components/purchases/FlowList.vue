<!-- <PurchasesFlowList base="/inventory" queue="" sync-query /> : searchable list of flow requests with per-item badges.
     A row opens `${base}/${id}`. `queue` = manager | finance | finance_done | open | '' (all). -->
<template>
  <div class="space-y-4">
    <div v-if="drillActive" class="flex flex-wrap items-center gap-2 rounded-lg border border-primary/40 bg-primary/5 px-3 py-2 text-sm">
      <span>فهرست بر اساس شاخص داشبورد فیلتر شده است.</span>
      <Button variant="outline" size="sm" class="h-9" @click="clearDrill">حذف فیلتر</Button>
    </div>
    <div v-if="showChips" class="flex flex-wrap gap-1.5" role="group" aria-label="فیلتر وضعیت درخواست">
      <button
        v-for="c in chips"
        :key="c.value"
        type="button"
        class="rounded-full border px-3 py-1 text-xs transition-colors hover:bg-muted"
        :class="chip === c.value && 'border-primary bg-primary/10 font-semibold'"
        :aria-pressed="chip === c.value"
        @click="pickChip(c.value)"
      >{{ c.label }}</button>
    </div>
    <div class="flex flex-wrap items-center gap-2">
      <Input v-model="q" placeholder="جستجوی شماره درخواست، درخواست‌کننده یا کالا…" class="w-full sm:w-72" @keyup.enter="reload" />
      <select v-model="unit" aria-label="واحد متقاضی" class="h-9 rounded-md border border-input bg-transparent px-3 text-sm" @change="reload">
        <option value="">همه واحدها</option>
        <option v-for="u in store.meta?.units" :key="u" :value="u">{{ u }}</option>
      </select>
      <Button variant="outline" size="sm" @click="reload">جستجو</Button>
      <span class="ms-auto text-xs text-muted-foreground">{{ total.toLocaleString('fa-IR') }} درخواست</span>
    </div>
    <p v-if="error" class="rounded-lg border border-destructive/40 bg-destructive/5 p-3 text-sm text-destructive">{{ error }}</p>
    <div class="overflow-x-auto rounded-xl border">
      <table class="w-full min-w-[820px] text-sm">
        <thead class="bg-muted/50 text-xs text-muted-foreground">
          <tr><th class="p-3 text-right">شماره</th><th class="p-3 text-right">واحد / درخواست‌کننده</th><th class="p-3 text-right">تاریخ ثبت / نیاز</th><th class="p-3 text-right">وضعیت درخواست</th><th v-if="showDelays" class="p-3 text-right">تأخیرها</th><th class="p-3 text-right">وضعیت اقلام</th><th v-if="hasActions" class="col-actions p-3">عملیات</th></tr>
        </thead>
        <tbody>
          <tr v-if="loading"><td :colspan="showDelays ? 7 : 6" class="p-6 text-center text-muted-foreground">در حال بارگذاری…</td></tr>
          <tr v-else-if="!rows.length"><td :colspan="showDelays ? 7 : 6" class="p-6 text-center text-muted-foreground">درخواستی پیدا نشد.</td></tr>
          <tr v-for="r in rows" :key="r.id" class="cursor-pointer border-t align-top hover:bg-muted/40" @click="navigateTo(`${base}/${r.id}`)">
            <td class="p-3 font-semibold" dir="ltr"><NuxtLink :to="`${base}/${r.id}`" class="hover:underline" @click.stop>{{ r.request_no }}</NuxtLink></td>
            <td class="p-3">{{ r.requester_unit }}<div class="text-xs text-muted-foreground">{{ r.requester_name }}</div></td>
            <td class="p-3 text-xs">{{ r.request_date_jalali }}<div class="text-muted-foreground">نیاز: {{ r.required_date_jalali }}</div></td>
            <td class="p-3">
              <PurchasesFlowBadge kind="request" :value="r.status" :label="r.status_label" />
              <div v-if="r.overdue_items" class="mt-1 text-xs text-red-600">{{ r.overdue_items }} قلم دارای تاخیر</div>
              <div v-if="r.missing_receipts" class="mt-1 text-xs text-orange-600">{{ r.missing_receipts }} قلم بدون رسید انبار</div>
              <div v-if="r.change_pending" class="mt-1 text-xs text-amber-700">درخواست تغییر اطلاعات در انتظار بررسی</div>
            </td>
            <td v-if="showDelays" class="whitespace-nowrap p-3 text-xs">
              <dl class="space-y-1.5">
                <div>
                  <dt class="text-muted-foreground">تأخیر مالی</dt>
                  <dd v-if="r.delays.finance" :class="r.delays.finance.after_deadline_hours > 0 && 'font-semibold text-red-600'">
                    {{ fmtHours(r.delays.finance.elapsed_hours) }} {{ r.delays.finance.active ? 'در مالی' : '(پایان‌یافته)' }}
                    <div v-if="r.delays.finance.after_deadline_hours > 0">{{ fmtHours(r.delays.finance.after_deadline_hours) }} پس از موعد</div>
                  </dd>
                  <dd v-else class="text-muted-foreground">—</dd>
                </div>
                <div>
                  <dt class="text-muted-foreground">تأخیر کلی</dt>
                  <dd :class="r.delays.overall_hours > 0 ? 'font-semibold text-red-600' : 'text-emerald-700'">{{ r.delays.overall_hours > 0 ? fmtHours(r.delays.overall_hours) : 'ندارد' }}</dd>
                </div>
              </dl>
            </td>
            <td class="p-3">
              <ul class="space-y-1">
                <li v-for="i in r.items.slice(0, 3)" :key="i.id" class="flex items-center gap-2">
                  <PurchasesFlowBadge kind="item" :value="i.status" :label="i.status_label" />
                  <span class="truncate">{{ i.name }}</span>
                  <span v-if="i.stage" class="shrink-0 rounded bg-muted px-1.5 text-[11px]">مرحلهٔ {{ i.stage.stage_no.toLocaleString('fa-IR') }}</span>
                  <span v-if="i.receipt_missing" class="rounded bg-orange-100 px-1.5 text-[11px] text-orange-800">بدون رسید</span>
                  <span v-if="i.overdue" class="rounded bg-red-100 px-1.5 text-[11px] text-red-700">تاخیر</span>
                </li>
                <li v-if="r.items.length > 3" class="text-xs text-muted-foreground">و {{ (r.items.length - 3).toLocaleString('fa-IR') }} قلم دیگر</li>
              </ul>
            </td>
            <td v-if="hasActions" class="col-actions p-3" @click.stop>
              <RowActions
                :actions="[
                  { key: 'view', label: 'مشاهده جزئیات', group: 0, onSelect: () => navigateTo(`${base}/${r.id}`) },
                  { key: 'change', label: 'درخواست تغییر اطلاعات', group: 1, show: !!r.my_actions?.can_request_change, onSelect: () => openChange(r) },
                  { key: 'delete', label: 'حذف درخواست', show: canDelete, destructive: true, onSelect: () => removeRow(r) },
                ]"
              />
            </td>
          </tr>
        </tbody>
      </table>
    </div>
    <!-- «درخواست تغییر اطلاعات»: same dialog as the suppliers page; the request goes to procurement -->
    <RequestChangeRequestDialog v-model:open="changeOpen" :title="changing ? `درخواست ${changing.request_no}` : ''" target="تدارکات" :saving="changeSaving" @submit="submitChange" />
    <div v-if="total > perPage" class="flex items-center justify-center gap-3 text-sm">
      <Button variant="outline" size="sm" :disabled="page <= 1" @click="go(page - 1)">قبلی</Button>
      <span>{{ page }} / {{ Math.ceil(total / perPage) }}</span>
      <Button variant="outline" size="sm" :disabled="page * perPage >= total" @click="go(page + 1)">بعدی</Button>
    </div>
  </div>
</template>

<script setup lang="ts">
import type { FlowRow } from '~/stores/purchaseFlow'
import { fmtHours } from '~/utils/purchaseFlow'

const props = defineProps<{ base: string, queue?: string, syncQuery?: boolean }>()
const store = usePurchaseFlowStore()
const showDelays = computed(() => props.base.startsWith('/procurement'))
const rows = ref<FlowRow[]>([])
const total = ref(0)
const page = ref(1)
const perPage = 15
const loading = ref(false)
const error = ref('')
const q = ref('')
const route = useRoute()
const router = useRouter()
const fromUrl = (k: string) => (props.syncQuery ? String(route.query[k] ?? '') : '')
const status = ref(fromUrl('status'))
const scope = ref(fromUrl('queue')) // 'open' = «در جریان» chip (only when the page itself has no fixed queue)
const unit = ref('')
// drill-down from the management dashboard: ?item_status= &priority= &date_from= &date_to= &unit= &responsible_id=
const DRILL = ['item_status', 'priority', 'responsible_id', 'date_from', 'date_to'] as const
const drill = () => Object.fromEntries(DRILL.map(k => [k, props.syncQuery ? (String(route.query[k] ?? '') || undefined) : undefined]))
const drillActive = computed(() => DRILL.filter(k => props.syncQuery && route.query[k]).length > 0)
function clearDrill() {
  const next = { ...route.query }
  for (const k of DRILL) delete next[k]
  router.replace({ query: next })
}

let seq = 0
async function load() {
  const id = ++seq
  loading.value = true
  error.value = ''
  try {
    const res = await store.list({ queue: props.queue || scope.value || undefined, q: q.value || undefined, status: status.value || undefined, unit: unit.value || (props.syncQuery ? String(route.query.unit ?? '') : '') || undefined, ...drill(), page: page.value, per_page: perPage })
    if (id !== seq) return
    rows.value = res.items
    total.value = res.total
  }
  catch (e: any) { if (id === seq) { error.value = e?.message || 'بارگذاری فهرست انجام نشد.'; rows.value = [] } }
  finally { if (id === seq) loading.value = false }
}
const reload = () => { page.value = 1; return load() }
// delete: admin or `procurement.purchase.delete` (the backend decides and re-checks)
const notify = useNotify()
const confirm = useConfirm()
const canDelete = computed(() => !!store.meta?.my_permissions.delete)
async function removeRow(r: FlowRow) {
  if (!(await confirm.confirm({ title: `حذف درخواست «${r.request_no}»؟`, description: 'درخواست و همهٔ اقلام آن از تمام بخش‌های پنل (انبار، تدارکات، مالی و گزارش‌ها) حذف می‌شود.', confirmLabel: 'حذف', tone: 'danger' }))) return
  try { await store.remove(r.id); notify.success('درخواست حذف شد'); await load() }
  catch (e: any) { notify.error('حذف انجام نشد', e?.message) }
}
// the «عملیات» column exists for whoever can delete, or can ask for a change (the warehouse expert)
const hasActions = computed(() => canDelete.value || !!store.meta?.my_permissions.warehouse)
const changeOpen = ref(false)
const changeSaving = ref(false)
const changing = ref<FlowRow | null>(null)
function openChange(r: FlowRow) { changing.value = r; changeOpen.value = true }
async function submitChange(reason: string) {
  if (!changing.value) return
  changeSaving.value = true
  try {
    await store.requestChange(changing.value.id, reason)
    notify.success('درخواست تغییر اطلاعات برای تدارکات ارسال شد')
    changeOpen.value = false
    await load()
  }
  catch (e: any) { notify.error('ثبت درخواست تغییر انجام نشد', e?.message) }
  finally { changeSaving.value = false }
}
const go = (p: number) => { page.value = p; return load() }
watch(() => props.queue, reload)

// status chips: «همه» · «در جریان» · one per request status. The choice lives in the URL (?status= / ?queue=) on
// the pages that opt in, so a dashboard figure can link straight to the filtered list and refresh keeps it.
const showChips = computed(() => !props.queue || props.queue === 'open')
const chips = computed(() => [
  { value: '', label: 'همه' },
  ...(props.queue ? [] : [{ value: 'queue:open', label: 'در جریان' }]),
  ...(store.meta?.request_statuses ?? []),
])
const chip = computed(() => (status.value || (scope.value ? `queue:${scope.value}` : '')))
function pickChip(v: string) {
  status.value = v.startsWith('queue:') ? '' : v
  scope.value = v.startsWith('queue:') ? v.slice(6) : ''
  if (props.syncQuery) router.replace({ query: { ...route.query, status: status.value || undefined, queue: scope.value || undefined } })
  reload()
}
if (props.syncQuery) {
  watch(() => [route.query.item_status, route.query.priority, route.query.responsible_id, route.query.date_from, route.query.date_to, route.query.unit], reload)
  watch(() => [route.query.status, route.query.queue], () => {
    const st = String(route.query.status ?? ''), qu = String(route.query.queue ?? '')
    if (st !== status.value || qu !== scope.value) { status.value = st; scope.value = qu; reload() }
  })
}
await store.loadMeta()
onMounted(load)
defineExpose({ reload: load })
</script>
