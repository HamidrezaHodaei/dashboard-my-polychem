<script setup lang="ts">
import type { PortalAccount, PortalCustomerRow } from '~/composables/usePortalAdmin'
import { LEVEL_OPTIONS } from '~/composables/usePortalAdmin'

const { api, can } = usePortalAdmin()
const toast = useToast()
const { confirm } = useConfirm()

const rows = ref<PortalCustomerRow[]>([])
const total = ref(0)
const page = ref(1)
const loading = ref(false)
const q = ref('')
const hasAccount = ref('')

async function load() {
  loading.value = true
  try {
    const r = await api.customers({ page: page.value, per_page: 20, q: q.value || undefined, has_account: hasAccount.value || undefined })
    rows.value = r.items; total.value = r.total
  }
  catch (e: any) { toast.error(e.message) }
  finally { loading.value = false }
}
let timer: ReturnType<typeof setTimeout>
watch([q, hasAccount], () => { page.value = 1; clearTimeout(timer); timer = setTimeout(load, 300) })
onMounted(load)

// ── accounts of one customer ──
const open = ref(false)
const current = ref<PortalCustomerRow | null>(null)
const accounts = ref<PortalAccount[]>([])
const logs = ref<any[]>([])
async function openCustomer(c: PortalCustomerRow) {
  current.value = c; open.value = true; logs.value = []
  await reloadAccounts()
}
async function reloadAccounts() {
  if (!current.value) return
  const d = await api.customer(current.value.id)
  accounts.value = d.accounts || []
  if (can('portal.account.read')) logs.value = (await api.activity({ customer_id: current.value.id, per_page: 15 })).items
  load()
}

const form = reactive({ id: 0, username: '', password: '', first_name: '', last_name: '', email: '', phone: '', access_level: 'ORDERER', is_active: true })
const formOpen = ref(false)
const saving = ref(false)
function newAccount() {
  Object.assign(form, { id: 0, username: '', password: '', first_name: '', last_name: '', email: '', phone: '', access_level: 'ORDERER', is_active: true })
  formOpen.value = true
}
function editAccount(a: PortalAccount) {
  Object.assign(form, { id: a.id, username: a.username, password: '', first_name: a.first_name || '', last_name: a.last_name || '',
    email: a.email || '', phone: a.phone || '', access_level: a.access_level, is_active: a.is_active })
  formOpen.value = true
}
async function saveAccount() {
  if (!current.value) return
  saving.value = true
  try {
    if (form.id) {
      await api.updateAccount(form.id, { username: form.username, first_name: form.first_name, last_name: form.last_name,
        email: form.email, phone: form.phone, access_level: form.access_level, is_active: form.is_active })
    }
    else {
      await api.createAccount(current.value.id, { username: form.username, password: form.password, first_name: form.first_name,
        last_name: form.last_name, email: form.email || null, phone: form.phone || null, access_level: form.access_level })
    }
    toast.success('ذخیره شد'); formOpen.value = false; await reloadAccounts()
  }
  catch (e: any) { toast.error(e.message) }
  finally { saving.value = false }
}
async function toggle(a: PortalAccount) {
  try { await api.updateAccount(a.id, { is_active: !a.is_active }); await reloadAccounts() }
  catch (e: any) { toast.error(e.message) }
}
const pw = reactive({ id: 0, value: '' })
async function resetPw() {
  try { await api.resetPassword(pw.id, { new_password: pw.value }); toast.success('رمز عبور تغییر کرد؛ نشست‌های قبلی این کاربر بسته شد.'); pw.id = 0; pw.value = ''; await reloadAccounts() }
  catch (e: any) { toast.error(e.message) }
}
async function unlock(a: PortalAccount) {
  try { await api.unlock(a.id); toast.success('قفل حساب باز شد'); await reloadAccounts() } catch (e: any) { toast.error(e.message) }
}
async function remove(a: PortalAccount) {
  if (!await confirm({ title: 'حذف حساب کاربری', description: `حساب «${a.username}» حذف شود؟ این کاربر دیگر نمی‌تواند وارد پرتال شود.`, tone: 'danger', confirmLabel: 'حذف' })) return
  try { await api.deleteAccount(a.id); await reloadAccounts() } catch (e: any) { toast.error(e.message) }
}
</script>

<template>
  <Card class="overflow-hidden py-0 shadow-none">
    <div class="flex flex-wrap items-center gap-3 border-b p-4">
      <Input v-model="q" class="max-w-xs" placeholder="جستجوی نام شرکت یا کد/شناسه ملی" />
      <select v-model="hasAccount" class="h-9 rounded-md border bg-background px-3 text-sm">
        <option value="">همه مشتریان</option>
        <option value="true">دارای پرتال</option>
        <option value="false">بدون پرتال</option>
      </select>
      <span class="text-xs text-muted-foreground">مشتریان از «بانک اطلاعات مشتریان» خوانده می‌شوند.</span>
    </div>
    <div class="overflow-x-auto">
      <table v-if="rows.length" class="w-full text-sm">
        <thead class="bg-muted/40 text-xs text-muted-foreground">
          <tr><th class="p-3 text-right">مشتری</th><th class="p-3 text-right">شناسه ملی</th><th class="p-3 text-right">حساب‌ها</th><th class="p-3 text-right">آخرین ورود</th><th class="p-3" /></tr>
        </thead>
        <tbody>
          <tr v-for="c in rows" :key="c.id" class="border-t">
            <td class="p-3 font-medium">{{ c.name }}</td>
            <td class="p-3">{{ c.national_id || '—' }}</td>
            <td class="p-3">{{ c.accounts_count ? `${c.active_accounts} فعال از ${c.accounts_count}` : 'بدون پرتال' }}</td>
            <td class="p-3">{{ c.last_login_jalali || '—' }}</td>
            <td class="p-3 text-left"><Button size="sm" variant="outline" @click="openCustomer(c)">مدیریت حساب‌ها</Button></td>
          </tr>
        </tbody>
      </table>
      <div v-else class="p-8 text-center text-sm text-muted-foreground">{{ loading ? 'در حال بارگذاری…' : 'مشتری‌ای پیدا نشد.' }}</div>
    </div>
    <NumberedPagination :page="page" :page-size="20" :total="total" :loading="loading" @update:page="(p: number) => { page = p; load() }" />
  </Card>

  <AppModal v-model="open" :title="`حساب‌های پرتال — ${current?.name || ''}`" size="lg">
    <div class="space-y-4">
      <div class="flex justify-end">
        <Button v-if="can('portal.account.create')" size="sm" @click="newAccount">حساب جدید</Button>
      </div>
      <div v-if="!accounts.length" class="rounded-lg border p-6 text-center text-sm text-muted-foreground">
        این مشتری هنوز پرتالی ندارد. برای دادن دسترسی یک حساب بسازید.
      </div>
      <div v-for="a in accounts" :key="a.id" class="rounded-lg border p-3">
        <div class="flex flex-wrap items-center justify-between gap-2">
          <div>
            <div class="font-medium">{{ a.username }} <span class="text-xs text-muted-foreground">{{ a.full_name }}</span></div>
            <div class="text-xs text-muted-foreground">
              {{ a.access_level_label }} · آخرین ورود: {{ a.last_login_jalali || 'هرگز' }}
              <span v-if="a.locked" class="text-destructive"> · قفل شده</span>
              <span v-if="!a.is_active" class="text-destructive"> · غیرفعال</span>
            </div>
          </div>
          <div v-if="can('portal.account.update') || can('portal.account.delete')" class="flex flex-wrap gap-1">
            <Button v-if="can('portal.account.update')" size="sm" variant="outline" @click="editAccount(a)">ویرایش</Button>
            <Button v-if="can('portal.account.update')" size="sm" variant="outline" @click="toggle(a)">{{ a.is_active ? 'غیرفعال‌سازی' : 'فعال‌سازی' }}</Button>
            <Button v-if="can('portal.account.update')" size="sm" variant="outline" @click="pw.id = a.id">رمز جدید</Button>
            <Button v-if="a.locked && can('portal.account.update')" size="sm" variant="outline" @click="unlock(a)">باز کردن قفل</Button>
            <Button v-if="can('portal.account.delete')" size="sm" variant="destructive" @click="remove(a)">حذف</Button>
          </div>
        </div>
        <div v-if="pw.id === a.id" class="mt-3 flex gap-2">
          <Input v-model="pw.value" type="text" placeholder="رمز جدید (حداقل ۸ نویسه)" />
          <Button size="sm" :disabled="pw.value.length < 8" @click="resetPw">ثبت</Button>
          <Button size="sm" variant="ghost" @click="pw.id = 0">انصراف</Button>
        </div>
      </div>

      <div v-if="logs.length">
        <h4 class="mb-2 text-sm font-semibold">آخرین فعالیت‌ها</h4>
        <ul class="max-h-48 space-y-1 overflow-y-auto text-xs">
          <li v-for="l in logs" :key="l.id" class="flex justify-between gap-2 rounded border px-2 py-1" :class="l.success ? '' : 'border-destructive/40'">
            <span>{{ l.username }} — {{ l.label }}</span><span class="text-muted-foreground">{{ l.time }} · {{ l.ip_address }}</span>
          </li>
        </ul>
      </div>
    </div>
  </AppModal>

  <AppModal v-model="formOpen" :title="form.id ? 'ویرایش حساب' : 'حساب جدید'">
    <form class="grid gap-3 sm:grid-cols-2" @submit.prevent="saveAccount">
      <AppInput v-model="form.username" label="نام کاربری" required />
      <AppInput v-if="!form.id" v-model="form.password" label="رمز عبور (حداقل ۸ نویسه)" required />
      <AppInput v-model="form.first_name" label="نام" />
      <AppInput v-model="form.last_name" label="نام خانوادگی" />
      <AppInput v-model="form.email" label="ایمیل" />
      <AppInput v-model="form.phone" label="موبایل" />
      <AppSelect v-model="form.access_level" label="سطح دسترسی" :options="LEVEL_OPTIONS" />
      <label v-if="form.id" class="flex items-center gap-2 pt-6 text-sm"><input v-model="form.is_active" type="checkbox"> حساب فعال باشد</label>
      <div class="flex justify-end gap-2 sm:col-span-2">
        <Button type="button" variant="outline" @click="formOpen = false">انصراف</Button>
        <Button type="submit" :disabled="saving">ذخیره</Button>
      </div>
    </form>
  </AppModal>
</template>
