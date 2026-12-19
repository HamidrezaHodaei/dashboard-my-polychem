<template>
  <ContainerWrapper class="space-y-6 py-6 md:py-8">
    <AccessPageHeader
      title="مدیریت کالاهای خرید"
      description="فهرست کالاهایی که کارشناسان هنگام ثبت درخواست خرید از میان آن‌ها انتخاب می‌کنند. این فهرست مستقل از کالاهای سایر بخش‌هاست."
      section="تدارکات و لجستیک"
      action-label="تعریف کالای جدید"
      @action="openForm()"
    />

    <p v-if="!allowed" class="rounded-lg border border-destructive/40 bg-destructive/5 p-4 text-sm text-destructive">مدیریت کالاها فقط برای مدیر سامانه مجاز است.</p>

    <Card v-else class="overflow-hidden py-0 shadow-none">
      <div class="flex flex-wrap items-center gap-3 border-b p-4">
        <Input v-model="q" class="max-w-xs" placeholder="جستجوی نام یا کد کالا…" @input="debounced" />
        <select v-model="categoryId" class="h-9 rounded-md border border-input bg-transparent px-3 text-sm" @change="reload(1)">
          <option value="">همه گروه‌ها</option>
          <option v-for="c in store.meta?.categories" :key="c.id" :value="String(c.id)">{{ c.name }}</option>
        </select>
        <input ref="fileInput" type="file" accept=".xlsx" class="hidden" @change="onPick">
        <Button variant="outline" :disabled="importing" @click="fileInput?.click()">{{ importing ? 'در حال ایمپورت…' : 'ایمپورت از اکسل' }}</Button>
        <NuxtLink to="/procurement/purchases" class="mr-auto text-sm text-primary hover:underline">بازگشت به گزارشات خرید</NuxtLink>
      </div>
      <p v-if="error" class="p-4 text-sm text-destructive">{{ error }}</p>
      <div class="overflow-x-auto">
        <table class="w-full text-sm">
          <thead class="bg-muted/50 text-muted-foreground"><tr>
            <th class="p-3 text-right">نام کالا</th><th class="p-3 text-right">کد کالا</th><th class="p-3 text-right">واحد</th><th class="p-3 text-right">گروه کالایی</th><th class="p-3">وضعیت</th><th class="p-3">تعداد استفاده</th><th class="p-3" />
          </tr></thead>
          <tbody>
            <tr v-for="p in rows" :key="p.id" class="border-t">
              <td class="p-3">{{ p.name }}</td>
              <td class="p-3" dir="ltr"><span class="block text-right">{{ p.code || '—' }}</span></td>
              <td class="p-3">{{ p.unit || '—' }}</td>
              <td class="p-3">{{ p.category_name || '—' }}</td>
              <td class="p-3 text-center"><span class="rounded-full px-2 py-0.5 text-xs" :class="p.is_active ? 'bg-emerald-100 text-emerald-800' : 'bg-muted text-muted-foreground'">{{ p.is_active ? 'فعال' : 'غیرفعال' }}</span></td>
              <td class="p-3 text-center">{{ count(p.used_count ?? 0) }}</td>
              <td class="whitespace-nowrap p-3 text-left">
                <Button variant="ghost" size="sm" @click="openForm(p)">ویرایش</Button>
                <Button variant="ghost" size="sm" class="text-destructive" @click="remove(p)">حذف</Button>
              </td>
            </tr>
            <tr v-if="!rows.length && !loading"><td colspan="6" class="p-8 text-center text-muted-foreground">هنوز کالایی تعریف نشده است.</td></tr>
          </tbody>
        </table>
      </div>
      <div class="flex items-center justify-between border-t p-3 text-sm">
        <span class="text-muted-foreground">{{ count(total) }} کالا</span>
        <div class="flex items-center gap-2">
          <Button variant="outline" size="sm" :disabled="page <= 1" @click="reload(page - 1)">قبلی</Button>
          <span>{{ count(page) }} / {{ count(pages) }}</span>
          <Button variant="outline" size="sm" :disabled="page >= pages" @click="reload(page + 1)">بعدی</Button>
        </div>
      </div>
    </Card>

    <Dialog v-model:open="resultOpen">
      <DialogContent dir="rtl" class="max-w-2xl">
        <DialogHeader><DialogTitle>نتیجهٔ ایمپورت اکسل</DialogTitle></DialogHeader>
        <div v-if="result" class="space-y-3 text-sm">
          <dl class="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <div class="rounded-lg border p-3"><dt class="text-xs text-muted-foreground">ردیف‌های فایل</dt><dd class="text-lg font-semibold">{{ count(result.rows) }}</dd></div>
            <div class="rounded-lg border p-3"><dt class="text-xs text-muted-foreground">کالای جدید</dt><dd class="text-lg font-semibold text-emerald-700">{{ count(result.created) }}</dd></div>
            <div class="rounded-lg border p-3"><dt class="text-xs text-muted-foreground">تکراری (ردشده)</dt><dd class="text-lg font-semibold">{{ count(result.existing) }}</dd></div>
            <div class="rounded-lg border p-3"><dt class="text-xs text-muted-foreground">واحدِ تکمیل‌شده</dt><dd class="text-lg font-semibold">{{ count(result.units_filled) }}</dd></div>
          </dl>
          <p class="text-muted-foreground">کالاهای تکراری (کد موجود) دوباره ثبت نشدند؛ فقط اگر واحدشان خالی بود از روی فایل پر شد.</p>
          <div v-if="result.problems_count" class="space-y-2">
            <p class="font-medium text-destructive">{{ count(result.problems_count) }} ردیف ثبت نشد:</p>
            <div class="max-h-60 overflow-auto rounded-md border">
              <table class="w-full text-xs">
                <thead class="bg-muted/50"><tr><th class="p-2 text-right">ردیف</th><th class="p-2 text-right">کد</th><th class="p-2 text-right">عنوان</th><th class="p-2 text-right">علت</th></tr></thead>
                <tbody><tr v-for="p in result.problems" :key="p.line" class="border-t"><td class="p-2">{{ count(p.line) }}</td><td class="p-2" dir="ltr"><span class="block text-right">{{ p.code || '—' }}</span></td><td class="p-2">{{ p.name || '—' }}</td><td class="p-2">{{ p.reason }}</td></tr></tbody>
              </table>
            </div>
            <p v-if="result.problems_count > result.problems.length" class="text-xs text-muted-foreground">فقط {{ count(result.problems.length) }} مورد اول نمایش داده شد.</p>
          </div>
        </div>
        <DialogFooter><Button @click="resultOpen = false">بستن</Button></DialogFooter>
      </DialogContent>
    </Dialog>

    <Dialog v-model:open="formOpen">
      <DialogContent dir="rtl">
        <DialogHeader><DialogTitle>{{ editing ? 'ویرایش کالا' : 'تعریف کالای جدید' }}</DialogTitle></DialogHeader>
        <div class="space-y-4">
          <PurchasesField label="نام کالا" required :error="errs.name"><Input v-model="form.name" /></PurchasesField>
          <PurchasesField label="کد کالا" :error="errs.code" hint="دستی وارد می‌شود؛ می‌تواند ترکیبی از حروف، عدد و - _ . / \ + # باشد (مثلاً RS-0012/A یا 007)">
            <Input v-model="form.code" dir="ltr" class="text-right" autocomplete="off" />
          </PurchasesField>
          <PurchasesField label="واحد اندازه‌گیری" :error="errs.unit" hint="در ثبت درخواست خرید به‌صورت خودکار پر می‌شود">
            <Input v-model="form.unit" />
          </PurchasesField>
          <PurchasesField label="گروه کالایی (پیش‌فرض این کالا)" :error="errs.category_id">
            <select v-model="form.category_id" class="h-9 w-full rounded-md border border-input bg-transparent px-3 text-sm">
              <option value="">بدون گروه</option>
              <option v-for="c in store.meta?.categories" :key="c.id" :value="String(c.id)">{{ c.name }}</option>
            </select>
          </PurchasesField>
          <label class="flex items-center gap-2 text-sm"><input v-model="form.is_active" type="checkbox">فعال (قابل انتخاب در درخواست‌های جدید)</label>
          <p v-if="formError" class="text-sm text-destructive">{{ formError }}</p>
        </div>
        <DialogFooter><Button variant="outline" @click="formOpen = false">انصراف</Button><Button :disabled="busy" @click="submit">ذخیره</Button></DialogFooter>
      </DialogContent>
    </Dialog>
  </ContainerWrapper>
</template>

<script setup lang="ts">
import { ApiError } from '~/services/backendApi'
import { count, fieldErrors } from '~/utils/purchase'
import type { CatalogProduct, ProductImportResult } from '~/utils/purchase'

definePageMeta({ title: 'مدیریت کالاهای خرید' })

const store = usePurchasesStore()
const notify = useNotify()
const confirm = useConfirm()
const allowed = computed(() => store.can('manage_catalog'))
const rows = ref<CatalogProduct[]>([])
const total = ref(0)
const page = ref(1)
const perPage = 20
const q = ref('')
const categoryId = ref('')
const loading = ref(false)
const error = ref('')
const pages = computed(() => Math.max(1, Math.ceil(total.value / perPage)))

async function reload(p = page.value) {
  page.value = p
  loading.value = true
  error.value = ''
  try {
    const res = await store.listProducts({ q: q.value.trim() || undefined, category_id: categoryId.value || undefined, page: p, per_page: perPage })
    rows.value = res.items
    total.value = res.total
  }
  catch (e) { error.value = e instanceof ApiError ? e.message : 'بارگذاری انجام نشد.' }
  finally { loading.value = false }
}
let timer: ReturnType<typeof setTimeout> | undefined
const debounced = () => { clearTimeout(timer); timer = setTimeout(() => reload(1), 350) }

const fileInput = ref<HTMLInputElement | null>(null)
const importing = ref(false)
const resultOpen = ref(false)
const result = ref<ProductImportResult | null>(null)
async function onPick(e: Event) {
  const input = e.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''           // the same file can be chosen again later
  if (!file) return
  importing.value = true
  try {
    result.value = await store.importProducts(file)
    resultOpen.value = true
    store.meta = null
    await Promise.all([reload(1), store.loadMeta()])
  }
  catch (err) { notify.error('ایمپورت انجام نشد', err instanceof ApiError ? err.message : undefined) }
  finally { importing.value = false }
}

const formOpen = ref(false)
const editing = ref<CatalogProduct | null>(null)
const form = reactive({ name: '', code: '', unit: '', category_id: '', is_active: true })
const errs = ref<Record<string, string>>({})
const formError = ref('')
const busy = ref(false)
function openForm(p?: CatalogProduct) {
  editing.value = p ?? null
  Object.assign(form, { name: p?.name ?? '', code: p?.code ?? '', unit: p?.unit ?? '', category_id: p?.category_id ? String(p.category_id) : '', is_active: p?.is_active ?? true })
  errs.value = {}
  formError.value = ''
  formOpen.value = true
}
async function submit() {
  busy.value = true
  errs.value = {}
  formError.value = ''
  try {
    // the code is sent exactly as typed (a string, never converted to a number)
    await store.saveProduct({ name: form.name, code: form.code, unit: form.unit, category_id: form.category_id ? Number(form.category_id) : null, is_active: form.is_active }, editing.value?.id)
    formOpen.value = false
    notify.success(editing.value ? 'کالا ویرایش شد' : 'کالا تعریف شد')
    store.meta = null
    await Promise.all([reload(), store.loadMeta()])
  }
  catch (e) {
    errs.value = e instanceof ApiError ? fieldErrors(e.details) : {}
    formError.value = e instanceof ApiError ? e.message : 'ذخیره انجام نشد.'
  }
  finally { busy.value = false }
}
async function remove(p: CatalogProduct) {
  if (!(await confirm.confirm({ title: `حذف «${p.name}»؟`, description: 'کالایی که در درخواستی استفاده شده را نمی‌توان حذف کرد؛ آن را غیرفعال کنید.', confirmLabel: 'حذف', tone: 'danger' }))) return
  try { await store.deleteProduct(p.id); notify.success('کالا حذف شد'); await reload() }
  catch (e) { notify.error('حذف انجام نشد', e instanceof ApiError ? e.message : undefined) }
}

onMounted(async () => {
  await store.loadMeta().catch(() => {})
  if (allowed.value) await reload(1)
})
</script>
