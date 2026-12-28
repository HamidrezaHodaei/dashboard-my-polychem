<!-- <PurchasesFlowDetail :request @updated="r => ..." @edit /> : one request with EVERY item on its own.
     What shows up per item is decided by the backend (`item.can.*`, `my_actions.*`), so each unit only gets its own
     operations: warehouse (receipt / delivered), procurement (supply place, quotations, shipping), manager (approve /
     return), finance (payment). Prices are not sent to a user without access, so nothing is hidden only in the UI. -->
<template>
  <div class="space-y-6">
    <div class="flex flex-wrap items-start justify-between gap-3">
      <div class="space-y-2">
        <div class="flex flex-wrap items-center gap-2">
          <h1 class="text-2xl font-semibold" dir="ltr">{{ request.request_no }}</h1>
          <PurchasesFlowBadge kind="request" :value="request.status" :label="request.status_label" />
        </div>
        <div class="flex flex-wrap gap-x-6 gap-y-1 text-sm text-muted-foreground">
          <span>واحد متقاضی: <b class="text-foreground">{{ request.requester_unit }}</b></span>
          <span>درخواست‌کننده: <b class="text-foreground">{{ request.requester_name }}</b></span>
          <span>تاریخ درخواست: <b class="text-foreground">{{ request.request_date_jalali }}</b></span>
          <span v-if="request.registered_at">ثبت در سامانه: <b class="text-foreground">{{ request.registered_at }}</b></span>
          <span>تاریخ نیاز: <b class="text-foreground">{{ request.required_date_jalali }}</b></span>
        </div>
      </div>
      <div class="flex flex-wrap gap-2">
        <Button v-if="request.my_actions.can_edit" size="sm" class="gap-2" @click="emit('edit')"><Icon name="lucide:pencil" class="size-4" />اصلاح و ارسال مجدد</Button>
        <Button v-if="request.my_actions.can_finance_return" size="sm" class="gap-2" :disabled="busy" @click="handBack"><Icon name="lucide:undo-2" class="size-4" />ارجاع به تدارکات</Button>
        <Button v-if="request.my_actions.can_request_change" variant="outline" size="sm" :disabled="busy" @click="changeOpen = true">درخواست تغییر اطلاعات</Button>
        <Button v-if="request.my_actions.can_decide_change" size="sm" :disabled="busy" @click="openDecide">بررسی درخواست تغییر</Button>
        <Button v-if="request.my_actions.can_delete" variant="outline" size="sm" class="text-destructive" :disabled="busy" @click="removeRequest">حذف درخواست</Button>
        <Button v-if="readyToSend.length" size="sm" class="gap-2" :disabled="busy" @click="run(() => store.submitToManager(request.id, readyToSend.map(i => i.id)), 'اقلام برای مدیر ارسال شد')"><Icon name="lucide:send" class="size-4" />ارسال {{ readyToSend.length }} قلم آماده برای مدیر</Button>
      </div>
    </div>

    <p v-if="request.status_note && ['RETURNED', 'VOID'].includes(request.status)" class="rounded-lg border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900"><b>{{ request.status === 'VOID' ? 'علت ابطال:' : 'موارد اصلاحی:' }}</b> {{ request.status_note }}</p>
    <p v-if="error" class="rounded-lg border border-destructive/40 bg-destructive/5 p-3 text-sm text-destructive">{{ error }}</p>

    <!-- «درخواست تغییر اطلاعات»: what was asked, its status and procurement's answer -->
    <section v-if="request.change_requests?.length" class="space-y-2 rounded-xl border p-4 text-right" dir="rtl">
      <h2 class="text-base font-semibold">درخواست‌های تغییر اطلاعات</h2>
      <ul class="space-y-2 text-sm">
        <li v-for="c in request.change_requests" :key="c.id" class="rounded-lg border p-3" :class="c.status === 'PENDING' ? 'border-amber-400/60 bg-amber-50' : c.status === 'REJECTED' ? 'border-destructive/30 bg-destructive/5' : 'border-emerald-400/50 bg-emerald-50'">
          <div class="flex flex-wrap items-center justify-between gap-2">
            <b>{{ c.status_label }}</b>
            <span class="text-xs text-muted-foreground">{{ c.requested_by_name }} · {{ c.requested_at }}</span>
          </div>
          <p dir="auto" class="mt-1 whitespace-pre-wrap"><span class="text-muted-foreground">توضیحات تغییر:</span> {{ c.reason }}</p>
          <p v-if="c.status !== 'PENDING'" dir="auto" class="mt-1 whitespace-pre-wrap"><span class="text-muted-foreground">نتیجهٔ بررسی{{ c.decided_by_name ? ` (${c.decided_by_name})` : '' }}:</span> {{ c.decision_note || '—' }}</p>
        </li>
      </ul>
    </section>

    <!-- official inquiry report: the manager reads it here, no download needed -->
    <PurchasesInquiryReport
      v-if="showReport"
      :request-id="request.id"
      :refresh-key="request.items.map(i => `${i.id}:${i.status}:${i.quotes_count}:${i.selected_quote_id ?? ''}`).join('|')"
    />

    <!-- at-a-glance counters -->
    <div class="grid grid-cols-2 gap-3 md:grid-cols-4">
      <div class="rounded-lg border p-3"><div class="text-xs text-muted-foreground">پرداخت‌شده</div><div class="text-xl font-semibold">{{ request.counts.PAID + request.counts.SHIPPING + request.counts.DELIVERED }}</div></div>
      <div class="rounded-lg border p-3"><div class="text-xs text-muted-foreground">در حال حمل</div><div class="text-xl font-semibold">{{ request.counts.SHIPPING }}</div></div>
      <div class="rounded-lg border p-3"><div class="text-xs text-muted-foreground">تحویل انبار شده</div><div class="text-xl font-semibold">{{ request.counts.DELIVERED }}</div></div>
      <div class="rounded-lg border p-3" :class="request.missing_receipts && 'border-orange-300 bg-orange-50'"><div class="text-xs text-muted-foreground">بدون رسید انبار</div><div class="text-xl font-semibold">{{ request.missing_receipts }}</div></div>
    </div>

    <!-- items -->
    <div class="space-y-4">
      <article v-for="it in request.items" :key="it.id" class="space-y-4 rounded-xl border p-4" :class="it.status === 'CANCELLED' && 'opacity-60'">
        <header class="flex flex-wrap items-start justify-between gap-2">
          <div>
            <h3 class="font-semibold">{{ it.name }} <span v-if="it.product_code" class="mr-1 text-xs font-normal text-muted-foreground" dir="ltr">{{ it.product_code }}</span><span v-if="it.stage" class="mr-2 rounded-full bg-muted px-2 py-0.5 text-xs font-normal">مرحلهٔ {{ it.stage.stage_no.toLocaleString('fa-IR') }}{{ it.stage.is_remainder ? ' (باقی‌مانده)' : '' }}</span></h3>
            <div class="mt-1 flex flex-wrap items-center gap-2">
              <PurchasesFlowBadge kind="item" :value="it.status" :label="it.status_label" />
              <PurchasesFlowBadge kind="priority" :value="it.priority" :label="it.priority_label" />
              <span v-if="it.supply_place_label" class="rounded-full bg-indigo-100 px-2.5 py-0.5 text-xs text-indigo-800">{{ it.supply_place_label }}</span>
              <span v-if="it.receipt_first" class="rounded-full bg-muted px-2.5 py-0.5 text-xs">رسید انبار ← امور مالی</span>
              <span v-if="it.receipt_missing" class="rounded-full bg-orange-100 px-2.5 py-0.5 text-xs text-orange-800">رسید انبار ثبت نشده</span>
            </div>
          </div>
          <div v-if="it.timing" class="text-left text-xs" :class="it.timing.overdue || it.timing.on_time === false ? 'text-red-600' : 'text-muted-foreground'">
            <div>موعد تحویل: {{ it.timing.deadline }}</div>
            <div v-if="!it.timing.delivered">{{ it.timing.overdue ? `تاخیر: ${fmtHours(it.timing.delay_hours)}` : `باقی‌مانده: ${fmtHours(it.timing.remaining_hours)}` }}</div>
            <div v-else>{{ it.timing.on_time ? 'در موعد تحویل شد' : `با ${fmtHours(it.timing.delay_hours)} تاخیر` }}</div>
          </div>
        </header>

        <dl class="grid grid-cols-2 gap-x-4 gap-y-2 text-sm md:grid-cols-4">
          <div><dt class="text-xs text-muted-foreground">مقدار</dt><dd>{{ it.quantity }} {{ it.unit }}</dd></div>
          <div><dt class="text-xs text-muted-foreground">موجودی فعلی انبار</dt><dd>{{ it.current_stock ?? '—' }}</dd></div>
          <div><dt class="text-xs text-muted-foreground">نقطه سفارش</dt><dd>{{ it.reorder_point ?? '—' }}</dd></div>
          <div><dt class="text-xs text-muted-foreground">گروه کالایی</dt><dd>{{ it.category_name }}</dd></div>
          <div><dt class="text-xs text-muted-foreground">نوع درخواست</dt><dd>{{ it.request_type || '—' }}</dd></div>
          <div><dt class="text-xs text-muted-foreground">موضوع خرید</dt><dd>{{ it.purchase_subject_label || '—' }}</dd></div>
          <div v-if="it.approved_at"><dt class="text-xs text-muted-foreground">تایید مدیر</dt><dd>{{ it.approved_at }}<span v-if="it.approved_by_name"> — {{ it.approved_by_name }}</span></dd></div>
          <div v-if="it.delivered_at"><dt class="text-xs text-muted-foreground">تحویل</dt><dd>{{ it.delivered_at }}</dd></div>
          <div v-if="it.last_followup_at"><dt class="text-xs text-muted-foreground">آخرین پیگیری</dt><dd>{{ it.last_followup_at }}<span v-if="it.last_followup_note" class="text-muted-foreground"> — {{ it.last_followup_note }}</span></dd></div>
        </dl>
        <p v-if="it.status_note && ['INQUIRY', 'CANCELLED'].includes(it.status)" class="rounded-md bg-amber-50 p-2 text-xs text-amber-900">{{ it.status === 'CANCELLED' ? 'علت ابطال' : 'بازگشت از مدیر' }}: {{ it.status_note }}</p>

        <!-- staged delivery: totals and every shipment -->
        <div v-if="it.deliveries?.length || it.delivered_quantity || ['PAID', 'SHIPPING'].includes(it.status)" class="space-y-2 rounded-lg border p-3 text-sm">
          <h4 class="font-semibold">تحویل به انبار</h4>
          <dl class="grid grid-cols-3 gap-2">
            <div><dt class="text-xs text-muted-foreground">مقدار درخواست</dt><dd>{{ fmtQty(it.quantity) }} {{ it.unit }}</dd></div>
            <div><dt class="text-xs text-muted-foreground">تحویل‌شده</dt><dd class="text-emerald-700">{{ fmtQty(it.delivered_quantity) }} {{ it.unit }}</dd></div>
            <div><dt class="text-xs text-muted-foreground">باقی‌مانده</dt><dd class="font-semibold">{{ fmtQty(it.remaining_quantity) }} {{ it.unit }}</dd></div>
          </dl>
          <ul v-if="it.deliveries?.length" class="divide-y rounded-md border text-xs">
            <li v-for="(dv, n) in it.deliveries" :key="dv.id" class="flex flex-wrap items-center gap-x-3 gap-y-1 p-2">
              <b>محمولهٔ {{ (n + 1).toLocaleString('fa-IR') }}</b><span>{{ fmtQty(dv.quantity) }} {{ it.unit }}</span><span>{{ dv.date_jalali }}</span>
              <span v-if="dv.note" dir="auto">{{ dv.note }}</span>
              <button v-if="dv.file" type="button" class="text-blue-700 hover:underline dark:text-blue-300" @click="pstore.downloadFile(dv.file)">رسید</button>
              <span class="text-muted-foreground">{{ dv.recorded_by_name }} — {{ dv.recorded_at }}</span>
            </li>
          </ul>
        </div>

        <!-- the two delay indicators, independent of each other -->
        <div v-if="it.status !== 'CANCELLED'" class="grid gap-2 text-sm sm:grid-cols-2">
          <div class="rounded-lg border p-3">
            <div class="text-xs text-muted-foreground">تأخیر مالی (زمان در مرحلهٔ مالی)</div>
            <template v-if="it.finance_delay">
              <div class="font-semibold">{{ fmtHours(it.finance_delay.elapsed_hours) }} <span class="text-xs font-normal">{{ it.finance_delay.active ? '— هنوز در مالی' : '— پایان‌یافته' }}</span></div>
              <div v-if="it.finance_delay.after_deadline_hours > 0" class="text-red-600">{{ fmtHours(it.finance_delay.after_deadline_hours) }} آن پس از موعد تحویل</div>
              <div class="text-xs text-muted-foreground">ورود به مالی: {{ it.finance_delay.entered_at }}</div>
            </template>
            <div v-else class="text-muted-foreground">وارد مرحلهٔ مالی نشده است.</div>
          </div>
          <div class="rounded-lg border p-3">
            <div class="text-xs text-muted-foreground">تأخیر کلی (نسبت به موعد تحویل کالا)</div>
            <div v-if="it.timing" class="font-semibold" :class="it.timing.delay_hours > 0 ? 'text-red-600' : 'text-emerald-700'">{{ it.timing.delay_hours > 0 ? fmtHours(it.timing.delay_hours) : 'بدون تأخیر' }}</div>
            <div v-if="it.timing" class="text-xs text-muted-foreground">موعد: {{ it.timing.deadline }}</div>
          </div>
        </div>
        <div v-if="it.payment_delays?.length" class="space-y-2 rounded-lg border border-red-300 p-3 text-sm">
          <h4 class="font-semibold">علت تأخیر در پرداخت</h4>
          <div v-for="r in it.payment_delays" :key="r.id" class="border-t pt-2 first-of-type:border-0 first-of-type:pt-0">
            <p dir="auto" class="whitespace-pre-wrap">{{ r.reason }}</p>
            <p class="text-xs text-muted-foreground">{{ r.recorded_by_name }} — {{ r.recorded_at }} — پرداخت {{ r.paid_date_jalali }}، {{ r.delay_days.toLocaleString('fa-IR') }} روز پس از موعد ({{ r.deadline_jalali }})</p>
          </div>
        </div>

        <!-- staged purchase (خرید مرحله‌ای) -->
        <div v-if="it.stage || it.can.set_stage" class="space-y-2 rounded-lg border p-3 text-sm">
          <label v-if="!it.stage" class="flex cursor-pointer items-center gap-2 font-semibold"><input v-model="staging[it.id]" type="checkbox">خرید مرحله‌ای</label>
          <h4 v-else class="font-semibold">خرید مرحله‌ای</h4>
          <template v-if="it.stage || staging[it.id]">
            <dl class="grid grid-cols-2 gap-2 md:grid-cols-4">
              <div><dt class="text-xs text-muted-foreground">کل مقدار درخواست</dt><dd>{{ fmtQty(it.stage?.requested_quantity ?? it.quantity) }} {{ it.unit }}</dd></div>
              <div><dt class="text-xs text-muted-foreground">خریداری‌شده در مراحل قبل</dt><dd class="text-emerald-700">{{ fmtQty(it.stage?.purchased_before) }} {{ it.unit }}</dd></div>
              <div><dt class="text-xs text-muted-foreground">حجم این مرحله</dt><dd class="font-semibold">{{ fmtQty(it.quantity) }} {{ it.unit }}</dd></div>
              <div><dt class="text-xs text-muted-foreground">باقی‌مانده برای خرید</dt><dd class="font-semibold">{{ fmtQty(it.stage?.remaining_quantity ?? it.quantity) }} {{ it.unit }}</dd></div>
            </dl>
            <form v-if="it.can.set_stage" class="flex flex-wrap items-end gap-2" @submit.prevent="saveStage(it)">
              <PurchasesField label="حجم خرید در این مرحله" :hint="`حداکثر ${fmtQty(it.stage_available)} ${it.unit}`">
                <PurchasesMoney v-model="stageQty[it.id]" :decimals="3" />
              </PurchasesField>
              <Button type="submit" size="sm" variant="outline" :disabled="busy || !stageQty[it.id] || stageQty[it.id]! > it.stage_available">ثبت حجم این مرحله</Button>
              <p v-if="stageQty[it.id] && stageQty[it.id]! > it.stage_available" class="w-full text-xs text-destructive">از مقدار باقی‌ماندهٔ درخواست بیشتر است.</p>
            </form>
          </template>
        </div>

        <!-- procurement: supply place -->
        <div v-if="it.can.set_supply_place" class="flex items-center gap-3 text-sm">
          <span class="font-semibold">محل تامین:</span>
          <label v-for="p in meta?.supply_places" :key="p.value" class="flex cursor-pointer items-center gap-1.5">
            <input type="radio" :name="`sp-${it.id}`" :checked="it.supply_place === p.value" :disabled="busy" @change="pickPlace(it, p.value)">{{ p.label }}
          </label>
        </div>
        <label v-if="it.supply_place === 'LOCAL' && it.can.set_flow_order" class="flex cursor-pointer items-center gap-2 text-sm">
          <input type="checkbox" :checked="it.receipt_first" :disabled="busy" @change="setOrder(it, ($event.target as HTMLInputElement).checked)">
          ترتیب خرید محلی: «رسید انبار ← امور مالی» (پرداخت پس از ثبت رسید انبار)
        </label>

        <!-- quotations (only when the backend sent them) -->
        <div v-if="it.quotes" class="space-y-2">
          <div class="flex items-center justify-between">
            <h4 class="text-sm font-semibold">استعلام‌ها ({{ it.quotes.length }})</h4>
            <Button v-if="it.can.edit_quotes" variant="outline" size="sm" class="gap-1" @click="openQuote(it)"><Icon name="lucide:plus" class="size-4" />ثبت استعلام</Button>
          </div>
          <div v-if="it.quotes.length" class="overflow-x-auto rounded-lg border">
            <table class="w-full min-w-[640px] text-sm">
              <thead class="bg-muted/50 text-xs text-muted-foreground"><tr><th v-if="it.can.decide" class="w-8 p-2" /><th class="p-2 text-right">تامین‌کننده</th><th class="p-2 text-right">قیمت واحد</th><th class="p-2 text-right">جمع</th><th class="p-2 text-right">پرداخت</th><th class="p-2 text-right">تحویل (روز)</th><th class="p-2 text-right">اعتبار / پیوست</th><th class="w-24 p-2" /></tr></thead>
              <tbody>
                <tr v-for="q in it.quotes" :key="q.id" class="border-t" :class="q.is_selected && 'bg-emerald-50'">
                  <td v-if="it.can.decide" class="p-2"><input v-model="pickedQuote[it.id]" type="radio" :name="`q-${it.id}`" :value="q.id"></td>
                  <td class="p-2">{{ q.supplier_name }}<span v-if="q.is_lowest" class="mr-1 rounded bg-emerald-100 px-1.5 text-[11px] text-emerald-800">کمترین</span><span v-if="q.is_selected" class="mr-1 rounded bg-blue-100 px-1.5 text-[11px] text-blue-800 dark:bg-blue-500/20 dark:text-blue-200">انتخاب مدیر</span></td>
                  <td class="p-2">{{ fmtMoney(q.unit_price) }}</td>
                  <td class="p-2">{{ fmtMoney(q.total_price) }}<span v-if="q.is_official" class="block text-[11px] text-muted-foreground">رسمی — شامل {{ q.vat_rate }}٪ ارزش افزوده: {{ fmtMoney(q.vat_amount) }}</span></td>
                  <td class="p-2">{{ q.payment_model_label || q.payment_method_label || '—' }}<span v-if="q.stages && q.stages.length > 1" class="block text-[11px] text-muted-foreground">{{ q.stages.map(s => `${s.kind_label} ${fmtMoney(s.amount)} (${s.timing_label})`).join(' + ') }}</span></td>
                  <td class="p-2">{{ q.delivery_days ?? '—' }}</td>
                  <td class="p-2 text-xs">{{ q.validity_days ? `${q.validity_days} روز` : '' }} <button v-if="q.file" type="button" class="text-blue-700 hover:underline dark:text-blue-300" @click="pstore.downloadFile(q.file)">{{ q.file.name }}</button></td>
                  <td class="p-2 text-left">
                    <template v-if="it.can.edit_quotes"><button type="button" class="ml-2 text-xs text-blue-700 dark:text-blue-300" @click="openQuote(it, q)">ویرایش</button><button type="button" class="text-xs text-destructive" @click="run(() => store.deleteQuote(request.id, it.id, q.id), 'استعلام حذف شد')">حذف</button></template>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
          <p v-else class="text-xs text-muted-foreground">هنوز استعلامی ثبت نشده است.</p>
        </div>

        <!-- financial status: plan, money movements and balance -->
        <div v-if="it.fin" class="space-y-2 rounded-lg border p-3 text-sm">
          <div class="flex flex-wrap items-center justify-between gap-2">
            <h4 class="font-semibold">وضعیت مالی<span v-if="it.fin.model_label" class="font-normal text-muted-foreground"> — {{ it.fin.model_label }}</span></h4>
            <span class="rounded-lg border-2 px-2.5 py-1 text-xs font-medium" :class="it.fin.status === 'SETTLED' ? 'bg-emerald-100 text-emerald-800' : it.fin.status === 'PARTIAL' ? 'bg-amber-100 text-amber-900' : 'bg-slate-100 text-slate-700'">{{ it.fin.status_label }}</span>
          </div>
          <dl class="grid grid-cols-2 gap-x-4 gap-y-1 md:grid-cols-5">
            <div><dt class="text-xs text-muted-foreground">مبلغ کل</dt><dd>{{ fmtMoney(it.fin.total) }}</dd></div>
            <div><dt class="text-xs text-muted-foreground">پرداخت نقدی</dt><dd>{{ fmtMoney(it.fin.cash_paid) }}</dd></div>
            <div><dt class="text-xs text-muted-foreground">چک صادرشده</dt><dd>{{ fmtMoney(it.fin.cheque_issued) }}</dd></div>
            <div><dt class="text-xs text-muted-foreground">چک وصول‌شده</dt><dd>{{ fmtMoney(it.fin.cheque_cleared) }}</dd></div>
            <div><dt class="text-xs text-muted-foreground">مانده قابل پرداخت</dt><dd class="font-semibold" :class="it.fin.balance > 0 && 'text-destructive'">{{ fmtMoney(it.fin.balance) }}</dd></div>
          </dl>
          <div class="overflow-x-auto">
            <table class="w-full min-w-[520px] text-xs">
              <thead class="text-muted-foreground"><tr><th class="p-1.5 text-right">مرحله</th><th class="p-1.5 text-right">روش</th><th class="p-1.5 text-right">زمان</th><th class="p-1.5 text-right">مبلغ</th><th class="p-1.5 text-right">پرداخت‌شده</th><th class="p-1.5 text-right">مانده</th><th class="p-1.5 text-right">سررسید</th></tr></thead>
              <tbody>
                <tr v-for="(s, i) in it.fin.stages" :key="i" class="border-t" :class="s.done && 'text-muted-foreground'">
                  <td class="p-1.5">{{ i + 1 }}</td><td class="p-1.5">{{ s.kind_label }}</td><td class="p-1.5">{{ s.timing_label }}</td>
                  <td class="p-1.5">{{ fmtMoney(s.amount) }}</td><td class="p-1.5">{{ fmtMoney(s.covered ?? 0) }}</td><td class="p-1.5">{{ s.done ? 'تسویه' : fmtMoney(s.remaining ?? 0) }}</td><td class="p-1.5">{{ s.due_date_jalali || '—' }}</td>
                </tr>
              </tbody>
            </table>
          </div>
          <div v-if="it.transactions?.length" class="space-y-1">
            <h5 class="text-xs font-semibold text-muted-foreground">تراکنش‌های ثبت‌شده</h5>
            <ul class="divide-y rounded-md border text-xs">
              <li v-for="t in it.transactions" :key="t.id" class="flex flex-wrap items-center gap-x-3 gap-y-1 p-2" :class="!t.counts && 'text-muted-foreground line-through'">
                <b>{{ t.method_label }}</b><span>{{ fmtMoney(t.amount) }} ریال</span>
                <span v-if="t.method === 'CASH'">{{ t.paid_date_jalali }} — شناسه {{ t.payment_ref }}</span>
                <span v-else>چک {{ t.cheque_no }} — سررسید {{ t.cheque_due_date_jalali }}<template v-if="t.cheque_bank"> — {{ t.cheque_bank }}</template></span>
                <span v-if="t.cheque_status_label" class="rounded border px-1.5">{{ t.cheque_status_label }}</span>
                <button v-if="t.receipt_file" type="button" class="text-blue-700 hover:underline dark:text-blue-300" @click="pstore.downloadFile(t.receipt_file)">رسید</button>
                <button v-if="t.cheque_file" type="button" class="text-blue-700 hover:underline dark:text-blue-300" @click="pstore.downloadFile(t.cheque_file)">تصویر چک</button>
                <span class="text-muted-foreground">{{ t.recorded_by_name }} — {{ t.recorded_at }}</span>
                <span v-if="it.can.cheque_status && t.cheque_status === 'ISSUED'" class="mr-auto flex gap-2">
                  <button type="button" class="text-emerald-700 hover:underline" :disabled="busy" @click="run(() => store.chequeStatus(request.id, it.id, t.id, { status: 'CLEARED' }), 'چک وصول شد')">وصول شد</button>
                  <button type="button" class="text-destructive hover:underline" :disabled="busy" @click="run(() => store.chequeStatus(request.id, it.id, t.id, { status: 'BOUNCED' }), 'چک برگشتی ثبت شد')">برگشت خورد</button>
                  <button type="button" class="text-muted-foreground hover:underline" :disabled="busy" @click="run(() => store.chequeStatus(request.id, it.id, t.id, { status: 'CANCELLED' }), 'چک باطل شد')">باطل شد</button>
                </span>
              </li>
            </ul>
          </div>
        </div>
        <!-- payment (items paid before staged plans existed) -->
        <div v-if="it.payment" class="rounded-lg border bg-violet-50/50 p-3 text-sm">
          <h4 class="mb-2 font-semibold">پرداخت ({{ it.payment.method_label }})</h4>
          <dl class="grid grid-cols-2 gap-x-4 gap-y-1 md:grid-cols-4">
            <template v-if="it.payment.method === 'CASH'">
              <div><dt class="text-xs text-muted-foreground">تاریخ پرداخت</dt><dd>{{ it.payment.paid_date_jalali }}</dd></div>
              <div><dt class="text-xs text-muted-foreground">شناسه پرداخت</dt><dd dir="ltr" class="text-right">{{ it.payment.payment_ref }}</dd></div>
              <div><dt class="text-xs text-muted-foreground">رسید</dt><dd><button v-if="it.payment.receipt_file" type="button" class="text-blue-700 hover:underline dark:text-blue-300" @click="pstore.downloadFile(it.payment.receipt_file)">{{ it.payment.receipt_file.name }}</button></dd></div>
            </template>
            <template v-else>
              <div><dt class="text-xs text-muted-foreground">شمارهٔ چک</dt><dd dir="ltr" class="text-right">{{ it.payment.cheque_no }}</dd></div>
              <div><dt class="text-xs text-muted-foreground">مبلغ چک</dt><dd>{{ fmtMoney(it.payment.cheque_amount) }}</dd></div>
              <div><dt class="text-xs text-muted-foreground">تاریخ صدور / سررسید</dt><dd>{{ it.payment.cheque_issue_date_jalali }} / {{ it.payment.cheque_due_date_jalali }}</dd></div>
              <div><dt class="text-xs text-muted-foreground">تصویر چک</dt><dd><button v-if="it.payment.cheque_file" type="button" class="text-blue-700 hover:underline dark:text-blue-300" @click="pstore.downloadFile(it.payment.cheque_file)">{{ it.payment.cheque_file.name }}</button></dd></div>
              <div v-if="it.payment.cheque_bank"><dt class="text-xs text-muted-foreground">بانک</dt><dd>{{ it.payment.cheque_bank }}</dd></div>
              <div v-if="it.payment.cheque_payee"><dt class="text-xs text-muted-foreground">در وجه</dt><dd>{{ it.payment.cheque_payee }}</dd></div>
            </template>
            <div><dt class="text-xs text-muted-foreground">ثبت‌کننده</dt><dd>{{ it.payment.recorded_by_name }} — {{ it.payment.recorded_at }}</dd></div>
          </dl>
        </div>
        <p v-if="it.receipt" class="text-sm">رسید انبار: <button type="button" class="text-blue-700 hover:underline dark:text-blue-300" @click="pstore.downloadFile(it.receipt)">{{ it.receipt.name }}</button></p>

        <!-- actions of this item -->
        <div class="flex flex-wrap gap-2 border-t pt-3">
          <Button v-if="it.can.submit_to_manager" size="sm" :disabled="busy || !it.supply_place" :title="it.supply_place ? '' : 'ابتدا محل تامین را مشخص کنید'" @click="run(() => store.submitToManager(request.id, [it.id]), 'کالا برای مدیر ارسال شد')">ارسال برای تایید مدیر</Button>
          <template v-if="it.can.decide">
            <Button size="sm" :disabled="busy || !pickedQuote[it.id]" @click="openDecision(it, 'APPROVE')">تایید گزینهٔ انتخاب‌شده</Button>
            <Button size="sm" variant="outline" :disabled="busy" @click="openDecision(it, 'RETURN')">بازگشت به تدارکات</Button>
          </template>
          <Button v-if="it.can.pay" size="sm" @click="openPayment(it)">ثبت پرداخت</Button>
          <Button v-if="it.can.ship" size="sm" variant="outline" :disabled="busy" @click="run(() => store.itemStatus(request.id, it.id, { status: 'SHIPPING' }), 'وضعیت «در حال حمل» ثبت شد')">در حال حمل</Button>
          <Button v-if="it.can.partial_deliver" size="sm" variant="outline" @click="openQty(it)">ثبت محموله (تحویل مرحله‌ای)</Button>
          <Button v-if="it.can.deliver" size="sm" variant="outline" @click="openFile(it, 'deliver')">ثبت تحویل کامل به انبار</Button>
          <Button v-if="it.can.follow_up" size="sm" variant="outline" @click="openFollow(it)">ثبت پیگیری</Button>
          <Button v-if="it.can.upload_receipt" size="sm" variant="outline" @click="openFile(it, 'receipt')">بارگذاری رسید انبار</Button>
          <Button v-if="it.can.cancel" size="sm" variant="outline" class="text-destructive" @click="openNote(it, 'cancel')">ابطال کالا</Button>
        </div>
      </article>
    </div>

    <!-- procurement: request status -- kept at the bottom, next to the other irreversible operations -->
    <section v-if="request.my_actions.can_set_status" class="space-y-3 rounded-xl border bg-muted/30 p-4">
      <h2 class="text-base font-semibold">عملیات درخواست</h2>
      <div class="flex flex-wrap items-center gap-2">
        <span class="text-sm text-muted-foreground">وضعیت جریان کار:</span>
        <Button v-for="s in FLOW_STATUS" :key="s.value" size="sm" variant="outline" :disabled="busy || request.status === s.value" class="h-10 sm:h-9" :class="request.status === s.value && 'border-primary'" @click="changeStatus(s.value, s.label)">{{ s.label }}</Button>
      </div>
      <div class="flex flex-wrap items-center gap-2 border-t pt-3">
        <span class="text-sm text-muted-foreground">عملیات خاص:</span>
        <Button v-for="s in SPECIAL_STATUS" :key="s.value" size="sm" variant="outline" :disabled="busy || request.status === s.value" class="h-10 sm:h-9" :class="s.value === 'VOID' && 'text-destructive'" @click="changeStatus(s.value, s.label)">{{ s.label }}</Button>
        <span class="text-xs text-muted-foreground">ابطال تک‌تک کالاها از دکمهٔ «ابطال کالا» زیر همان کالا انجام می‌شود. پس از ارجاع کالاها به مالی، وضعیت کلی خودکار از وضعیت اقلام محاسبه می‌شود.</span>
      </div>
    </section>

    <!-- history -->
    <section v-if="request.events?.length" class="space-y-2">
      <h2 class="text-base font-semibold">تاریخچهٔ اقدامات</h2>
      <ol class="space-y-1 rounded-xl border p-3 text-sm">
        <li v-for="e in [...request.events].reverse()" :key="e.id" class="flex flex-wrap gap-x-2 border-b py-1.5 last:border-0">
          <span class="text-xs text-muted-foreground">{{ e.at }}</span>
          <b>{{ e.user_name }}</b>
          <span v-if="e.item_name" class="rounded bg-muted px-1.5 text-xs">{{ e.item_name }}</span>
          <span v-if="e.to_label">{{ e.from_label ? `${e.from_label} ← ` : '' }}{{ e.to_label }}</span>
          <span v-if="e.note" class="text-muted-foreground">— {{ e.note }}</span>
        </li>
      </ol>
    </section>

    <RequestChangeRequestDialog v-model:open="changeOpen" :title="`درخواست ${request.request_no}`" target="تدارکات" :saving="busy" @submit="submitChange" />
    <Dialog v-model:open="decideOpen">
      <DialogContent dir="rtl" class="text-right sm:max-w-md">
        <DialogHeader class="text-right">
          <DialogTitle class="text-right">بررسی درخواست تغییر اطلاعات</DialogTitle>
          <DialogDescription class="text-right">
            با تایید، درخواست برای اصلاح به ثبت‌کننده بازگردانده می‌شود («استرداد جهت اصلاح»)؛ با رد، دلیل برای او نمایش داده می‌شود.
          </DialogDescription>
        </DialogHeader>
        <p v-if="error" class="rounded-lg border border-destructive/40 bg-destructive/5 p-3 text-sm text-destructive">{{ error }}</p>
        <p v-if="request.change_pending" dir="auto" class="rounded-md border bg-muted/40 p-3 text-sm whitespace-pre-wrap">{{ request.change_pending.reason }}</p>
        <div class="space-y-1.5">
          <Label class="block font-semibold">توضیح (برای رد الزامی است)</Label>
          <Textarea v-model="decideNote" dir="auto" rows="3" class="text-right" />
        </div>
        <DialogFooter class="flex-row justify-between gap-2 sm:justify-between">
          <Button variant="ghost" :disabled="busy" @click="decideOpen = false">انصراف</Button>
          <div class="flex gap-2">
            <Button variant="outline" class="text-destructive" :disabled="busy || decideNote.trim().length < 3" @click="decide('REJECT')">رد درخواست</Button>
            <Button :disabled="busy" @click="decide('APPROVE')">تایید و بازگرداندن برای اصلاح</Button>
          </div>
        </DialogFooter>
      </DialogContent>
    </Dialog>

    <!-- one dialog for every small form -->
    <Dialog :open="!!dlg" @update:open="v => { if (!v) dlg = null }">
      <DialogContent v-if="dlg" dir="rtl" class="max-h-[90vh] overflow-y-auto">
        <DialogHeader><DialogTitle>{{ dlgTitle }}</DialogTitle></DialogHeader>

        <div v-if="dlg.type === 'quote'" class="space-y-3">
          <PurchasesField label="تامین‌کننده" required :error="errs.supplier_name || errs.supplier_id">
            <div class="relative">
              <Input v-model="qf.supplier_name" placeholder="جستجو در بانک تامین‌کنندگان یا نوشتن نام…" @input="searchSup" @blur="closeSup" />
              <ul v-if="supOptions.length" class="absolute z-30 mt-1 max-h-48 w-full overflow-auto rounded-md border bg-background shadow">
                <li v-for="o in supOptions" :key="o.id" class="cursor-pointer px-3 py-2 text-sm hover:bg-muted" @mousedown.prevent="pickSup(o)">{{ o.name }}</li>
              </ul>
            </div>
          </PurchasesField>
          <div class="grid grid-cols-2 gap-3">
            <PurchasesField label="قیمت واحد پیشنهادی" required :error="errs.unit_price"><PurchasesMoney v-model="qf.unit_price" rial /></PurchasesField>
            <PurchasesField label="مدل پرداخت" required :error="errs.payment_model">
              <select v-model="qf.payment_model" class="h-9 w-full rounded-md border border-input bg-transparent px-3 text-sm" @change="onModelChange"><option value="">انتخاب کنید…</option><option v-for="m in PAY_MODELS" :key="m.value" :value="m.value">{{ m.label }}</option></select>
            </PurchasesField>
            <div class="col-span-2 space-y-1 rounded-md border p-3 text-sm">
              <label class="flex cursor-pointer items-center gap-2"><input v-model="qf.is_official" type="checkbox" @change="onVatChange">خرید رسمی (با {{ vatRate }}٪ ارزش افزوده)</label>
              <p v-if="qf.unit_price" class="text-xs text-muted-foreground">مبلغ کالا {{ fmtMoney(quoteNet) }}<template v-if="qf.is_official"> + ارزش افزوده {{ fmtMoney(quoteVat) }}</template> = قابل پرداخت <b class="text-foreground">{{ fmtMoney(quoteTotal) }}</b></p>
            </div>
            <PurchasesField label="تاریخ استعلام" :error="errs.received_date"><JalaliDateInput v-model="qf.received_date" /></PurchasesField>
            <PurchasesField label="مدت اعتبار (روز)"><Input v-model.number="qf.validity_days" type="number" min="0" /></PurchasesField>
            <PurchasesField label="زمان تحویل (روز)"><Input v-model.number="qf.delivery_days" type="number" min="0" /></PurchasesField>
          </div>
          <!-- payment plan: what finance will follow for this item -->
          <div v-if="qf.payment_model && qf.payment_model !== 'FULL_CASH'" class="space-y-2 rounded-md border p-3">
            <div class="flex items-center justify-between gap-2">
              <span class="text-sm font-semibold">مراحل پرداخت</span>
              <Button type="button" variant="outline" size="sm" @click="addStage">افزودن مرحله</Button>
            </div>
            <div v-for="(s, i) in qf.stages" :key="i" class="grid grid-cols-2 gap-2 border-b pb-2 last:border-0 md:grid-cols-[1fr_1fr_1.2fr_1.2fr_auto]">
              <select v-model="s.kind" class="h-9 rounded-md border border-input bg-transparent px-2 text-sm"><option value="CASH">نقدی</option><option value="CHEQUE">چکی</option></select>
              <select v-model="s.timing" class="h-9 rounded-md border border-input bg-transparent px-2 text-sm"><option value="BEFORE_DELIVERY">قبل از تحویل</option><option value="AFTER_DELIVERY">پس از تحویل</option></select>
              <PurchasesMoney v-model="s.amount" rial />
              <JalaliDateInput v-model="s.due_date" />
              <Button type="button" variant="outline" size="sm" class="text-destructive" :disabled="qf.stages.length <= 1" @click="qf.stages.splice(i, 1)">حذف</Button>
            </div>
            <p class="text-xs" :class="stagesDiff === 0 ? 'text-emerald-700' : 'text-destructive'">
              جمع مراحل: {{ fmtMoney(stagesSum) }} ریال از {{ fmtMoney(quoteTotal) }} ریال
              <template v-if="stagesDiff !== 0"> — {{ stagesDiff > 0 ? 'کسری' : 'مازاد' }} {{ fmtMoney(Math.abs(stagesDiff)) }}</template>
            </p>
            <p v-if="errs.stages" class="text-xs text-destructive">{{ errs.stages }}</p>
          </div>
          <PurchasesField label="شرایط پرداخت (توضیح)"><Input v-model="qf.payment_terms" /></PurchasesField>
          <PurchasesField label="توضیحات"><Textarea v-model="qf.note" rows="2" /></PurchasesField>
          <PurchasesField label="پیوست (پیش‌فاکتور)"><PurchasesFiles v-model="files" :upload="pstore.upload" :download="pstore.downloadFile" :max="1" /></PurchasesField>
        </div>

        <div v-else-if="dlg.type === 'payment'" class="space-y-3">
          <PurchasesField label="مرحلهٔ پرداخت" required :error="errs.stage_id">
            <select v-model="pf.stage" class="h-9 w-full rounded-md border border-input bg-transparent px-3 text-sm" @change="onStageChange">
              <option v-for="(s, i) in openStages" :key="i" :value="i">{{ s.index }}) {{ s.kind_label }} — {{ s.timing_label }} — مانده {{ fmtMoney(s.remaining ?? 0) }} ریال</option>
            </select>
          </PurchasesField>
          <PurchasesField :label="pf.method === 'CASH' ? 'مبلغ پرداخت (ریال)' : 'مبلغ چک (ریال)'" required :error="errs.amount"><PurchasesMoney v-model="pf.amount" rial /></PurchasesField>
          <template v-if="pf.method === 'CASH'">
            <div class="grid grid-cols-2 gap-3">
              <PurchasesField label="تاریخ پرداخت" required :error="errs.paid_date"><JalaliDateInput v-model="pf.paid_date" /></PurchasesField>
              <PurchasesField label="شناسه پرداخت" required :error="errs.payment_ref"><Input v-model="pf.payment_ref" dir="ltr" class="text-right" /></PurchasesField>
            </div>
            <PurchasesField label="تصویر یا فایل رسید پرداخت" required :error="errs.receipt_file_id"><PurchasesFiles v-model="files" :upload="pstore.upload" :download="pstore.downloadFile" :max="1" /></PurchasesField>
          </template>
          <template v-else>
            <PurchasesField label="تصویر چک" required :error="errs.cheque_file_id"><PurchasesFiles v-model="files" :upload="pstore.upload" :download="pstore.downloadFile" :max="1" /></PurchasesField>
            <div class="grid grid-cols-2 gap-3">
              <PurchasesField label="شمارهٔ چک" required :error="errs.cheque_no"><Input v-model="pf.cheque_no" dir="ltr" class="text-right" /></PurchasesField>
              <PurchasesField label="تاریخ صدور" required :error="errs.cheque_issue_date"><JalaliDateInput v-model="pf.cheque_issue_date" /></PurchasesField>
              <PurchasesField label="تاریخ سررسید" required :error="errs.cheque_due_date"><JalaliDateInput v-model="pf.cheque_due_date" /></PurchasesField>
              <PurchasesField label="بانک"><Input v-model="pf.cheque_bank" /></PurchasesField>
              <PurchasesField label="در وجه"><Input v-model="pf.cheque_payee" /></PurchasesField>
            </div>
          </template>
          <PurchasesField label="توضیحات"><Textarea v-model="pf.note" rows="2" /></PurchasesField>
          <div v-if="paidLate" class="space-y-2 rounded-md border border-red-300 p-3">
            <p class="text-sm text-red-600">این پرداخت پس از موعد تحویل کالا ({{ dlg.item.delivery_due_date_jalali }}) است.</p>
            <PurchasesField label="علت تأخیر در پرداخت" required :error="errs.delay_reason"><Textarea v-model="delayReason" rows="3" maxlength="800" /></PurchasesField>
          </div>
        </div>

        <div v-else-if="dlg.type === 'return'" class="space-y-3">
          <p class="text-sm text-muted-foreground">برای پرداخت‌هایی که پس از موعد تحویل انجام شده‌اند هنوز علتی ثبت نشده است.</p>
          <PurchasesField label="علت تأخیر در پرداخت" required :error="errs.delay_reason"><Textarea v-model="delayReason" rows="3" maxlength="800" /></PurchasesField>
        </div>

        <div v-else-if="dlg.type === 'qty'" class="space-y-3">
          <p class="text-sm text-muted-foreground">مقدار تحویل‌شده به انبار را وارد کنید. تا رسیدن به مقدار کل، کالا «در انتظار تحویل» می‌ماند و یادآوری برای مقدار باقی‌مانده ادامه دارد. باقی‌مانده فعلی: {{ dlg.item.remaining_quantity }} {{ dlg.item.unit }}</p>
          <PurchasesField label="مقدار این محموله" required :error="errs.quantity"><PurchasesMoney v-model="qtyValue" :decimals="3" /></PurchasesField>
          <PurchasesField label="تاریخ تحویل (خالی = امروز)" :error="errs.delivery_date"><JalaliDateInput v-model="shipment.date" :max="todayIso()" /></PurchasesField>
          <PurchasesField label="توضیحات (مثلاً شمارهٔ بارنامه)" :error="errs.note"><Input v-model="shipment.note" /></PurchasesField>
          <PurchasesField label="رسید انبار این محموله" :error="errs.file_id"><PurchasesFiles v-model="files" :upload="pstore.upload" :download="pstore.downloadFile" :max="1" /></PurchasesField>
        </div>
        <div v-else-if="dlg.type === 'due'" class="space-y-3">
          <PurchasesField label="موعد تحویل" required :error="errs.due_date"><JalaliDateInput v-model="dueValue" /></PurchasesField>
          <p class="text-xs text-muted-foreground">با تغییر موعد، برنامهٔ یادآوری این کالا از تاریخ جدید دوباره شروع می‌شود.</p>
        </div>

        <div v-else-if="dlg.type === 'file'" class="space-y-3">
          <p class="text-sm text-muted-foreground">{{ dlg.mode === 'deliver' ? 'تحویل این کالا به انبار ثبت می‌شود. رسید انبار را همین‌جا یا بعداً بارگذاری کنید؛ پس از ثبت، رسید قابل جایگزینی نیست.' : 'رسید انبار این کالا فقط یک بار ثبت می‌شود و قابل جایگزینی نیست.' }}</p>
          <PurchasesField label="رسید انبار" :required="dlg.mode === 'receipt'" :error="errs.file_id"><PurchasesFiles v-model="files" :upload="pstore.upload" :download="pstore.downloadFile" :max="1" /></PurchasesField>
        </div>

        <div v-else class="space-y-3">
          <p v-if="dlg.type === 'decision' && dlg.action === 'APPROVE'" class="text-sm text-muted-foreground">{{ dlg.item.receipt_first ? 'پس از تایید، این کالا منتظر رسید انبار می‌ماند و بعد از آن به مالی می‌رود.' : 'پس از تایید، این کالا برای پرداخت به واحد مالی ارجاع می‌شود.' }} اگر گزینهٔ ارزان‌تر موجود است، دلیل انتخاب را بنویسید.</p>
          <PurchasesField :label="noteLabel" :required="noteRequired" :error="errs.note"><Textarea v-model="note" rows="3" /></PurchasesField>
        </div>

        <p v-if="dlgError" class="text-sm text-destructive">{{ dlgError }}</p>
        <DialogFooter><Button variant="outline" @click="dlg = null">انصراف</Button><Button :disabled="busy || (needsReason && delayReason.trim().length < 3)" @click="submitDialog">ثبت</Button></DialogFooter>
      </DialogContent>
    </Dialog>
  </div>
</template>

<script setup lang="ts">
import { ApiError } from '~/services/backendApi'
import type { PFile } from '~/utils/purchase'
import { PAY_MODELS, fmtHours } from '~/utils/purchaseFlow'
import type { FlowItem, FlowQuote, FlowRequest, PayStage } from '~/utils/purchaseFlow'

const props = defineProps<{ request: FlowRequest }>()
const emit = defineEmits<{ (e: 'updated', r: FlowRequest): void, (e: 'edit'): void, (e: 'deleted'): void }>()
const store = usePurchaseFlowStore()
const pstore = usePurchasesStore()
const notify = useNotify()
const meta = computed(() => store.meta)
await store.loadMeta()

const FLOW_STATUS = [
  { value: 'UNDER_REVIEW', label: 'در حال بررسی' }, { value: 'SOURCING', label: 'در حال استعلام و تامین' },
]
const SPECIAL_STATUS = [
  { value: 'RETURNED', label: 'استرداد جهت اصلاح' }, { value: 'VOID', label: 'برگردان جهت ابطال کالا' },
]
const busy = ref(false)
const error = ref('')
const showReport = computed(() => props.request.items.some(i => (i.quotes_count ?? 0) > 0) && (meta.value?.my_permissions.read || meta.value?.my_permissions.procure || meta.value?.my_permissions.manager))
const readyToSend = computed(() => props.request.items.filter(i => i.can.submit_to_manager && i.supply_place))
const pickedQuote = reactive<Record<number, number | undefined>>({})

// خرید محلی: a purchase newly marked «محلی» starts with receipt-first; it can be unticked
function pickPlace(it: FlowItem, place: string) {
  const first = it.can.set_flow_order ? place === 'LOCAL' : undefined
  run(() => store.setSupplyPlace(props.request.id, it.id, place, first), 'محل تامین ثبت شد')
}
const setOrder = (it: FlowItem, first: boolean) => run(() => store.setSupplyPlace(props.request.id, it.id, 'LOCAL', first), 'ترتیب مراحل ثبت شد')

// خرید مرحله‌ای
const staging = reactive<Record<number, boolean>>({})
const stageQty = reactive<Record<number, number | null>>({})
async function saveStage(it: FlowItem) {
  const qty = stageQty[it.id]
  if (qty && await run(() => store.setStageQuantity(props.request.id, it.id, qty), 'حجم خرید این مرحله ثبت شد')) stageQty[it.id] = null
}

const confirm = useConfirm()
async function removeRequest() {
  if (!(await confirm.confirm({ title: `حذف درخواست «${props.request.request_no}»؟`, description: 'درخواست و همهٔ اقلام آن از تمام بخش‌های پنل حذف می‌شود.', confirmLabel: 'حذف', tone: 'danger' }))) return
  busy.value = true
  try { await store.remove(props.request.id); notify.success('درخواست حذف شد'); emit('deleted') }
  catch (e: any) { error.value = e?.message || 'حذف انجام نشد.' }
  finally { busy.value = false }
}
// «درخواست تغییر اطلاعات»
const changeOpen = ref(false)
async function submitChange(reason: string) {
  if (await run(() => store.requestChange(props.request.id, reason), 'درخواست تغییر اطلاعات برای تدارکات ارسال شد')) changeOpen.value = false
}
const decideOpen = ref(false)
const decideNote = ref('')
function openDecide() { decideNote.value = ''; error.value = ''; decideOpen.value = true }
async function decide(action: 'APPROVE' | 'REJECT') {
  if (await run(() => store.decideChange(props.request.id, action, decideNote.value.trim()), action === 'APPROVE' ? 'درخواست برای اصلاح بازگردانده شد' : 'درخواست تغییر رد شد')) decideOpen.value = false
}
async function run(fn: () => Promise<FlowRequest>, ok: string): Promise<boolean> {
  busy.value = true
  error.value = ''
  try { emit('updated', await fn()); notify.success(ok); return true }
  catch (e) { error.value = e instanceof ApiError ? e.message : 'عملیات انجام نشد.'; return false }
  finally { busy.value = false }
}

// ── dialogs ──
type Dlg = { type: 'quote', item: FlowItem, quote?: FlowQuote } | { type: 'payment', item: FlowItem } | { type: 'file', item: FlowItem, mode: 'deliver' | 'receipt' }
  | { type: 'return' } | { type: 'qty', item: FlowItem } | { type: 'due', item: FlowItem }
  | { type: 'decision', item: FlowItem, action: 'APPROVE' | 'RETURN' } | { type: 'note', item?: FlowItem, mode: 'cancel' | 'status' | 'followup', status?: string }
const dlg = ref<Dlg | null>(null)
const errs = ref<Record<string, string>>({})
const dlgError = ref('')
const files = ref<PFile[]>([])
const note = ref('')
const qf = reactive({ supplier_id: null as number | null, supplier_name: '', unit_price: null as number | null, payment_model: '' as string, stages: [] as { kind: 'CASH' | 'CHEQUE', timing: 'BEFORE_DELIVERY' | 'AFTER_DELIVERY', amount: number | null, due_date: string }[], received_date: '', validity_days: null as number | null, delivery_days: null as number | null, payment_terms: '', note: '', is_official: false })
const pf = reactive({ stage: 0, amount: null as number | null, method: 'CASH', paid_date: '', payment_ref: '', cheque_no: '', cheque_amount: null as number | null, cheque_issue_date: '', cheque_due_date: '', cheque_bank: '', cheque_payee: '', note: '' })
const noteRequired = computed(() => !!dlg.value && ((dlg.value.type === 'decision' && dlg.value.action === 'RETURN') || (dlg.value.type === 'note' && dlg.value.mode !== 'followup')))
const noteLabel = computed(() => (dlg.value?.type === 'decision' ? (dlg.value.action === 'RETURN' ? 'دلیل بازگشت به تدارکات' : 'توضیح / دلیل انتخاب') : (dlg.value?.type === 'note' && dlg.value.mode === 'followup' ? 'توضیح پیگیری (اختیاری)' : 'دلیل')))
const dlgTitle = computed(() => {
  const d = dlg.value
  if (!d) return ''
  return ({ return: 'ارجاع به تدارکات', quote: d.type === 'quote' && d.quote ? 'ویرایش استعلام' : 'ثبت استعلام', payment: 'ثبت پرداخت', file: d.type === 'file' && d.mode === 'deliver' ? 'ثبت تحویل به انبار' : 'رسید انبار',
    qty: 'ثبت محموله', due: 'تغییر موعد تحویل',
    decision: d.type === 'decision' && d.action === 'APPROVE' ? 'تایید مدیر' : 'بازگشت به تدارکات', note: d.type === 'note' && d.mode === 'cancel' ? 'ابطال کالا' : d.type === 'note' && d.mode === 'followup' ? 'ثبت پیگیری' : 'تغییر وضعیت درخواست' } as Record<string, string>)[d.type]
})
function reset(d: Dlg) { dlg.value = d; errs.value = {}; dlgError.value = ''; files.value = []; note.value = ''; delayReason.value = '' }

// «علت تأخیر در پرداخت»: mandatory when the real payment date is after the delivery deadline (the backend re-checks)
const delayReason = ref('')
const paidLate = computed(() => {
  const d = dlg.value
  if (!d || d.type !== 'payment' || !d.item.delivery_due_date) return false
  const day = pf.method === 'CASH' ? pf.paid_date : pf.cheque_issue_date
  return !!day && day > d.item.delivery_due_date
})
const needsReason = computed(() => paidLate.value || dlg.value?.type === 'return')
function handBack() {
  if (props.request.items.some(i => i.return_needs_reason)) reset({ type: 'return' })
  else run(() => store.financeReturn(props.request.id), 'درخواست به تدارکات ارجاع شد')
}

function openQuote(item: FlowItem, quote?: FlowQuote) {
  reset({ type: 'quote', item, quote })
  Object.assign(qf, { supplier_id: quote?.supplier_id ?? null, supplier_name: quote?.supplier_name ?? '', unit_price: quote?.unit_price ?? null, payment_model: quote?.payment_model ?? (quote?.payment_method === 'CASH' ? 'FULL_CASH' : quote?.payment_method === 'CHEQUE' ? 'CHEQUE' : ''),
    stages: (quote?.stages ?? []).map(s => ({ kind: s.kind, timing: s.timing, amount: s.amount, due_date: s.due_date ?? '' })),
    received_date: quote?.received_date ?? '', validity_days: quote?.validity_days ?? null, delivery_days: quote?.delivery_days ?? null, payment_terms: quote?.payment_terms ?? '', note: quote?.note ?? '', is_official: !!quote?.is_official })
  if (quote?.file) files.value = [quote.file]
}
function openPayment(item: FlowItem) {
  reset({ type: 'payment', item })
  Object.assign(pf, { stage: 0, amount: null, method: 'CASH', paid_date: '', payment_ref: '', cheque_no: '', cheque_issue_date: '', cheque_due_date: '', cheque_bank: '', cheque_payee: '', note: '' })
  onStageChange()
}
// stages finance can pay right now: not settled, and «after delivery» ones only once the item is delivered
const openStages = computed(() => {
  const d = dlg.value
  if (!d || d.type !== 'payment' || !d.item.fin) return [] as (PayStage & { index: number })[]
  const delivered = !!d.item.delivered_at
  return d.item.fin.stages.map((s, i) => ({ ...s, index: i + 1 }))
    .filter(s => !s.done && (s.timing === 'BEFORE_DELIVERY' || delivered))
})
function onStageChange() {
  const s = openStages.value[pf.stage]
  if (!s) return
  pf.method = s.kind
  pf.amount = s.remaining ?? s.amount
}
// quotation payment plan helpers
// same rounding as the backend (finance.quote_amounts)
const vatRate = computed(() => meta.value?.vat_rate ?? 0)
const quoteNet = computed(() => {
  const d = dlg.value
  return d && d.type === 'quote' ? Math.round((qf.unit_price ?? 0) * Number(d.item.quantity)) : 0
})
const quoteVat = computed(() => (qf.is_official ? Math.round(quoteNet.value * vatRate.value / 100) : 0))
const quoteTotal = computed(() => quoteNet.value + quoteVat.value)
// toggling VAT moves the difference onto the last stage, so the plan still adds up
function onVatChange() {
  const last = qf.stages.at(-1)
  if (last) last.amount = Math.max((last.amount ?? 0) + stagesDiff.value, 0) || null
}
const stagesSum = computed(() => qf.stages.reduce((n, s) => n + (s.amount ?? 0), 0))
const stagesDiff = computed(() => quoteTotal.value - stagesSum.value)
function addStage() {
  qf.stages.push({ kind: qf.payment_model === 'CHEQUE' ? 'CHEQUE' : 'CASH', timing: 'BEFORE_DELIVERY', amount: Math.max(stagesDiff.value, 0) || null, due_date: '' })
}
function onModelChange() {
  const t = quoteTotal.value
  if (qf.payment_model === 'FULL_CASH') qf.stages = []
  else if (qf.payment_model === 'CHEQUE') qf.stages = [{ kind: 'CHEQUE', timing: 'BEFORE_DELIVERY', amount: t || null, due_date: '' }]
  else if (qf.payment_model === 'STAGED') qf.stages = [{ kind: 'CASH', timing: 'BEFORE_DELIVERY', amount: t ? Math.round(t * 0.3) : null, due_date: '' }, { kind: 'CASH', timing: 'AFTER_DELIVERY', amount: t ? t - Math.round(t * 0.3) : null, due_date: '' }]
  else if (qf.payment_model === 'CASH_CHEQUE') qf.stages = [{ kind: 'CASH', timing: 'BEFORE_DELIVERY', amount: t ? Math.round(t / 2) : null, due_date: '' }, { kind: 'CHEQUE', timing: 'AFTER_DELIVERY', amount: t ? t - Math.round(t / 2) : null, due_date: '' }]
}
const qtyValue = ref<number | null>(null)
const dueValue = ref('')
const shipment = reactive({ date: '', note: '' })
const fmtQty = (n?: number | null) => Number(n ?? 0).toLocaleString('en-US', { maximumFractionDigits: 3 })
const openQty = (item: FlowItem) => { reset({ type: 'qty', item }); qtyValue.value = null; Object.assign(shipment, { date: '', note: '' }) }
const openDue = (item: FlowItem) => { reset({ type: 'due', item }); dueValue.value = item.delivery_due_date ?? '' }
const openFollow = (item: FlowItem) => reset({ type: 'note', item, mode: 'followup' })
const openFile = (item: FlowItem, mode: 'deliver' | 'receipt') => reset({ type: 'file', item, mode })
const openDecision = (item: FlowItem, action: 'APPROVE' | 'RETURN') => reset({ type: 'decision', item, action })
const openNote = (item: FlowItem, mode: 'cancel') => reset({ type: 'note', item, mode })
function changeStatus(status: string, label: string) {
  if (status === props.request.status) return
  if (status === 'RETURNED' || status === 'VOID') reset({ type: 'note', mode: 'status', status })
  else run(() => store.setStatus(props.request.id, status), `وضعیت «${label}» ثبت شد`)
}

// supplier bank suggestions
const supOptions = ref<{ id: number, name: string }[]>([])
let timer: ReturnType<typeof setTimeout> | undefined
function searchSup() {
  qf.supplier_id = null
  clearTimeout(timer)
  timer = setTimeout(async () => { try { supOptions.value = await pstore.searchSuppliers(qf.supplier_name) } catch { supOptions.value = [] } }, 250)
}
const pickSup = (o: { id: number, name: string }) => { qf.supplier_id = o.id; qf.supplier_name = o.name; supOptions.value = [] }
const closeSup = () => setTimeout(() => { supOptions.value = [] }, 120)

async function submitDialog() {
  const d = dlg.value
  if (!d) return
  errs.value = {}
  dlgError.value = ''
  const id = props.request.id
  const fileId = files.value[0]?.id
  try {
    busy.value = true
    let r: FlowRequest
    let ok = 'ثبت شد'
    if (d.type === 'return') { r = await store.financeReturn(id, delayReason.value.trim()); ok = 'درخواست به تدارکات ارجاع شد' }
    else if (d.type === 'quote') {
      const body = { is_official: qf.is_official, supplier_id: qf.supplier_id, supplier_name: qf.supplier_id ? null : qf.supplier_name, unit_price: qf.unit_price, payment_model: qf.payment_model || null,
        stages: qf.payment_model && qf.payment_model !== 'FULL_CASH' ? qf.stages.map(s => ({ kind: s.kind, timing: s.timing, amount: s.amount, due_date: s.due_date || null })) : null, received_date: qf.received_date || null,
        validity_days: qf.validity_days || null, delivery_days: qf.delivery_days || null, payment_terms: qf.payment_terms, note: qf.note, file_id: files.value[0] && files.value[0].id !== d.quote?.file?.id ? fileId : null }
      r = await store.saveQuote(id, d.item.id, body, d.quote?.id)
      ok = 'استعلام ثبت شد'
    }
    else if (d.type === 'payment') {
      const st = openStages.value[pf.stage]
      const common = { stage_id: st?.id ?? null, amount: pf.amount, note: pf.note, delay_reason: paidLate.value ? delayReason.value.trim() : null }
      r = await store.transact(id, d.item.id, pf.method === 'CASH'
        ? { ...common, method: 'CASH', paid_date: pf.paid_date || null, payment_ref: pf.payment_ref, receipt_file_id: fileId ?? null }
        : { ...common, method: 'CHEQUE', cheque_file_id: fileId ?? null, cheque_no: pf.cheque_no, cheque_issue_date: pf.cheque_issue_date || null, cheque_due_date: pf.cheque_due_date || null, cheque_bank: pf.cheque_bank, cheque_payee: pf.cheque_payee })
      ok = 'پرداخت ثبت شد'
    }
    else if (d.type === 'file') {
      r = d.mode === 'deliver' ? await store.itemStatus(id, d.item.id, { status: 'DELIVERED', file_id: fileId ?? null }) : await store.receipt(id, d.item.id, fileId ?? '')
      ok = d.mode === 'deliver' ? 'تحویل کالا ثبت شد' : 'رسید انبار ثبت شد'
    }
    else if (d.type === 'decision') {
      r = await store.decide(id, d.item.id, { action: d.action, quote_id: d.action === 'APPROVE' ? pickedQuote[d.item.id] : null, note: note.value.trim() || null })
      ok = d.action === 'APPROVE' ? (d.item.receipt_first ? 'کالا تایید شد و منتظر رسید انبار است' : 'کالا تایید و به مالی ارجاع شد') : 'کالا به تدارکات بازگشت'
    }
    else if (d.type === 'qty') { r = await store.deliver(id, d.item.id, { quantity: qtyValue.value, delivery_date: shipment.date || null, note: shipment.note || null, file_id: fileId ?? null }); ok = 'تحویل ثبت شد' }
    else if (d.type === 'due') { r = await store.setDeliveryDue(id, d.item.id, dueValue.value); ok = 'موعد تحویل ثبت شد' }
    else if (d.mode === 'followup' && d.item) { r = await store.followup(id, d.item.id, note.value.trim()); ok = 'پیگیری ثبت شد' }
    else if (d.mode === 'cancel' && d.item) { r = await store.itemStatus(id, d.item.id, { status: 'CANCELLED', note: note.value.trim() || null }); ok = 'کالا ابطال شد' }
    else { r = await store.setStatus(id, d.status ?? '', note.value.trim()); ok = 'وضعیت ثبت شد' }
    emit('updated', r)
    notify.success(ok)
    dlg.value = null
  }
  catch (e) {
    errs.value = e instanceof ApiError ? fieldErrors(e.details) : {}
    dlgError.value = e instanceof ApiError ? e.message : 'ثبت انجام نشد.'
  }
  finally { busy.value = false }
}
</script>
