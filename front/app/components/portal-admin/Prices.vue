<script setup lang="ts">
// Price list the customers see (categories → products with weight brackets), packaging, payment terms,
// delivery cost, and per-customer special prices (قیمت ویژه).
import type { PortalBracket } from '~/composables/usePortalAdmin'

const { api, can } = usePortalAdmin()
const toast = useToast()
const { confirm } = useConfirm()
const data = ref<any>({ categories: [], products: [], packaging: [], payment_terms: [], settings: {} })
const fmt = (n: number) => new Intl.NumberFormat('fa-IR').format(n)

async function load() {
  try { data.value = await api.priceOverview() } catch (e: any) { toast.error(e.message) }
}
onMounted(load)
const mains = computed(() => data.value.categories.filter((c: any) => !c.parent_id))
const subsOf = (id: number) => data.value.categories.filter((c: any) => c.parent_id === id)
const catName = (id: number | null) => data.value.categories.find((c: any) => c.id === id)?.name || '—'

async function run(fn: () => Promise<any>, ok = 'ذخیره شد') {
  try { await fn(); toast.success(ok); await load(); return true } catch (e: any) { toast.error(e.message); return false }
}
async function del(kind: any, id: number, label: string) {
  if (await confirm({ title: 'حذف', description: `«${label}» حذف شود؟`, tone: 'danger', confirmLabel: 'حذف' })) await run(() => api.remove(kind, id), 'حذف شد')
}

// category
const cat = reactive({ open: false, id: 0, name: '', parent_id: '' as string, display_order: '0' })
function editCat(c?: any) { Object.assign(cat, { open: true, id: c?.id || 0, name: c?.name || '', parent_id: c?.parent_id ? String(c.parent_id) : '', display_order: String(c?.display_order ?? 0) }) }
async function saveCat() {
  if (await run(() => api.save('categories', { name: cat.name, parent_id: cat.parent_id ? Number(cat.parent_id) : null, display_order: Number(cat.display_order) || 0 }, cat.id || undefined))) cat.open = false
}

// product
const prod = reactive<{ open: boolean, id: number, name: string, product_code: string, category_id: string, subcategory_id: string, free_shipping_threshold: string, is_active: boolean, brackets: PortalBracket[] }>(
  { open: false, id: 0, name: '', product_code: '', category_id: '', subcategory_id: '', free_shipping_threshold: '30000', is_active: true, brackets: [] })
function editProd(p?: any) {
  Object.assign(prod, { open: true, id: p?.id || 0, name: p?.name || '', product_code: p?.product_code || '', category_id: p ? String(p.category_id) : '',
    subcategory_id: p?.subcategory_id ? String(p.subcategory_id) : '', free_shipping_threshold: String(p?.free_shipping_threshold ?? 30000),
    is_active: p?.is_active ?? true, brackets: p ? p.brackets.map((b: any) => ({ min_weight: b.min_weight, price_per_kg: b.price_per_kg })) : [{ min_weight: 0, price_per_kg: 0 }] })
}
async function saveProd() {
  const body = { name: prod.name, product_code: prod.product_code || null, category_id: Number(prod.category_id),
    subcategory_id: prod.subcategory_id ? Number(prod.subcategory_id) : null, free_shipping_threshold: Number(prod.free_shipping_threshold) || 0,
    is_active: prod.is_active, brackets: prod.brackets.map(b => ({ min_weight: Number(b.min_weight), price_per_kg: Number(b.price_per_kg) })) }
  if (await run(() => api.save('products', body, prod.id || undefined))) prod.open = false
}

// packaging / payment
const pk = reactive({ open: false, id: 0, name: '', extra_cost: '0', cost_type: 'fixed' })
const pt = reactive({ open: false, id: 0, name: '', adjustment: '0', adjustment_type: 'percent' })
async function savePk() { if (await run(() => api.save('packaging', { name: pk.name, extra_cost: Number(pk.extra_cost) || 0, cost_type: pk.cost_type }, pk.id || undefined))) pk.open = false }
async function savePt() { if (await run(() => api.save('payment-terms', { name: pt.name, adjustment: Number(pt.adjustment) || 0, adjustment_type: pt.adjustment_type }, pt.id || undefined))) pt.open = false }
const delivery = ref('')
watch(() => data.value.settings, s => { delivery.value = String(s?.delivery_cost_customer ?? '') }, { immediate: true })

// special prices
const sp = reactive<{ open: boolean, customerId: string, rows: any[], loaded: any[] }>({ open: false, customerId: '', rows: [], loaded: [] })
const cust = ref<any[]>([])
async function openSpecial() {
  sp.open = true; sp.customerId = ''; sp.rows = []
  cust.value = (await api.customers({ per_page: 100 })).items
}
async function loadSpecial() {
  if (!sp.customerId) return
  const existing = await api.specialPrices(Number(sp.customerId))
  sp.rows = data.value.products.flatMap((p: any) => p.brackets.map((b: any) => ({
    bracket_id: b.id, product: p.name, min_weight: b.min_weight, base: b.price_per_kg,
    value: String(existing.find(e => e.bracket_id === b.id)?.price_per_kg ?? ''),
  })))
}
async function saveSpecial() {
  const prices = sp.rows.map(r => ({ bracket_id: r.bracket_id, price_per_kg: r.value === '' ? null : Number(r.value) }))
  if (await run(() => api.saveSpecialPrices(Number(sp.customerId), prices), 'قیمت‌های ویژه ذخیره شد')) sp.open = false
}
</script>

<template>
  <div class="space-y-6">
    <Card class="shadow-none">
      <div class="flex items-center justify-between border-b p-4">
        <h3 class="font-semibold">دسته‌بندی‌ها و محصولات</h3>
        <div class="flex gap-2">
          <Button v-if="can('portal.price.update')" size="sm" variant="outline" @click="openSpecial">قیمت ویژه مشتری</Button>
          <Button v-if="can('portal.price.create')" size="sm" variant="outline" @click="editCat()">دسته جدید</Button>
          <Button v-if="can('portal.price.create')" size="sm" @click="editProd()">محصول جدید</Button>
        </div>
      </div>
      <div class="space-y-3 p-4">
        <div v-for="m in mains" :key="m.id" class="text-sm">
          <div class="flex items-center gap-2 font-semibold">
            {{ m.name }} <span v-if="!m.is_active" class="text-xs text-destructive">(غیرفعال)</span>
            <button v-if="can('portal.price.update')" class="text-xs text-primary" @click="editCat(m)">ویرایش</button>
            <button v-if="can('portal.price.delete')" class="text-xs text-destructive" @click="del('categories', m.id, m.name)">حذف</button>
          </div>
          <div v-for="s in subsOf(m.id)" :key="s.id" class="mr-4 flex items-center gap-2 text-muted-foreground">
            ↳ {{ s.name }}
            <button v-if="can('portal.price.update')" class="text-xs text-primary" @click="editCat(s)">ویرایش</button>
            <button v-if="can('portal.price.delete')" class="text-xs text-destructive" @click="del('categories', s.id, s.name)">حذف</button>
          </div>
        </div>
        <div class="overflow-x-auto">
          <table v-if="data.products.length" class="w-full text-sm">
            <thead class="bg-muted/40 text-xs text-muted-foreground"><tr><th class="p-2 text-right">محصول</th><th class="p-2 text-right">دسته</th><th class="p-2 text-right">پله‌های قیمت (کیلوگرم ← ریال/کیلو)</th><th class="p-2" /></tr></thead>
            <tbody>
              <tr v-for="p in data.products" :key="p.id" class="border-t" :class="p.is_active ? '' : 'opacity-50'">
                <td class="p-2 font-medium">{{ p.name }}</td>
                <td class="p-2">{{ catName(p.category_id) }}<span v-if="p.subcategory_id"> / {{ catName(p.subcategory_id) }}</span></td>
                <td class="p-2">{{ p.brackets.map((b: any) => `از ${fmt(b.min_weight)} ← ${fmt(b.price_per_kg)}`).join(' | ') }}</td>
                <td class="p-2 text-left whitespace-nowrap">
                  <Button v-if="can('portal.price.update')" size="sm" variant="outline" @click="editProd(p)">ویرایش</Button>
                  <Button v-if="can('portal.price.delete') && p.is_active" size="sm" variant="ghost" class="text-destructive" @click="del('products', p.id, p.name)">غیرفعال</Button>
                </td>
              </tr>
            </tbody>
          </table>
          <p v-else class="p-4 text-center text-sm text-muted-foreground">هنوز محصولی تعریف نشده است.</p>
        </div>
      </div>
    </Card>

    <div class="grid gap-6 lg:grid-cols-2">
      <Card class="shadow-none">
        <div class="flex items-center justify-between border-b p-4"><h3 class="font-semibold">بسته‌بندی</h3>
          <Button v-if="can('portal.price.create')" size="sm" variant="outline" @click="Object.assign(pk, { open: true, id: 0, name: '', extra_cost: '0', cost_type: 'fixed' })">افزودن</Button></div>
        <ul class="divide-y text-sm">
          <li v-for="r in data.packaging" :key="r.id" class="flex items-center justify-between p-3" :class="r.is_active ? '' : 'opacity-50'">
            <span>{{ r.name }} — {{ fmt(r.extra_cost) }} {{ r.cost_type === 'percent' ? '٪' : 'ریال' }}</span>
            <span class="flex gap-2">
              <button v-if="can('portal.price.update')" class="text-xs text-primary" @click="Object.assign(pk, { open: true, id: r.id, name: r.name, extra_cost: String(r.extra_cost), cost_type: r.cost_type })">ویرایش</button>
              <button v-if="can('portal.price.delete') && r.is_active" class="text-xs text-destructive" @click="del('packaging', r.id, r.name)">غیرفعال</button>
            </span>
          </li>
        </ul>
      </Card>
      <Card class="shadow-none">
        <div class="flex items-center justify-between border-b p-4"><h3 class="font-semibold">شرایط پرداخت</h3>
          <Button v-if="can('portal.price.create')" size="sm" variant="outline" @click="Object.assign(pt, { open: true, id: 0, name: '', adjustment: '0', adjustment_type: 'percent' })">افزودن</Button></div>
        <ul class="divide-y text-sm">
          <li v-for="r in data.payment_terms" :key="r.id" class="flex items-center justify-between p-3" :class="r.is_active ? '' : 'opacity-50'">
            <span>{{ r.name }} — {{ fmt(r.adjustment) }} {{ r.adjustment_type === 'percent' ? '٪' : 'ریال' }}</span>
            <span class="flex gap-2">
              <button v-if="can('portal.price.update')" class="text-xs text-primary" @click="Object.assign(pt, { open: true, id: r.id, name: r.name, adjustment: String(r.adjustment), adjustment_type: r.adjustment_type })">ویرایش</button>
              <button v-if="can('portal.price.delete') && r.is_active" class="text-xs text-destructive" @click="del('payment-terms', r.id, r.name)">غیرفعال</button>
            </span>
          </li>
        </ul>
      </Card>
    </div>

    <Card v-if="can('portal.price.update')" class="flex flex-wrap items-end gap-3 p-4 shadow-none">
      <AppInput v-model="delivery" label="هزینه حمل تا مقصد مشتری (ریال)" type="number" />
      <Button @click="run(() => api.saveSettings({ delivery_cost_customer: Number(delivery) }))">ذخیره</Button>
    </Card>
  </div>

  <AppModal v-model="cat.open" :title="cat.id ? 'ویرایش دسته' : 'دسته جدید'" size="sm">
    <form class="space-y-3" @submit.prevent="saveCat">
      <AppInput v-model="cat.name" label="نام" required />
      <AppSelect v-model="cat.parent_id" label="زیردستهٔ" placeholder="— دستهٔ اصلی —" :options="mains.filter((m: any) => m.id !== cat.id).map((m: any) => ({ value: String(m.id), label: m.name }))" />
      <AppInput v-model="cat.display_order" label="ترتیب نمایش" type="number" />
      <div class="flex justify-end"><Button type="submit">ذخیره</Button></div>
    </form>
  </AppModal>

  <AppModal v-model="prod.open" :title="prod.id ? 'ویرایش محصول' : 'محصول جدید'" size="lg">
    <form class="grid gap-3 sm:grid-cols-2" @submit.prevent="saveProd">
      <AppInput v-model="prod.name" label="نام / گرید" required />
      <AppInput v-model="prod.product_code" label="کد محصول" />
      <AppSelect v-model="prod.category_id" label="دسته" required :options="mains.map((m: any) => ({ value: String(m.id), label: m.name }))" />
      <AppSelect v-model="prod.subcategory_id" label="زیردسته" placeholder="— ندارد —" :options="prod.category_id ? subsOf(Number(prod.category_id)).map((m: any) => ({ value: String(m.id), label: m.name })) : []" />
      <AppInput v-model="prod.free_shipping_threshold" label="حداقل وزن حمل رایگان (کیلوگرم)" type="number" />
      <label class="flex items-center gap-2 pt-6 text-sm"><input v-model="prod.is_active" type="checkbox"> فعال</label>
      <div class="sm:col-span-2">
        <div class="mb-2 text-sm font-medium">پله‌های قیمت</div>
        <div v-for="(b, i) in prod.brackets" :key="i" class="mb-2 flex gap-2">
          <Input v-model.number="b.min_weight" type="number" placeholder="از وزن (کیلوگرم)" />
          <Input v-model.number="b.price_per_kg" type="number" placeholder="قیمت هر کیلو (ریال)" />
          <Button type="button" variant="ghost" @click="prod.brackets.splice(i, 1)">✕</Button>
        </div>
        <Button type="button" size="sm" variant="outline" @click="prod.brackets.push({ min_weight: 0, price_per_kg: 0 })">افزودن پله</Button>
      </div>
      <div class="flex justify-end sm:col-span-2"><Button type="submit">ذخیره</Button></div>
    </form>
  </AppModal>

  <AppModal v-model="pk.open" title="بسته‌بندی" size="sm">
    <form class="space-y-3" @submit.prevent="savePk">
      <AppInput v-model="pk.name" label="نام" required />
      <AppInput v-model="pk.extra_cost" label="هزینه اضافه" type="number" />
      <AppSelect v-model="pk.cost_type" label="نوع" :options="[{ value: 'fixed', label: 'مبلغ ثابت (ریال)' }, { value: 'percent', label: 'درصد' }]" />
      <div class="flex justify-end"><Button type="submit">ذخیره</Button></div>
    </form>
  </AppModal>
  <AppModal v-model="pt.open" title="شرط پرداخت" size="sm">
    <form class="space-y-3" @submit.prevent="savePt">
      <AppInput v-model="pt.name" label="نام" required />
      <AppInput v-model="pt.adjustment" label="تعدیل قیمت (منفی = تخفیف)" type="number" />
      <AppSelect v-model="pt.adjustment_type" label="نوع" :options="[{ value: 'percent', label: 'درصد' }, { value: 'fixed', label: 'مبلغ ثابت (ریال)' }]" />
      <div class="flex justify-end"><Button type="submit">ذخیره</Button></div>
    </form>
  </AppModal>

  <AppModal v-model="sp.open" title="قیمت ویژهٔ یک مشتری" size="lg">
    <div class="space-y-3">
      <AppSelect v-model="sp.customerId" label="مشتری" placeholder="انتخاب مشتری" :options="cust.map(c => ({ value: String(c.id), label: c.name }))" @update:model-value="loadSpecial" />
      <p class="text-xs text-muted-foreground">خالی بگذارید تا قیمت لیست برای این مشتری اعمال شود.</p>
      <div v-if="sp.rows.length" class="max-h-80 overflow-y-auto">
        <div v-for="r in sp.rows" :key="r.bracket_id" class="mb-2 flex items-center gap-2 text-sm">
          <span class="flex-1">{{ r.product }} — از {{ fmt(r.min_weight) }} کیلو (لیست: {{ fmt(r.base) }})</span>
          <Input v-model="r.value" class="w-40" type="number" placeholder="قیمت ویژه" />
        </div>
      </div>
      <div class="flex justify-end"><Button :disabled="!sp.rows.length" @click="saveSpecial">ذخیره</Button></div>
    </div>
  </AppModal>
</template>
