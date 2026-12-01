<!-- <PurchasesReminders /> : «یادآوری موعد تحویل» -- the delivery countdown of the items this person follows up
     (procurement managers see all). Sorted: overdue first, then the nearest due date. Part of the existing
     procurement cartable, not a separate dashboard. Every number comes from /api/purchases/flow/reminders. -->
<template>
  <section v-if="!hidden" class="space-y-3 rounded-xl border p-4 md:p-5" aria-label="یادآوری موعد تحویل">
    <div class="flex flex-wrap items-center justify-between gap-2">
      <div>
        <h2 class="text-base font-semibold">
          یادآوری موعد تحویل
        </h2>
        <p class="text-xs text-muted-foreground">
          کالاهای تایید‌شده‌ای که هنوز به‌طور کامل تحویل نشده‌اند
          <template v-if="rows.length"> · {{ toPersianDigits(rows.length) }} مورد<template v-if="critical"> · {{ toPersianDigits(critical) }} مورد بحرانی یا معوق</template></template>
        </p>
      </div>
      <Button v-if="canSettings" variant="outline" size="sm" class="h-10 sm:h-9" @click="openSettings">
        تنظیمات یادآوری
      </Button>
    </div>

    <p v-if="error" class="text-sm text-destructive">{{ error }}</p>
    <p v-else-if="loading" class="text-sm text-muted-foreground">در حال بارگذاری…</p>
    <p v-else-if="!rows.length" class="rounded-md border border-dashed p-4 text-center text-sm text-muted-foreground">
      کالایی در انتظار تحویل نیست.
    </p>

    <template v-else>
      <!-- table (tablet / desktop) -->
      <div class="hidden overflow-x-auto md:block">
        <table class="w-full min-w-[980px] text-sm">
          <thead class="bg-muted/50 text-xs text-muted-foreground">
            <tr>
              <th class="p-2 text-right font-medium">زمان باقی‌مانده</th>
              <th class="p-2 text-right font-medium">درخواست</th>
              <th class="p-2 text-right font-medium">کالا</th>
              <th class="p-2 text-right font-medium">تعداد</th>
              <th class="p-2 text-right font-medium">تحویل‌شده / مانده</th>
              <th class="p-2 text-right font-medium">تاریخ ثبت</th>
              <th class="p-2 text-right font-medium">موعد تحویل</th>
              <th class="p-2 text-right font-medium">وضعیت تامین</th>
              <th class="p-2 text-right font-medium">مسئول</th>
              <th class="p-2 text-right font-medium">آخرین پیگیری</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="r in rows" :key="r.item_id" class="cursor-pointer border-t hover:bg-muted/40" @click="open(r)">
              <td class="p-2"><span class="inline-block rounded-lg border-2 px-2.5 py-1 text-xs font-medium" :class="BAND[r.band]">{{ daysText(r) }}</span></td>
              <td class="p-2 tabular-nums">{{ r.request_no }}</td>
              <td class="p-2 font-medium">{{ r.item_name }}</td>
              <td class="p-2">{{ toPersianDigits(r.quantity) }} {{ r.unit }}</td>
              <td class="p-2">{{ toPersianDigits(r.delivered_quantity) }} / {{ toPersianDigits(r.remaining_quantity) }}</td>
              <td class="p-2 tabular-nums">{{ r.requested_at }}</td>
              <td class="p-2 tabular-nums">{{ r.due_date_jalali }}</td>
              <td class="p-2">{{ r.status_label }}</td>
              <td class="p-2">{{ r.responsible_name || 'بدون مسئول' }}</td>
              <td class="p-2 tabular-nums">{{ r.last_followup_at || 'ثبت نشده' }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <!-- cards (phone) -->
      <ul class="space-y-2 md:hidden">
        <li v-for="r in rows" :key="r.item_id">
          <button type="button" class="block w-full space-y-1 rounded-lg border p-3 text-start" @click="open(r)">
            <span class="flex items-center justify-between gap-2">
              <span class="font-medium">{{ r.item_name }}</span>
              <span class="shrink-0 rounded-lg border-2 px-2 py-0.5 text-xs font-medium" :class="BAND[r.band]">{{ daysText(r) }}</span>
            </span>
            <span class="block text-xs text-muted-foreground">درخواست {{ r.request_no }} · موعد {{ r.due_date_jalali }}</span>
            <span class="block text-xs text-muted-foreground">مانده {{ toPersianDigits(r.remaining_quantity) }} از {{ toPersianDigits(r.quantity) }} {{ r.unit }} · {{ r.status_label }}</span>
            <span class="block text-xs text-muted-foreground">مسئول: {{ r.responsible_name || 'بدون مسئول' }} · آخرین پیگیری: {{ r.last_followup_at || 'ثبت نشده' }}</span>
          </button>
        </li>
      </ul>
    </template>

    <Dialog :open="settingsOpen" @update:open="v => settingsOpen = v">
      <DialogContent dir="rtl" class="max-h-[90vh] overflow-y-auto max-sm:h-dvh max-sm:max-w-none max-sm:rounded-none">
        <DialogHeader><DialogTitle>تنظیمات یادآوری موعد تحویل</DialogTitle></DialogHeader>
        <div v-if="cfg" class="space-y-3 text-sm">
          <label class="flex min-h-11 items-center gap-2"><input v-model="cfg.enabled" type="checkbox" class="size-4"> سیستم یادآوری فعال باشد</label>
          <PurchasesField label="روزهای یادآوری قبل از موعد (با ویرگول جدا کنید؛ ۰ = روز موعد)">
            <Input v-model="offsetsText" dir="ltr" class="text-right" placeholder="10, 5, 3, 2, 1, 0" />
          </PurchasesField>
          <div class="grid grid-cols-2 gap-3">
            <PurchasesField label="فاصلهٔ اعلان‌های تاخیر (روز)"><Input v-model.number="cfg.overdue_every_days" type="number" min="1" max="30" /></PurchasesField>
            <PurchasesField label="ساعت اجرای بررسی روزانه (وقت تهران)"><Input v-model.number="cfg.run_hour" type="number" min="0" max="23" /></PurchasesField>
          </div>
          <label class="flex min-h-11 items-center gap-2"><input v-model="cfg.notify_managers" type="checkbox" class="size-4"> مدیر تدارکات برای موارد بحرانی و معوق هم اعلان بگیرد</label>
          <p class="text-xs text-muted-foreground">
            دریافت‌کننده، مسئول پیگیری هر کالا است (اگر مسئولی ندارد، همهٔ کاربران تدارکات). اعلان‌ها بدون نیاز به ورود کاربر و با زمان‌بندی سرور ارسال می‌شوند.
          </p>
          <p v-if="cfgError" class="text-destructive">{{ cfgError }}</p>
        </div>
        <DialogFooter>
          <Button variant="outline" class="h-11 sm:h-9" @click="settingsOpen = false">انصراف</Button>
          <Button class="h-11 sm:h-9" :disabled="saving" @click="saveSettings">ذخیره</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  </section>
</template>

<script setup lang="ts">
import { ApiError } from '~/services/backendApi'
import type { ReminderConfig, ReminderRow } from '~/utils/purchaseFlow'

const props = defineProps<{ base: string }>()
const store = usePurchaseFlowStore()
const notify = useNotify()

const rows = ref<ReminderRow[]>([])
const loading = ref(true)
const error = ref('')
const hidden = ref(false)
const critical = computed(() => rows.value.filter(r => r.critical).length)
const canSettings = computed(() => !!store.meta?.my_permissions.settings)

// colour bands: >7 days normal, 3-7 yellow, 1-2 orange, due today red, overdue red + days late
const BAND: Record<string, string> = {
  normal: 'bg-muted text-foreground',
  yellow: 'bg-yellow-100 text-yellow-900 dark:bg-yellow-500/20 dark:text-yellow-200',
  orange: 'bg-orange-100 text-orange-900 dark:bg-orange-500/20 dark:text-orange-200',
  red: 'bg-red-100 text-red-800 dark:bg-red-500/20 dark:text-red-200',
  overdue: 'bg-red-600 text-white',
}
const daysText = (r: ReminderRow) => (r.days_left > 0 ? `${toPersianDigits(r.days_left)} روز مانده` : r.days_left === 0 ? 'روز موعد تحویل' : `معوق · ${toPersianDigits(-r.days_left)} روز تاخیر`)
const open = (r: ReminderRow) => navigateTo(`${props.base}/${r.request_id}`)

async function load() {
  loading.value = true
  error.value = ''
  try { rows.value = await store.reminders() }
  catch (e) {
    // a user who may not follow deliveries simply does not get this block
    if (e instanceof ApiError && (e.status === 403 || e.status === 400)) hidden.value = true
    else error.value = 'بارگذاری یادآوری‌ها ناموفق بود.'
  }
  finally { loading.value = false }
}

const settingsOpen = ref(false)
const cfg = ref<ReminderConfig | null>(null)
const offsetsText = ref('')
const cfgError = ref('')
const saving = ref(false)
async function openSettings() {
  cfgError.value = ''
  try {
    cfg.value = await store.reminderConfig()
    offsetsText.value = cfg.value.offsets.join(', ')
    settingsOpen.value = true
  }
  catch { notify.error('بارگذاری تنظیمات ناموفق بود.') }
}
async function saveSettings() {
  if (!cfg.value) return
  const offsets = offsetsText.value.split(/[,،\s]+/).filter(Boolean).map(Number)
  if (!offsets.length || offsets.some(n => !Number.isInteger(n) || n < 0 || n > 60)) { cfgError.value = 'روزها باید عدد صحیح بین ۰ تا ۶۰ باشند.'; return }
  saving.value = true
  cfgError.value = ''
  try {
    cfg.value = await store.saveReminderConfig({ ...cfg.value, offsets })
    settingsOpen.value = false
    notify.success('تنظیمات یادآوری ذخیره شد.')
  }
  catch (e) { cfgError.value = e instanceof ApiError ? e.message : 'ذخیره انجام نشد.' }
  finally { saving.value = false }
}

onMounted(async () => { await store.loadMeta().catch(() => {}); await load() })
</script>
