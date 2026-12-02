<script setup lang="ts">
import { ORDER_STATUS_LABELS } from '~/composables/usePortalAdmin'

const { api, can, downloadFile } = usePortalAdmin()
const toast = useToast()
const fmt = (n: number) => new Intl.NumberFormat('fa-IR').format(n)

const rows = ref<any[]>([]); const total = ref(0); const page = ref(1); const loading = ref(false)
const status = ref(''); const q = ref('')
async function load() {
  loading.value = true
  try { const r = await api.orders({ page: page.value, per_page: 20, status: status.value || undefined, q: q.value || undefined }); rows.value = r.items; total.value = r.total }
  catch (e: any) { toast.error(e.message) } finally { loading.value = false }
}
let t: ReturnType<typeof setTimeout>
watch([status, q], () => { page.value = 1; clearTimeout(t); t = setTimeout(load, 300) })
onMounted(load)

const open = ref(false); const o = ref<any>(null)
const f = reactive<any>({ status: '', staff_note: '', driver_name: '', driver_phone: '', vehicle_plate: '', vehicle_type: '', estimated_delivery_date: '', driver_notes: '' })
async function show(id: number) {
  o.value = await api.order(id)
  const d = o.value.driver_info || {}
  Object.assign(f, { status: o.value.status, staff_note: o.value.staff_note || '', driver_name: d.driver_name || '', driver_phone: d.driver_phone || '',
    vehicle_plate: d.vehicle_plate || '', vehicle_type: d.vehicle_type || '', estimated_delivery_date: d.estimated_delivery_date || '', driver_notes: d.notes || '' })
  open.value = true
}
async function save() {
  try {
    o.value = await api.updateOrder(o.value.id, { ...f, estimated_delivery_date: f.estimated_delivery_date || null })
    toast.success('ذخیره شد — مشتری تغییر را در پرتال می‌بیند.'); load()
  } catch (e: any) { toast.error(e.message) }
}
async function upload(ev: Event) {
  const file = (ev.target as HTMLInputElement).files?.[0]; if (!file) return
  try { o.value = await api.uploadProforma(o.value.id, file); f.status = o.value.status; toast.success('پیش‌فاکتور برای مشتری بارگذاری شد'); load() }
  catch (e: any) { toast.error(e.message) }
  ;(ev.target as HTMLInputElement).value = ''
}
const typeLabel: Record<string, string> = { proforma_admin: 'پیش‌فاکتور صادرشده', proforma_signed: 'پیش‌فاکتور امضاشده مشتری' }
</script>

<template>
  <Card class="overflow-hidden py-0 shadow-none">
    <div class="flex flex-wrap items-center gap-3 border-b p-4">
      <Input v-model="q" class="max-w-xs" placeholder="شماره سفارش یا محصول" />
      <select v-model="status" class="h-9 rounded-md border bg-background px-3 text-sm">
        <option value="">همهٔ وضعیت‌ها</option>
        <option v-for="(l, k) in ORDER_STATUS_LABELS" :key="k" :value="k">{{ l }}</option>
      </select>
    </div>
    <div class="overflow-x-auto">
      <table v-if="rows.length" class="w-full text-sm">
        <thead class="bg-muted/40 text-xs text-muted-foreground"><tr><th class="p-3 text-right">شماره</th><th class="p-3 text-right">مشتری</th><th class="p-3 text-right">محصول</th><th class="p-3 text-right">وزن</th><th class="p-3 text-right">مبلغ (ریال)</th><th class="p-3 text-right">وضعیت</th><th class="p-3 text-right">تاریخ</th><th class="p-3" /></tr></thead>
        <tbody>
          <tr v-for="r in rows" :key="r.id" class="border-t">
            <td class="p-3">{{ r.order_number }}</td><td class="p-3">{{ r.company_name }}</td><td class="p-3">{{ r.product_name }}</td>
            <td class="p-3">{{ fmt(r.weight_kg) }} کیلو</td><td class="p-3">{{ fmt(r.total_price) }}</td>
            <td class="p-3">{{ ORDER_STATUS_LABELS[r.status] }}</td><td class="p-3">{{ r.created_jalali }}</td>
            <td class="p-3 text-left"><Button size="sm" variant="outline" @click="show(r.id)">بررسی</Button></td>
          </tr>
        </tbody>
      </table>
      <div v-else class="p-8 text-center text-sm text-muted-foreground">{{ loading ? 'در حال بارگذاری…' : 'سفارشی ثبت نشده است.' }}</div>
    </div>
    <NumberedPagination :page="page" :page-size="20" :total="total" :loading="loading" @update:page="(p: number) => { page = p; load() }" />
  </Card>

  <AppModal v-model="open" :title="`سفارش ${o?.order_number || ''} — ${o?.company_name || ''}`" size="lg">
    <div v-if="o" class="space-y-4 text-sm">
      <div class="grid gap-2 sm:grid-cols-2">
        <div>محصول: <b>{{ o.product_name }}</b></div><div>وزن: <b>{{ fmt(o.weight_kg) }} کیلوگرم</b></div>
        <div>بسته‌بندی: {{ o.packaging_name }}</div><div>پرداخت: {{ o.payment_term_name }}</div>
        <div>تحویل: {{ o.delivery_method === 'customer' ? 'تحویل به مشتری' : 'درب کارخانه' }}</div><div>مبلغ کل: <b>{{ fmt(o.total_price) }} ریال</b></div>
        <div v-if="o.customer_note" class="sm:col-span-2">توضیح مشتری: {{ o.customer_note }}</div>
      </div>
      <div>
        <div class="mb-1 font-medium">فایل‌ها</div>
        <div v-for="x in o.files" :key="x.id"><button class="text-primary underline" @click="downloadFile(`/orders/files/${x.id}`, x.original_name)">{{ typeLabel[x.file_type] || x.file_type }} — {{ x.original_name }}</button></div>
        <p v-if="!o.files.length" class="text-muted-foreground">فایلی وجود ندارد.</p>
        <label v-if="can('portal.order.update')" class="mt-2 block text-xs">بارگذاری پیش‌فاکتور (PDF): <input type="file" accept="application/pdf" @change="upload"></label>
      </div>
      <form v-if="can('portal.order.update')" class="grid gap-3 sm:grid-cols-2" @submit.prevent="save">
        <AppSelect v-model="f.status" label="وضعیت" :options="Object.entries(ORDER_STATUS_LABELS).map(([value, label]) => ({ value, label }))" />
        <AppInput v-model="f.estimated_delivery_date" label="تاریخ تحویل (میلادی، YYYY-MM-DD)" />
        <AppInput v-model="f.driver_name" label="نام راننده" /><AppInput v-model="f.driver_phone" label="تلفن راننده" />
        <AppInput v-model="f.vehicle_plate" label="پلاک" /><AppInput v-model="f.vehicle_type" label="نوع خودرو" />
        <AppInput v-model="f.driver_notes" label="توضیح برای مشتری" />
        <AppInput v-model="f.staff_note" label="یادداشت داخلی (برای مشتری نمایش داده نمی‌شود)" />
        <div class="flex justify-end sm:col-span-2"><Button type="submit">ذخیره تغییرات</Button></div>
      </form>
    </div>
  </AppModal>
</template>
