<script setup lang="ts">
import { PRIORITY_LABELS, TICKET_CATEGORY_LABELS, TICKET_STATUS_LABELS } from '~/composables/usePortalAdmin'

const { api, can } = usePortalAdmin()
const toast = useToast()
const rows = ref<any[]>([]); const total = ref(0); const page = ref(1); const loading = ref(false)
const status = ref(''); const q = ref('')
async function load() {
  loading.value = true
  try { const r = await api.tickets({ page: page.value, per_page: 20, status: status.value || undefined, q: q.value || undefined }); rows.value = r.items; total.value = r.total }
  catch (e: any) { toast.error(e.message) } finally { loading.value = false }
}
let t: ReturnType<typeof setTimeout>
watch([status, q], () => { page.value = 1; clearTimeout(t); t = setTimeout(load, 300) })
onMounted(load)

const open = ref(false); const tk = ref<any>(null); const reply = ref('')
async function show(id: number) { tk.value = await api.ticket(id); reply.value = ''; open.value = true }
async function send() {
  try { tk.value = await api.replyTicket(tk.value.id, reply.value); reply.value = ''; load() } catch (e: any) { toast.error(e.message) }
}
async function setStatus(s: string) {
  try { tk.value = await api.setTicketStatus(tk.value.id, s); load() } catch (e: any) { toast.error(e.message) }
}
</script>

<template>
  <Card class="overflow-hidden py-0 shadow-none">
    <div class="flex flex-wrap items-center gap-3 border-b p-4">
      <Input v-model="q" class="max-w-xs" placeholder="شماره یا عنوان تیکت" />
      <select v-model="status" class="h-9 rounded-md border bg-background px-3 text-sm">
        <option value="">همهٔ وضعیت‌ها</option>
        <option v-for="(l, k) in TICKET_STATUS_LABELS" :key="k" :value="k">{{ l }}</option>
      </select>
    </div>
    <div class="overflow-x-auto">
      <table v-if="rows.length" class="w-full text-sm">
        <thead class="bg-muted/40 text-xs text-muted-foreground"><tr><th class="p-3 text-right">شماره</th><th class="p-3 text-right">مشتری</th><th class="p-3 text-right">عنوان</th><th class="p-3 text-right">دسته</th><th class="p-3 text-right">اولویت</th><th class="p-3 text-right">وضعیت</th><th class="p-3 text-right">تاریخ</th><th class="p-3" /></tr></thead>
        <tbody>
          <tr v-for="r in rows" :key="r.id" class="border-t">
            <td class="p-3">{{ r.ticket_number }}</td><td class="p-3">{{ r.company_name }}</td><td class="p-3">{{ r.title }}</td>
            <td class="p-3">{{ TICKET_CATEGORY_LABELS[r.category] }}</td><td class="p-3">{{ PRIORITY_LABELS[r.priority] }}</td>
            <td class="p-3">{{ TICKET_STATUS_LABELS[r.status] }}</td><td class="p-3">{{ r.created_jalali }}</td>
            <td class="p-3 text-left"><Button size="sm" variant="outline" @click="show(r.id)">باز کردن</Button></td>
          </tr>
        </tbody>
      </table>
      <div v-else class="p-8 text-center text-sm text-muted-foreground">{{ loading ? 'در حال بارگذاری…' : 'تیکتی ثبت نشده است.' }}</div>
    </div>
    <NumberedPagination :page="page" :page-size="20" :total="total" :loading="loading" @update:page="(p: number) => { page = p; load() }" />
  </Card>

  <AppModal v-model="open" :title="`${tk?.ticket_number || ''} — ${tk?.title || ''}`" size="lg">
    <div v-if="tk" class="space-y-3 text-sm">
      <div class="text-xs text-muted-foreground">{{ tk.company_name }} · {{ TICKET_CATEGORY_LABELS[tk.category] }} · {{ PRIORITY_LABELS[tk.priority] }} · {{ TICKET_STATUS_LABELS[tk.status] }}</div>
      <div class="max-h-80 space-y-2 overflow-y-auto">
        <div v-for="m in tk.messages" :key="m.id" class="rounded-lg border p-3" :class="m.sender_type === 'admin' ? 'bg-primary/5' : ''">
          <div class="mb-1 text-xs text-muted-foreground">{{ m.sender_type === 'admin' ? 'پشتیبانی' : 'مشتری' }} — {{ m.sender_name }} · {{ m.time }}</div>
          <div class="whitespace-pre-wrap">{{ m.message }}</div>
        </div>
      </div>
      <div v-if="tk.files?.length" class="text-xs">پیوست‌ها: {{ tk.files.map((x: any) => x.original_name).join('، ') }}</div>
      <template v-if="can('portal.ticket.update')">
        <textarea v-model="reply" rows="3" class="w-full rounded-md border bg-background p-2" placeholder="پاسخ به مشتری…" :disabled="['closed','resolved'].includes(tk.status)" />
        <div class="flex flex-wrap justify-between gap-2">
          <Button :disabled="!reply.trim() || ['closed','resolved'].includes(tk.status)" @click="send">ارسال پاسخ</Button>
          <Button v-if="!['closed', 'resolved'].includes(tk.status)" variant="outline" @click="setStatus('resolved')">حل شد</Button>
          <Button v-if="tk.status !== 'closed'" variant="outline" @click="setStatus('closed')">بستن تیکت</Button>
          <Button v-if="['closed', 'resolved'].includes(tk.status)" variant="outline" @click="setStatus('open')">بازگشایی</Button>
        </div>
      </template>
    </div>
  </AppModal>
</template>
