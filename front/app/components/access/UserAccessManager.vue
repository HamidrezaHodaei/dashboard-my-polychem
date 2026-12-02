<script setup lang="ts">
// مدیریت دسترسی کاربران: نمایش سادهٔ مجوزها در گروه‌های قابل‌فهم، با کلید روشن/خاموش و منبع هر دسترسی.
// وضعیت ویرایش (draft) از والد می‌آید؛ ذخیره، بازنشانی و بازگرداندن به نقش‌ها را والد انجام می‌دهد
// و محاسبهٔ دسترسی نهایی همچنان فقط در سرور انجام می‌شود.

import type { MatrixCellMeta, MatrixDraft, MatrixModule } from '~/types/access'
import { actionText, FALLBACK_GROUP, GROUPS, groupOf, orderedActions, sectionText } from '~/utils/permissionCatalog'
import type { GroupText } from '~/utils/permissionCatalog'

const props = defineProps<{
  userName: string
  unitName: string
  roleNames: string[]
  modules: MatrixModule[]
  meta: Record<string, Record<string, MatrixCellMeta>>
  original: MatrixDraft
  modelValue: MatrixDraft
  /** فقط‌خواندنی (مثلاً خود کاربر یا نداشتن اجازهٔ تغییر) */
  disabled?: boolean
  disabledReason?: string
  saving?: boolean
}>()
const emit = defineEmits<{
  'update:modelValue': [value: MatrixDraft]
  'save': []
  'discard': []
  'reset-to-roles': []
}>()

type StatusKind = 'role' | 'direct' | 'blocked' | 'none' | 'pending'
interface Item {
  action: string
  label: string
  hint: string
  checked: boolean
  saved: boolean
  changed: boolean
  direct: boolean
  status: { kind: StatusKind, text: string }
}
interface SectionView { key: string, title: string, description: string, items: Item[], total: number, activeCount: number }
interface GroupView { group: GroupText, sections: SectionView[], total: number, activeCount: number }

const fa = (n: number) => n.toLocaleString('fa-IR')
// یکسان‌سازی حروف عربی/فارسی و حذف نیم‌فاصله برای جست‌وجوی مطمئن
const norm = (s: string) => [...s.replace(/ي/g, 'ی').replace(/ك/g, 'ک').toLowerCase()]
  .filter(ch => ch.charCodeAt(0) !== 0x200C && !(ch.charCodeAt(0) >= 0x064B && ch.charCodeAt(0) <= 0x065F))
  .join('')
  .trim()

const rolesText = (m?: MatrixCellMeta) => (m?.role_names?.length ? m.role_names.map(n => `«${n}»`).join('، ') : 'سازمانی')

function statusOf(meta: MatrixCellMeta | undefined, desired: boolean, saved: boolean): { kind: StatusKind, text: string } {
  const m = meta || {}
  if (desired !== saved) {
    if (desired) {
      return m.from_role
        ? { kind: 'pending', text: `پس از ذخیره: از طریق نقش ${rolesText(m)} فعال می‌شود` }
        : { kind: 'pending', text: 'پس از ذخیره: به‌صورت دسترسی مستقیم برای این کاربر فعال می‌شود' }
    }
    return m.from_role
      ? { kind: 'pending', text: 'پس از ذخیره: فقط برای این کاربر غیرفعال می‌شود (خود نقش تغییر نمی‌کند)' }
      : { kind: 'pending', text: 'پس از ذخیره: بدون دسترسی می‌شود' }
  }
  if (saved) {
    if (m.direct === 'ALLOW' && !m.from_role) return { kind: 'direct', text: 'دسترسی مستقیم' }
    if (m.direct === 'ALLOW') return { kind: 'direct', text: `مستقیم و از طریق نقش ${rolesText(m)}` }
    return { kind: 'role', text: `از طریق نقش ${rolesText(m)}` }
  }
  if (m.direct === 'DENY') {
    return m.from_role
      ? { kind: 'blocked', text: `برای این کاربر غیرفعال شده (نقش ${rolesText(m)} آن را می‌دهد)` }
      : { kind: 'blocked', text: 'برای این کاربر مسدود شده' }
  }
  return { kind: 'none', text: 'بدون دسترسی' }
}

// ---------- آمار بالای صفحه (بر پایهٔ وضعیت ذخیره‌شده)
const totalCells = computed(() => props.modules.reduce((n, m) => n + m.actions.length, 0))
const activeCells = computed(() => Object.values(props.original).reduce((n, a) => n + Object.values(a).filter(Boolean).length, 0))
const sectionsWithAccess = computed(() => props.modules.filter(m => Object.values(props.original[m.key] || {}).some(Boolean)).length)
const hasOverrides = computed(() => props.modules.some(m => m.actions.some(a => !!props.meta[m.key]?.[a]?.direct)))

// ---------- جست‌وجو و فیلتر
const search = ref('')
const onlyActive = ref(false)
const onlyDirect = ref(false)
const forceOpen = computed(() => !!search.value.trim() || onlyActive.value || onlyDirect.value)
const openIds = ref<Set<string>>(new Set())
const allGroupIds = computed(() => [...GROUPS.map(g => g.id), FALLBACK_GROUP.id])
const isOpen = (id: string) => forceOpen.value || openIds.value.has(id)
function toggleGroup(id: string, open: boolean) {
  const next = new Set(openIds.value)
  if (open) next.add(id)
  else next.delete(id)
  openIds.value = next
}
const allOpen = computed(() => allGroupIds.value.every(id => openIds.value.has(id)))
function toggleAll() {
  openIds.value = allOpen.value ? new Set() : new Set(allGroupIds.value)
}

function buildSection(m: MatrixModule, filtered: boolean): SectionView | null {
  const text = sectionText(m.key)
  const q = norm(search.value)
  const titleHit = !q || norm(`${text.title} ${text.description}`).includes(q)
  const all: Item[] = orderedActions(m.key, m.actions).map((action) => {
    const t = actionText(m.key, action)
    const checked = !!props.modelValue[m.key]?.[action]
    const saved = !!props.original[m.key]?.[action]
    const cellMeta = props.meta[m.key]?.[action]
    return {
      action, label: t.label, hint: t.hint, checked, saved, changed: checked !== saved,
      direct: cellMeta?.direct === 'ALLOW',
      status: statusOf(cellMeta, checked, saved),
    }
  })
  const items = filtered
    ? all.filter(i =>
        (titleHit || norm(`${i.label} ${i.hint}`).includes(q))
        && (!onlyActive.value || i.checked)
        && (!onlyDirect.value || i.direct),
      )
    : all
  if (filtered && !items.length) return null
  return {
    key: m.key, title: text.title, description: text.description, items,
    total: all.length, activeCount: all.filter(i => i.checked).length,
  }
}

const groupViews = computed<GroupView[]>(() => {
  const byGroup = new Map<string, MatrixModule[]>()
  for (const m of props.modules) {
    const id = groupOf(m.key).id
    byGroup.set(id, [...(byGroup.get(id) || []), m])
  }
  const out: GroupView[] = []
  for (const group of [...GROUPS, FALLBACK_GROUP]) {
    const mods = byGroup.get(group.id) || []
    // ترتیب بخش‌ها مطابق کاتالوگ
    mods.sort((a, b) => group.sections.indexOf(a.key) - group.sections.indexOf(b.key))
    const sections = mods.map(m => buildSection(m, true)).filter((s): s is SectionView => !!s)
    if (!sections.length) continue
    const full = mods.map(m => buildSection(m, false)!).filter(Boolean)
    out.push({
      group, sections,
      total: full.reduce((n, s) => n + s.total, 0),
      activeCount: full.reduce((n, s) => n + s.activeCount, 0),
    })
  }
  return out
})

// ---------- تغییر دادن
function setCell(moduleKey: string, action: string, value: boolean) {
  if (props.disabled) return
  emit('update:modelValue', { ...props.modelValue, [moduleKey]: { ...props.modelValue[moduleKey], [action]: value } })
}

const bulk = reactive<{ open: boolean, moduleKey: string, value: boolean }>({ open: false, moduleKey: '', value: true })
const bulkTitle = computed(() => sectionText(bulk.moduleKey).title)
const bulkChanges = computed(() => {
  const m = props.modules.find(x => x.key === bulk.moduleKey)
  if (!m) return []
  return orderedActions(m.key, m.actions)
    .filter(a => !!props.modelValue[m.key]?.[a] !== bulk.value)
    .map(a => actionText(m.key, a).label)
})
function askBulk(moduleKey: string, value: boolean) {
  Object.assign(bulk, { open: true, moduleKey, value })
}
function applyBulk() {
  const m = props.modules.find(x => x.key === bulk.moduleKey)
  if (m) {
    emit('update:modelValue', {
      ...props.modelValue,
      [m.key]: { ...props.modelValue[m.key], ...Object.fromEntries(m.actions.map(a => [a, bulk.value])) },
    })
  }
  bulk.open = false
}
const canBulk = (s: SectionView, value: boolean) => s.items.length > 0 && !props.disabled
  && (value ? s.activeCount < s.total : s.activeCount > 0)

// ---------- مرور تغییرات قبل از ذخیره
const reviewOpen = ref(false)
interface ChangeLine { section: string, label: string, to: boolean, note: string }
const changes = computed<ChangeLine[]>(() => {
  const out: ChangeLine[] = []
  for (const m of props.modules) {
    for (const action of orderedActions(m.key, m.actions)) {
      const now = !!props.modelValue[m.key]?.[action]
      if (now === !!props.original[m.key]?.[action]) continue
      out.push({
        section: sectionText(m.key).title,
        label: actionText(m.key, action).label,
        to: now,
        note: statusOf(props.meta[m.key]?.[action], now, !now).text.replace('پس از ذخیره: ', ''),
      })
    }
  }
  return out
})
const changeCount = computed(() => changes.value.length)
function confirmSave() {
  reviewOpen.value = false
  emit('save')
}

// ---------- بازگرداندن به وضعیت نقش‌ها
const resetOpen = ref(false)
const resetEffects = computed(() => {
  const out: { section: string, label: string, to: boolean }[] = []
  for (const m of props.modules) {
    for (const action of orderedActions(m.key, m.actions)) {
      const cell = props.meta[m.key]?.[action]
      const roleState = !!cell?.from_role
      if (roleState !== !!props.original[m.key]?.[action]) {
        out.push({ section: sectionText(m.key).title, label: actionText(m.key, action).label, to: roleState })
      }
    }
  }
  return out
})
function confirmReset() {
  resetOpen.value = false
  emit('reset-to-roles')
}

const STATUS_CLASS: Record<StatusKind, string> = {
  role: 'border-border bg-muted text-foreground',
  direct: 'border-primary bg-primary/20 text-foreground',
  blocked: 'border-destructive/40 bg-destructive/10 text-destructive',
  none: 'border-transparent bg-transparent text-muted-foreground',
  pending: 'border-dashed border-foreground/40 bg-transparent text-foreground',
}
</script>

<template>
  <div
    dir="rtl"
    class="space-y-5"
  >
    <!-- عنوان و توضیح -->
    <div>
      <h2 class="text-xl font-semibold">
        مدیریت دسترسی کاربران
      </h2>
      <p class="mt-1 text-sm leading-7 text-muted-foreground">
        در این قسمت می‌توانید مشخص کنید هر کاربر در بخش‌های مختلف پرتال چه امکاناتی داشته باشد؛ مانند مشاهده اطلاعات، ثبت درخواست، ویرایش، حذف و تأیید.
      </p>
    </div>

    <!-- خلاصهٔ کاربر -->
    <dl class="grid grid-cols-2 gap-px overflow-hidden rounded-md border bg-border lg:grid-cols-5">
      <div class="bg-background p-4">
        <dt class="text-xs text-muted-foreground">
          نام و نام خانوادگی
        </dt>
        <dd class="mt-1 font-medium">
          {{ userName }}
        </dd>
      </div>
      <div class="bg-background p-4">
        <dt class="text-xs text-muted-foreground">
          واحد سازمانی
        </dt>
        <dd class="mt-1 font-medium">
          {{ unitName }}
        </dd>
      </div>
      <div class="col-span-2 bg-background p-4 lg:col-span-1">
        <dt class="text-xs text-muted-foreground">
          سمت یا نقش سازمانی
        </dt>
        <dd class="mt-1 font-medium">
          {{ roleNames.length ? roleNames.join('، ') : 'بدون نقش' }}
        </dd>
      </div>
      <div class="bg-background p-4">
        <dt class="text-xs text-muted-foreground">
          دسترسی‌های فعال
        </dt>
        <dd class="mt-1 font-medium">
          {{ fa(activeCells) }} <span class="text-xs font-normal text-muted-foreground">از {{ fa(totalCells) }}</span>
        </dd>
      </div>
      <div class="bg-background p-4">
        <dt class="text-xs text-muted-foreground">
          بخش‌های دارای دسترسی
        </dt>
        <dd class="mt-1 font-medium">
          {{ fa(sectionsWithAccess) }} <span class="text-xs font-normal text-muted-foreground">از {{ fa(modules.length) }}</span>
        </dd>
      </div>
    </dl>

    <div
      v-if="disabled && disabledReason"
      class="rounded-md border border-primary bg-primary/10 px-4 py-3 text-sm"
    >
      {{ disabledReason }}
    </div>

    <!-- راهنمای وضعیت‌ها -->
    <ul class="grid gap-2 text-xs text-muted-foreground sm:grid-cols-2 lg:grid-cols-4">
      <li><span class="font-medium text-foreground">از طریق نقش:</span> به دلیل نقش سازمانی کاربر فعال است.</li>
      <li><span class="font-medium text-foreground">دسترسی مستقیم:</span> فقط برای همین کاربر تعریف شده است.</li>
      <li><span class="font-medium text-foreground">بدون دسترسی:</span> از هیچ‌کدام از این دو راه مجوز ندارد.</li>
      <li><span class="font-medium text-foreground">غیرفعال برای این کاربر:</span> نقش آن را می‌دهد، اما برای او بسته شده است.</li>
    </ul>

    <!-- ابزارها -->
    <div class="flex flex-col gap-3 rounded-md border bg-muted/40 p-3 lg:flex-row lg:items-center">
      <Input
        v-model="search"
        type="search"
        class="bg-background lg:max-w-xs"
        placeholder="جست‌وجوی بخش یا امکانات…"
        aria-label="جست‌وجوی بخش یا امکانات"
      />
      <div class="flex flex-wrap items-center gap-x-5 gap-y-2 text-sm">
        <label class="flex cursor-pointer items-center gap-2">
          <Switch
            v-model="onlyActive"
            aria-label="فقط مجوزهای فعال"
          />
          فقط مجوزهای فعال
        </label>
        <label class="flex cursor-pointer items-center gap-2">
          <Switch
            v-model="onlyDirect"
            aria-label="فقط مجوزهای مستقیم"
          />
          فقط مجوزهای مستقیم
        </label>
      </div>
      <div class="flex flex-wrap gap-2 lg:ms-auto">
        <Button
          variant="outline"
          size="sm"
          :disabled="forceOpen"
          @click="toggleAll"
        >
          {{ allOpen ? 'بستن همه دسته‌ها' : 'باز کردن همه دسته‌ها' }}
        </Button>
        <Button
          v-if="!disabled"
          variant="outline"
          size="sm"
          :disabled="!hasOverrides || saving"
          title="دسترسی‌هایی که مستقیم برای این کاربر اضافه یا حذف شده برداشته می‌شود و فقط دسترسی نقش‌ها می‌ماند."
          @click="resetOpen = true"
        >
          بازگرداندن به وضعیت نقش‌ها
        </Button>
      </div>
    </div>

    <!-- گروه‌ها -->
    <div
      v-if="!groupViews.length"
      class="rounded-md border border-dashed p-8 text-center text-sm text-muted-foreground"
    >
      موردی پیدا نشد. عبارت جست‌وجو یا فیلترها را تغییر دهید.
    </div>

    <Collapsible
      v-for="gv in groupViews"
      :key="gv.group.id"
      :open="isOpen(gv.group.id)"
      class="overflow-hidden rounded-md border bg-background"
      @update:open="toggleGroup(gv.group.id, $event)"
    >
      <CollapsibleTrigger as-child>
        <button
          type="button"
          class="flex w-full items-center justify-between gap-3 bg-muted/40 px-4 py-3 text-start hover:bg-muted"
          :aria-expanded="isOpen(gv.group.id)"
        >
          <span>
            <span class="block font-semibold">{{ gv.group.title }}</span>
            <span class="mt-0.5 block text-xs text-muted-foreground">{{ gv.group.description }}</span>
          </span>
          <span class="flex shrink-0 items-center gap-3">
            <span class="text-xs text-muted-foreground">{{ fa(gv.activeCount) }} از {{ fa(gv.total) }} فعال</span>
            <Icon
              name="lucide:chevron-down"
              class="size-4 transition-transform"
              :class="isOpen(gv.group.id) ? 'rotate-180' : ''"
            />
          </span>
        </button>
      </CollapsibleTrigger>

      <CollapsibleContent>
        <section
          v-for="s in gv.sections"
          :key="s.key"
          class="border-t px-4 py-4"
        >
          <div class="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between">
            <div>
              <h3 class="font-medium">
                {{ s.title }}
                <span class="ms-1 text-xs font-normal text-muted-foreground">({{ fa(s.activeCount) }} از {{ fa(s.total) }} فعال)</span>
              </h3>
              <p class="mt-0.5 text-xs text-muted-foreground">
                {{ s.description }}
              </p>
            </div>
            <div
              v-if="!disabled"
              class="flex shrink-0 gap-2"
            >
              <Button
                variant="outline"
                size="sm"
                :disabled="!canBulk(s, true)"
                @click="askBulk(s.key, true)"
              >
                فعال‌کردن همه
              </Button>
              <Button
                variant="outline"
                size="sm"
                :disabled="!canBulk(s, false)"
                @click="askBulk(s.key, false)"
              >
                غیرفعال‌کردن همه
              </Button>
            </div>
          </div>

          <ul class="mt-3 grid gap-x-8 md:grid-cols-2">
            <li
              v-for="i in s.items"
              :key="i.action"
              class="flex items-start gap-3 border-t py-3 ps-3"
              :class="i.changed ? 'border-s-2 border-s-primary bg-primary/10' : ''"
            >
              <Switch
                :id="`perm-${s.key}-${i.action}`"
                class="mt-0.5"
                :model-value="i.checked"
                :disabled="disabled"
                :aria-label="`${s.title} — ${i.label}`"
                @update:model-value="setCell(s.key, i.action, $event === true)"
              />
              <label
                :for="`perm-${s.key}-${i.action}`"
                class="min-w-0 flex-1 cursor-pointer"
              >
                <span class="block text-sm font-medium">{{ i.label }}</span>
                <span class="mt-0.5 block text-xs leading-5 text-muted-foreground">{{ i.hint }}</span>
                <span
                  class="mt-1.5 inline-block rounded-sm border px-2 py-0.5 text-xs"
                  :class="STATUS_CLASS[i.status.kind]"
                >{{ i.status.text }}</span>
              </label>
            </li>
          </ul>
        </section>
      </CollapsibleContent>
    </Collapsible>

    <!-- نوار ذخیره: همیشه در دسترس -->
    <div
      v-if="!disabled"
      class="sticky bottom-0 z-20 -mx-4 border-t bg-background px-4 py-3 shadow-[0_-2px_8px_rgba(0,0,0,0.06)] sm:mx-0 sm:rounded-md sm:border"
    >
      <div class="flex flex-wrap items-center justify-between gap-3">
        <p
          class="text-sm"
          :class="changeCount ? 'font-medium' : 'text-muted-foreground'"
        >
          {{ changeCount ? `${fa(changeCount)} تغییر ذخیره‌نشده` : 'تغییری انجام نشده است.' }}
        </p>
        <div class="flex gap-2">
          <Button
            variant="outline"
            :disabled="!changeCount || saving"
            @click="emit('discard')"
          >
            انصراف از تغییرات
          </Button>
          <Button
            :disabled="!changeCount || saving"
            @click="reviewOpen = true"
          >
            {{ saving ? 'در حال ذخیره…' : 'بررسی و ذخیره تغییرات' }}
          </Button>
        </div>
      </div>
    </div>

    <!-- تأیید فعال/غیرفعال‌سازی گروهی -->
    <AccessConfirm
      v-model:open="bulk.open"
      :title="bulk.value ? `فعال‌کردن همهٔ امکانات «${bulkTitle}»؟` : `غیرفعال‌کردن همهٔ امکانات «${bulkTitle}»؟`"
      :description="bulk.value
        ? 'موارد زیر برای این کاربر روشن می‌شود. تا زمانی که ذخیره نکنید اثری ندارد.'
        : 'موارد زیر برای این کاربر خاموش می‌شود. تا زمانی که ذخیره نکنید اثری ندارد.'"
      :confirm-label="bulk.value ? 'فعال‌کردن' : 'غیرفعال‌کردن'"
      :tone="bulk.value ? 'default' : 'danger'"
      @confirm="applyBulk"
    >
      <ul class="max-h-64 list-disc space-y-1 overflow-y-auto ps-5 text-sm">
        <li
          v-for="l in bulkChanges"
          :key="l"
        >
          {{ l }}
        </li>
      </ul>
    </AccessConfirm>

    <!-- مرور تغییرات قبل از ذخیره -->
    <AccessConfirm
      v-model:open="reviewOpen"
      title="مرور تغییرات پیش از ذخیره"
      description="دسترسی‌های زیر برای این کاربر تغییر می‌کند. خود نقش‌ها هیچ تغییری نمی‌کنند."
      confirm-label="ذخیرهٔ تغییرات"
      :loading="saving"
      @confirm="confirmSave"
    >
      <ul class="max-h-72 space-y-2 overflow-y-auto text-sm">
        <li
          v-for="(c, idx) in changes"
          :key="idx"
          class="border-s-2 ps-3"
          :class="c.to ? 'border-s-primary' : 'border-s-destructive'"
        >
          <span class="font-medium">{{ c.section }} — {{ c.label }}</span>
          <span class="block text-xs text-muted-foreground">
            {{ c.to ? 'فعال می‌شود' : 'غیرفعال می‌شود' }}؛ {{ c.note }}
          </span>
        </li>
      </ul>
    </AccessConfirm>

    <!-- بازگرداندن به نقش‌ها -->
    <AccessConfirm
      v-model:open="resetOpen"
      title="بازگرداندن به وضعیت نقش‌ها؟"
      description="همهٔ دسترسی‌هایی که مستقیماً برای این کاربر اضافه یا حذف شده برداشته می‌شود و دسترسی او فقط از نقش‌هایش خواهد بود. خود نقش‌ها تغییر نمی‌کنند و تغییرات ذخیره‌نشدهٔ همین صفحه از بین می‌رود."
      confirm-label="بازگرداندن"
      tone="danger"
      :loading="saving"
      @confirm="confirmReset"
    >
      <p
        v-if="!resetEffects.length"
        class="text-sm text-muted-foreground"
      >
        دسترسی نهایی کاربر تغییری نمی‌کند؛ فقط تنظیمات مستقیم اضافه برداشته می‌شود.
      </p>
      <ul
        v-else
        class="max-h-64 space-y-1 overflow-y-auto text-sm"
      >
        <li
          v-for="(r, idx) in resetEffects"
          :key="idx"
        >
          <span class="font-medium">{{ r.section }} — {{ r.label }}:</span>
          {{ r.to ? 'از طریق نقش فعال می‌شود' : 'غیرفعال می‌شود' }}
        </li>
      </ul>
    </AccessConfirm>
  </div>
</template>
