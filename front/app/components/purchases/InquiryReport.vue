<!-- <PurchasesInquiryReport :request-id :refresh-key /> : «برگ مقایسه استعلام خرید کالا» -- an exact on-screen copy of the
     company's Word form (PCA-PRO-FR-0107-03, A4 landscape, 1123 x 794 css px = 15 twips per px): every column width,
     merged cell, border (solid / dotted), shading, font size and row height is taken from the .doc itself.
     The form is filled from the real quotations of the request (GET .../inquiry-report); the three company columns are the
     three suppliers that quoted the most items. The sheet follows light / dark mode (a `.dark` ancestor) and is scaled to
     the width of its container (phones included); printing and «save as PDF» always use the plain black-on-white form. -->
<template>
  <section v-if="rep" class="space-y-3 rounded-xl border p-3 md:p-4" aria-label="گزارش رسمی استعلام">
    <div class="flex flex-wrap items-center justify-between gap-2">
      <button type="button" class="flex items-center gap-2 text-base font-semibold" :aria-expanded="open" @click="open = !open">
        گزارش رسمی استعلام <span class="text-xs font-normal text-muted-foreground">نسخه {{ toPersianDigits(rep.version) }} · {{ rep.created_at }}</span>
      </button>
      <div v-if="open" class="flex flex-wrap items-center gap-2">
        <select v-model.number="shown" class="h-10 rounded-md border border-input bg-transparent px-2 text-sm sm:h-9" aria-label="نسخه">
          <option v-for="v in rep.versions" :key="v.version" :value="v.version" class="bg-background text-foreground">نسخه {{ toPersianDigits(v.version) }}{{ v.version === rep.latest ? ' (جاری)' : '' }} — {{ v.created_at }}</option>
        </select>
        <Button variant="outline" size="sm" class="h-10 sm:h-9" aria-label="کوچک‌نمایی" @click="zoomBy(-0.1)">−</Button>
        <span class="w-12 text-center text-xs tabular-nums">{{ toPersianDigits(Math.round(scale * 100)) }}٪</span>
        <Button variant="outline" size="sm" class="h-10 sm:h-9" aria-label="بزرگ‌نمایی" @click="zoomBy(0.1)">+</Button>
        <Button variant="outline" size="sm" class="h-10 sm:h-9" @click="fit(true)">متناسب با عرض</Button>
        <Button variant="outline" size="sm" class="h-10 sm:h-9" @click="print">چاپ</Button>
        <Button variant="outline" size="sm" class="h-10 sm:h-9" title="در پنجرهٔ چاپ، مقصد را «Save as PDF» بگذارید" @click="print">ذخیره PDF</Button>
        <Button variant="outline" size="sm" class="h-10 sm:h-9" :disabled="busy" @click="word">دانلود Word</Button>
      </div>
    </div>
    <p v-if="err" class="text-sm text-destructive">{{ err }}</p>

    <template v-if="open && d">
      <div ref="box" class="overflow-x-auto overflow-y-hidden rounded-md bg-muted/40 p-2 md:p-4">
        <div class="inq-print mx-auto" dir="rtl" :style="{ width: `${PAGE_W * scale}px`, height: `${innerH * scale}px` }">
          <div ref="inner" class="inq-scale" :style="{ transform: `scale(${scale})`, transformOrigin: 'top right', width: `${PAGE_W}px` }">
            <article
              v-for="(sh, pi) in pages"
              :key="pi"
              class="inq-sheet inq-page mb-4 shadow"
              dir="rtl"
              aria-label="برگ مقایسه استعلام خرید کالا"
            >
              <div class="inq-sp" style="height:15px"></div>
              <table class="inq t-head" style="width:1064.6px"><colgroup><col style="width:181.67px"><col style="width:689.87px"><col style="width:193.07px"></colgroup>
<tbody>
<tr style="height:95.33px">
  <td class="bt2 bs2 bb2 be2 vm"><img class="logo" src="/forms/polychem-logo.png" alt="Polychem" width="135" height="95"></td>
  <td class="bt2 bs2 bb2 be2 vm"><div class="p f28 tc"><span class="b">برگ مقایسه استعلام خرید کالا خارجی<i class="cb"></i>  داخلی<i class="cb"></i> </span></div></td>
  <td class="bt2 bs2 bb2 be2 vm"><div class="p f20 tc"><span dir="ltr" class="ltr">{{ d.form_code }}</span></div></td></tr>
</tbody></table>
              <div class="inq-sp" style="height:18px"></div>
              <table class="inq t-meta" style="width:1064.87px"><colgroup><col style="width:212.93px"><col style="width:213.0px"><col style="width:289.8px"><col style="width:174.53px"><col style="width:174.6px"></colgroup>
<tbody>
<tr style="height:18.87px">
  <td class="bt2 bs2 bb2 vm"><div class="p f20"><span class="b">تاریخ درخواست خرید: </span><span class="v">{{ d.request_date || '' }}</span></div></td>
  <td class="bt2 bb2 vm"><div class="p f18"><span class="b">شماره درخواست خرید : </span><span class="v">{{ d.request_no || '' }}</span></div></td>
  <td class="bt2 bb2 vm"><div class="p f20"><span class="b">واحد درخواست کننده: </span><span class="v">{{ d.requester_unit || '' }}</span></div></td>
  <td class="bt2 bb2 vm"><div class="p f20"><span class="b">تاریخ نیاز: </span><span class="v">{{ d.required_date || '' }}</span></div></td>
  <td class="bt2 bb2 be2 vm"><div class="p f20"><span class="b">تاریخ تهیه گزارش : </span><span class="v">{{ rep.report_date || '' }}</span></div></td></tr>
</tbody></table>
              <div class="inq-sp" style="height:3px"></div>
              <table class="inq t-main" style="width:1068.67px"><colgroup><col style="width:175.0px"><col style="width:37.27px"><col style="width:23.33px"><col style="width:2.53px"><col style="width:25.87px"><col style="width:85.0px"><col style="width:33.33px"><col style="width:63.07px"><col style="width:46.8px"><col style="width:56.67px"><col style="width:102.53px"><col style="width:48.67px"><col style="width:56.73px"><col style="width:102.53px"><col style="width:48.67px"><col style="width:56.67px"><col style="width:104.0px"></colgroup>
<tbody>
<tr style="height:3.93px">
  <td rowspan="2" class="bt3 bs3 bb2 be2"><div class="p f20"><span class="b">محل استفاده اقلام درخواستی:</span></div></td>
  <td rowspan="4" class="bt3 bs2 bb2 be3 vm"><div class="p f16 tc"><span class="f18 b">تعداد اقلام</span></div></td>
  <td colspan="6" class="bt3 bs3 bb2 be3 vm"><div class="p f20 tc"><span class="b">سابقه خرید</span></div></td>
  <td colspan="9" class="bt3 bs3 bb2 be3 vm"><div class="p f20 tc"><span class="b">قیمت استعلام شده از شرکت ها </span></div></td></tr>
<tr style="height:19.0px">
  <td colspan="2" rowspan="3" class="bt2 bs3 bb2 be2 vert vm"><div class="p f18 tc"><span class="b">آیتم</span></div></td>
  <td rowspan="3" class="bt2 bs2 bb2 be2 vert vm"><div class="p f18 tc"><span class="b">تعداد</span></div></td>
  <td rowspan="3" class="bt2 bs2 bb2 be2 vm"><div class="p f18 tc"><span class="b">قیمت</span></div><div class="p f18 tc"><span class="b">(واحد)</span></div></td>
  <td rowspan="3" class="bt2 bs2 bb2 be2 vm"><div class="p f18 tc"><span class="b">سال</span></div></td>
  <td rowspan="3" class="bt2 bs2 bb2 be3 vm"><div class="p f18 tc"><span class="b">فروشنده</span></div></td>
  <td colspan="3" rowspan="2" class="bt2 bs3 bb2 be2"><div class="p f18"><span class="b">1) نام شرکت : </span> <span class="v">{{ sh.ranked ? 'پیشنهاد ۱' : (sh.companies[0] || '') }}</span></div></td>
  <td colspan="3" rowspan="2" class="bt2 bs2 bb2 be2"><div class="p f16"><span class="b">2)</span><span class="f18 b"> نام شرکت : </span> <span class="v">{{ sh.ranked ? 'پیشنهاد ۲' : (sh.companies[1] || '') }}</span></div></td>
  <td colspan="3" rowspan="2" class="bt2 bs2 bb2 be3"><div class="p f16"><span class="b">3) نام شرکت : </span> <span class="v">{{ sh.ranked ? 'پیشنهاد ۳' : (sh.companies[2] || '') }}</span></div></td></tr>
<tr style="height:19.0px">
  <td rowspan="2" class="bt1 bs3 bb2 be2 vm"><div class="p f18 tc"><span class="b">شرح کالا</span></div></td></tr>
<tr style="height:27.67px">
  <td class="bt2 bs3 bb3 be2 vm"><div class="p f16 tc"><span class="b">تعداد/</span></div><div class="p f16 tc"><span class="b">مقدار</span></div></td>
  <td class="bt2 bs2 bb3 be1 vm"><div class="p f18 tc"><span class="b">قیمت واحد</span></div></td>
  <td class="bt2 bs1 bb3 be2 vm"><div class="p f18 tc"><span class="b">قیمت کل اقلام</span></div></td>
  <td class="bt2 bs2 bb3 be2 vm"><div class="p f16 tc"><span class="b">تعداد/</span></div><div class="p f16 tc"><span class="b">مقدار</span></div></td>
  <td class="bt2 bs2 bb3 be1 vm"><div class="p f18 tc"><span class="b">قیمت واحد</span></div></td>
  <td class="bt2 bs1 bb3 be2 vm"><div class="p f18 tc"><span class="b">قیمت کل اقلام</span></div></td>
  <td class="bt2 bs2 bb3 be2 vm"><div class="p f16 tc"><span class="b">تعداد/</span></div><div class="p f16 tc"><span class="b">مقدار</span></div></td>
  <td class="bt2 bs2 bb3 be1 vm"><div class="p f18 tc"><span class="b">قیمت واحد</span></div></td>
  <td class="bt2 bs1 bb3 be3 vm"><div class="p f18 tc"><span class="b">قیمت کل اقلام</span></div></td></tr>
<tr v-for="(it, r) in slots(sh.rows)" :key="r" :class="isRuled(sh, r) ? 'rb' : ''" :style="{ height: sh.rows.length > 5 ? '24px' : '29px' }">
  <td class="btd bs3 bbd bed vm dl"><div class="p f22 d">{{ it?.name }}</div></td>
  <td class="btd bsd bbd be3 vm dq"><div class="p f18 tc d">{{ it ? toPersianDigits(it.quantity) : '' }}<span v-if="it?.unit" class="u">{{ it.unit }}</span></div></td>
  <td colspan="2" class="btd bs3 bbd bed vm"><div class="p f18 tc d"></div></td>
  <td class="btd bsd bbd bed vm"><div class="p f18 tc d"></div></td>
  <td class="btd bsd bbd bed vm"><div class="p f18 tc d"></div></td>
  <td class="btd bsd bbd bed vm"><div class="p f18 tc d"></div></td>
  <td class="btd bsd bbd be3 vm"><div class="p f18 tc d"></div></td>
  <td class="btd bs3 bbd bed vm"><div class="p tc d dn">{{ slotLabel(it, sh, 0) }}</div></td>
  <td class="btd bsd bbd bed vm"><div class="p tc d dn">{{ money(offerOf(it, sh, 0)?.unit_price) }}</div></td>
  <td class="btd bsd bbd be3 vm"><div class="p tc d dn">{{ money(offerOf(it, sh, 0)?.total_price) }}</div></td>
  <td class="btd bs3 bbd bed vm"><div class="p tc d dn">{{ slotLabel(it, sh, 1) }}</div></td>
  <td class="btd bsd bbd bed vm"><div class="p tc d dn">{{ money(offerOf(it, sh, 1)?.unit_price) }}</div></td>
  <td class="btd bsd bbd be3 vm"><div class="p tc d dn">{{ money(offerOf(it, sh, 1)?.total_price) }}</div></td>
  <td class="btd bs3 bbd bed vm"><div class="p tc d dn">{{ slotLabel(it, sh, 2) }}</div></td>
  <td class="btd bsd bbd bed vm"><div class="p tc d dn">{{ money(offerOf(it, sh, 2)?.unit_price) }}</div></td>
  <td class="btd bsd bbd be3 vm"><div class="p tc d dn">{{ money(offerOf(it, sh, 2)?.total_price) }}</div></td></tr>
<tr v-if="sh.last && grand" class="inq-grand" style="height:26px">
  <td colspan="8" class="bt3 bs3 bb3 be3 shade vm"><div class="p f20 tc"><span class="b">جمع کل نهایی همهٔ اقلام ({{ toPersianDigits(d.items.length) }} قلم) — {{ grand.basis }}</span></div></td>
  <td colspan="9" class="bt3 bs3 bb3 be3 shade vm"><div class="p f22 tc"><span class="b">{{ money(grand.total) }} ریال</span><span v-if="grand.vat" class="f16"> (شامل {{ money(grand.vat) }} ریال ارزش افزوده)</span></div></td></tr>
<tr style="height:24.0px">
  <td colspan="3" class="btd bs3 bb3 be3 shade vm"><div class="p f18 tc"><span class="b">مشخصات تامین کننده برنده</span></div></td>
  <td colspan="5" class="btd bs3 bb3 be3 shade vm"><div class="p f18"><span class="b">جمع کل پروفرم/ پیش فاکتور</span><span class="f11 b">(بدون مالیات بر ارزش افزوده)</span></div></td>
  <td colspan="3" class="btd bs3 bb2 be2"><div class="p f20 tc d">{{ money(sheetSum(sh, 0)?.net) }}</div></td>
  <td colspan="3" class="btd bs2 bb2 be2"><div class="p f20 tc d">{{ money(sheetSum(sh, 1)?.net) }}</div></td>
  <td colspan="3" class="btd bs2 bb2 be3"><div class="p f20 tc d">{{ money(sheetSum(sh, 2)?.net) }}</div></td></tr>
<tr style="height:20.07px">
  <td colspan="3" rowspan="3" class="bt3 bs3 bb2 be3"><div class="p f18"><span class="b">نام شرکت برنده:  </span><span class="v">{{ winnerNames(sh) }}</span></div><div class="p f18"></div><div class="p f18"><span class="f28 b"><i class="cb"></i></span><span class="b">سازنده       </span><span class="f28 b"><i class="cb"></i></span><span class="b">نماینده     </span><span class="f28 b"><i class="cb"></i></span><span class="b">واسطه</span></div></td>
  <td colspan="5" class="bt3 bs3 bb3 be3 vm"><div class="p f18"><span class="b">هزینه حمل:</span></div></td>
  <td colspan="3" class="bt2 bs3 bbd be2"><div class="p f20"></div></td>
  <td colspan="3" class="bt2 bs2 bbd be2"><div class="p f20"></div></td>
  <td colspan="3" class="bt2 bs3 bbd be2"><div class="p f20"></div></td></tr>
<tr style="height:20.07px">
  <td colspan="5" class="bt3 bs3 bb3 be3 vm"><div class="p f18"><span class="b">مالیات بر ارزش افزوده:</span></div></td>
  <td colspan="3" class="btd bs3 bbd be2"><div class="p f20 tc d">{{ money(sheetSum(sh, 0)?.vat) }}</div></td>
  <td colspan="3" class="btd bs2 bbd be2"><div class="p f20 tc d">{{ money(sheetSum(sh, 1)?.vat) }}</div></td>
  <td colspan="3" class="btd bs3 bbd be2"><div class="p f20 tc d">{{ money(sheetSum(sh, 2)?.vat) }}</div></td></tr>
<tr style="height:20.07px">
  <td colspan="5" class="bt3 bs3 bb2 be3 vm"><div class="p f18"><span class="b">سایر هزینهها</span><span class=""> </span><span class="f14">(صدورگواهینامه ها/ شرایط بسته بندی و ...) :</span></div></td>
  <td colspan="3" class="btd bs3 bb2 be2"><div class="p f20"></div></td>
  <td colspan="3" class="btd bs2 bb2 be2"><div class="p f20"></div></td>
  <td colspan="3" class="btd bs3 bb2 be2"><div class="p f20"></div></td></tr>
<tr style="height:29.0px">
  <td colspan="3" rowspan="3" class="bt2 bs3 bb2 be3"><div class="p f18"><span class="b">شماره و تاریخ پروفرم/ پیش فاکتور:</span></div><div class="p f18"></div></td>
  <td colspan="5" class="bt2 bs3 bb3 be3 shade vm"><div class="p f18"><span class="b">جمع کل پروفرم/ پیش فاکتور </span><span class="f12 b">(با مالیات بر ارزش افزوده)</span><span class="b">:</span></div></td>
  <td colspan="3" class="bt2 bs3 bb2 be2"><div class="p f20 tc d">{{ money(sheetSum(sh, 0)?.gross) }}</div></td>
  <td colspan="3" class="bt2 bs2 bb2 be2"><div class="p f20 tc d">{{ money(sheetSum(sh, 1)?.gross) }}</div></td>
  <td colspan="3" class="bt2 bs2 bb2 be3"><div class="p f20 tc d">{{ money(sheetSum(sh, 2)?.gross) }}</div></td></tr>
<tr style="height:20.07px">
  <td colspan="5" class="bt3 bs3 bb3 be3 vm"><div class="p f18"><span class="b">نرخ/ تاریخ تبدیل ارز:</span></div></td>
  <td colspan="3" class="bt2 bs3 bbd be2"><div class="p f20"></div></td>
  <td colspan="3" class="bt2 bs3 bbd be2"><div class="p f20"></div></td>
  <td colspan="3" class="bt2 bs3 bbd be2"><div class="p f20"></div></td></tr>
<tr style="height:20.07px">
  <td colspan="5" class="bt3 bs3 bb3 be3 vm"><div class="p f18"><span class="b">قیمت یکسان سازی شده:</span></div></td>
  <td colspan="3" class="btd bs3 bbd be2"><div class="p f20"></div></td>
  <td colspan="3" class="btd bs3 bbd be2"><div class="p f20"></div></td>
  <td colspan="3" class="btd bs3 bbd be2"><div class="p f20"></div></td></tr>
<tr style="height:20.07px">
  <td colspan="3" rowspan="2" class="bt3 bs3 bb2 be3"><div class="p f18"><span class="b">شماره و تاریخ تأییدیه فنی کالا/ پروفرما:</span></div></td>
  <td colspan="5" class="bt3 bs3 bb3 be3 vm"><div class="p f18"><span class="b">ترم و محل تحویل:</span></div></td>
  <td colspan="3" class="btd bs3 bbd be2"><div class="p f20"></div></td>
  <td colspan="3" class="btd bs3 bbd be2"><div class="p f20"></div></td>
  <td colspan="3" class="btd bs3 bbd be2"><div class="p f20"></div></td></tr>
<tr style="height:20.07px">
  <td colspan="5" class="bt3 bs3 bb3 be3 vm"><div class="p f18"><span class="b">کشور تولید کننده:</span></div></td>
  <td colspan="3" class="btd bs3 bbd be2"><div class="p f20"></div></td>
  <td colspan="3" class="btd bs3 bbd be2"><div class="p f20"></div></td>
  <td colspan="3" class="btd bs3 bbd be2"><div class="p f20"></div></td></tr>
<tr style="height:21.0px">
  <td colspan="3" rowspan="2" class="bt3 bs3 bb2 be3"><div class="p f18"><span class="b">قیمت کل با احتساب ارزش افزوده ریال:</span></div><div class="p f18"><span class="v">{{ money(winnersTotal(sh)) }}</span></div></td>
  <td colspan="5" class="bt3 bs3 bb3 be3 vm"><div class="p f18"><span class="b">شرایط پرداخت:</span></div></td>
  <td colspan="3" class="btd bs3 bbd be2"><div class="p f20 tc d">{{ payTerms(sh, 0) }}</div></td>
  <td colspan="3" class="btd bs3 bbd be2"><div class="p f20 tc d">{{ payTerms(sh, 1) }}</div></td>
  <td colspan="3" class="btd bs3 bbd be2"><div class="p f20 tc d">{{ payTerms(sh, 2) }}</div></td></tr>
<tr style="height:22.0px">
  <td colspan="5" class="bt3 bs3 bb3 be3 vm"><div class="p f18"><span class="b">مدت تحویل:</span></div></td>
  <td colspan="3" class="btd bs3 bb2 be2"><div class="p f20 tc d">{{ deliveryOf(sh, 0) }}</div></td>
  <td colspan="3" class="btd bs3 bb2 be2"><div class="p f20 tc d">{{ deliveryOf(sh, 1) }}</div></td>
  <td colspan="3" class="btd bs3 bb2 be2"><div class="p f20 tc d">{{ deliveryOf(sh, 2) }}</div></td></tr>
</tbody></table>
              <div class="inq-sp" style="height:3px"></div>
              <table class="inq t-notes" style="width:1061.67px"><colgroup><col style="width:1061.67px"></colgroup>
<tbody>
<tr style="height:34.73px">
  <td class="bt2 bs2 bb2 be2"><div class="p f20"><span class="b">توضیحات: </span> <span class="v pre">{{ notesText(sh) }}</span></div></td></tr>
</tbody></table>
              <div class="inq-sp" style="height:3px"></div>
              <table class="inq t-sign" style="width:1061.67px"><colgroup><col style="width:154.87px"><col style="width:154.93px"><col style="width:154.87px"><col style="width:154.93px"><col style="width:239.4px"><col style="width:202.67px"></colgroup>
<tbody>
<tr style="height:22.67px">
  <td colspan="6" class="bt2 bs2 bb2 be2 vm"><div class="p f16"><span class="b">* اخذ امضاها با توجه به اختیارات اعطا شده توسط هیأت مدیره در مصوبه ها و سقف های تعیین شده معاملات انجام می شود.</span></div></td></tr>
<tr style="height:56.53px">
  <td class="bt2 bs2 bb2 be2 vm"><div class="p f20 tc"><span class="">کارشناس خرید</span></div><div class="p f20 tc"><span class="">(نام،تاریخ،امضا)</span></div></td>
  <td class="bt2 bs1 bb2 be2 vm"><div class="p f20 tc"><span class="">سرپرست/ رییس خرید</span></div><div class="p f20 tc"><span class="">(نام،تاریخ،امضا)</span></div></td>
  <td class="bt2 bs1 bb2 be2 vm"><div class="p f20 tc"><span class="">مدیر بازرگانی</span></div><div class="p f20 tc"><span class="">(نام،تاریخ،امضا)</span></div></td>
  <td class="bt2 bs1 bb2 be1 vm"><div class="p f20 tc"><span class="">مدیر عامل</span></div><div class="p f20 tc"><span class="">(نام،تاریخ،امضا)</span></div><div v-if="d.approved_by.length" class="p f16 tc"><span class="v">تایید: {{ d.approved_by.join('، ') }}</span></div></td>
  <td class="bt2 bs1 bb2 be1 vm"><div class="p f20 tc"><span class="">ذکر مصوبه کمیسیون معاملات (درصورت وجود)</span></div><div class="p f20"><span class=""> شماره :                              تاریخ:</span></div></td>
  <td class="bt2 bs1 bb2 be2 vm"><div class="p f20 tc"><span class="">ذکر مصوبه هیات مدیره (درصورت وجود)</span></div><div class="p f20"><span class="">شماره :                         تاریخ:</span></div></td></tr>
</tbody></table>
              <div class="inq-sp" style="height:20px"></div>
              <table class="inq t-foot" style="width:1057.07px"><colgroup><col style="width:1057.07px"></colgroup>
<tbody>
<tr style="height:17.87px">
  <td class="bt2 bs2 bb2 be2 vm"><div class="p f18"><span class="">توزیع نسخ :     1- واحد تکمیل کننده             2- امور مالی       3- کمیسیون معاملات (در خصوص معاملات عمده)</span></div></td></tr>
</tbody></table>
            </article>
          </div>
        </div>
      </div>
      <p class="text-xs text-muted-foreground">
        این گزارش مستقیماً از استعلام‌های ثبت‌شده ساخته می‌شود؛ هر تغییر در استعلام‌ها نسخهٔ جدیدی ایجاد می‌کند و نسخه‌های قبلی در فهرست بالا باقی می‌مانند.
        <template v-if="rep.created_by_name"> ثبت این نسخه: {{ rep.created_by_name }}.</template>
      </p>
    </template>
  </section>
</template>

<script setup lang="ts">
import { ApiError, apiDownload, apiFetch } from '~/services/backendApi'

interface Offer { supplier: string, unit_price: number, total_price: number, vat_amount?: number, selected: boolean }
interface ReportItem {
  name: string, unit: string | null, quantity: number, offers: Offer[], more_offers: number,
  winner: null | { supplier: string, total_price: number, vat_amount?: number, pay_model: string | null, pay_stages: string[], payment_terms: string | null, delivery_days: number | null, manager_note: string | null, note: string | null }
}
interface Report {
  version: number, latest: number, created_by_name: string | null, created_at: string | null, report_date: string
  data: { title: string, form_code: string, request_no: string, request_date: string | null, required_date: string | null, requester_unit: string | null, items: ReportItem[], approved_by: string[] }
  versions: { version: number, created_at: string | null, created_by_name: string | null, reason: string | null }[]
}

const props = defineProps<{ requestId: number, refreshKey?: string }>()
const MIN_ROWS = 5   // the paper form shows five item rows, even when empty
const MAX_ROWS = 18  // up to here every item stays on ONE sheet (the print is scaled to the page)
const PAGE_W = 1123 // A4 landscape in css px (297 mm)
const rep = ref<Report | null>(null)
const open = ref(true)
const err = ref('')
const busy = ref(false)
const scale = ref(1)
const autoFit = ref(true) // follow the container width until the user zooms by hand
const shown = ref<number | null>(null)
const box = ref<HTMLElement | null>(null)
const inner = ref<HTMLElement | null>(null)
const innerH = ref(794)

const d = computed(() => rep.value?.data)
const winners = computed(() => (d.value?.items ?? []).filter(i => i.winner))
const money = (n?: number | null) => (n == null ? '' : toPersianDigits(n.toLocaleString('en-US')))

// One sheet carries every item (up to MAX_ROWS). With at most three suppliers they are the three company columns of
// the paper form; with more, the columns become the ranked offers of each item and the cell names the supplier, so
// the sheet still does not split.
interface Sheet { rows: ReportItem[], companies: (string | undefined)[], ranked: boolean, last: boolean }
const pages = computed<Sheet[]>(() => {
  const items = d.value?.items ?? []
  const seen = new Map<string, number>()
  for (const it of items) for (const o of it.offers) seen.set(o.supplier, (seen.get(o.supplier) ?? 0) + 1)
  const names = [...seen.entries()].sort((a, b) => b[1] - a[1]).map(e => e[0])
  const ranked = names.length > 3
  const companies = ranked ? [] : [names[0], names[1], names[2]]
  const count = Math.max(1, Math.ceil(items.length / MAX_ROWS))
  return Array.from({ length: count }, (_, i) => ({ rows: items.slice(i * MAX_ROWS, (i + 1) * MAX_ROWS), companies, ranked, last: i === count - 1 }))
})

const slots = (rows: ReportItem[]) => Array.from({ length: Math.max(MIN_ROWS, rows.length) }, (_, i) => rows[i] ?? null)
const isRuled = (sh: Sheet, r: number) => (sh.rows.length > 5 ? r === sh.rows.length - 1 : r >= 3)
const offerOf = (it: ReportItem | null, sh: Sheet, k: number) => {
  if (sh.ranked) return it?.offers[k]
  const s = sh.companies[k]
  return it && s ? it.offers.find(o => o.supplier === s) : undefined
}
function slotLabel(it: ReportItem | null, sh: Sheet, k: number) {
  const o = offerOf(it, sh, k)
  if (!it || !o) return ''
  return sh.ranked ? `${o.supplier}${o.selected ? ' ✓' : ''}` : toPersianDigits(it.quantity)
}
const gross = (x: { total_price: number, vat_amount?: number }) => x.total_price + (x.vat_amount ?? 0)
// totals are of the WHOLE request and appear once, on the last sheet
const winnersOf = (sh: Sheet, k: number) => (sh.ranked || !sh.last ? [] : winners.value.filter(i => i.winner!.supplier === sh.companies[k]))
const winnerNames = (sh: Sheet) => (sh.last ? [...new Set(winners.value.map(i => i.winner!.supplier))].join('، ') : '')
function sheetSum(sh: Sheet, k: number) {
  if (sh.ranked || !sh.last) return null
  const offers = (d.value?.items ?? []).map(it => offerOf(it, sh, k)).filter((o): o is Offer => !!o)
  if (!offers.length) return null
  const net = offers.reduce((n, o) => n + o.total_price, 0)
  const vat = offers.reduce((n, o) => n + (o.vat_amount ?? 0), 0)
  return { net, vat, gross: net + vat }
}
const winnersTotal = (sh: Sheet) => (sh.last && winners.value.length ? winners.value.reduce((n, i) => n + gross(i.winner!), 0) : null)
// the manager's choice where there is one, otherwise the cheapest offer of that item
const grand = computed(() => {
  const items = d.value?.items ?? []
  if (!items.length) return null
  const chosen = items.map(it => it.winner ?? [...it.offers].sort((a, b) => gross(a) - gross(b))[0]!)
  const decided = items.filter(it => it.winner).length
  return {
    total: chosen.reduce((n, x) => n + gross(x), 0),
    vat: chosen.reduce((n, x) => n + (x.vat_amount ?? 0), 0),
    basis: decided === items.length ? 'بر اساس پیشنهادهای منتخب' : decided ? 'منتخب مدیر و برای بقیه کمترین قیمت' : 'بر اساس کمترین قیمت پیشنهادی',
  }
})
const terms = (i: ReportItem) => [i.winner!.pay_model, i.winner!.pay_stages.join(' + ') || i.winner!.payment_terms].filter(Boolean).join(': ')
const payTerms = (sh: Sheet, k: number) => [...new Set(winnersOf(sh, k).map(terms).filter(Boolean))].join('؛ ')
function deliveryOf(sh: Sheet, k: number) {
  const days = winnersOf(sh, k).map(i => i.winner!.delivery_days).filter((x): x is number => x != null)
  return days.length ? `${toPersianDigits(Math.max(...days))} روز` : ''
}
function notesText(sh: Sheet) {
  if (!sh.last) return ''
  const lines = winners.value.map((i) => { const n = i.winner!.manager_note || i.winner!.note; return n ? `${i.name}: ${n}` : '' }).filter(Boolean)
  // ranked columns have no per-company footer: keep payment and delivery terms here
  if (sh.ranked) {
    lines.push(...new Set(winners.value.map(i => [i.winner!.supplier, terms(i), i.winner!.delivery_days != null ? `تحویل ${toPersianDigits(i.winner!.delivery_days)} روز` : ''].filter(Boolean).join(' — '))))
  }
  return lines.join('\n')
}

const clampScale = (v: number) => Math.min(1.6, Math.max(0.25, v))
const zoomBy = (delta: number) => { autoFit.value = false; scale.value = clampScale(Math.round((scale.value + delta) * 100) / 100) }
function fit(force = false) {
  if (force) autoFit.value = true
  const el = box.value
  if (!el) return
  const cs = getComputedStyle(el)
  const w = el.clientWidth - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight)
  scale.value = clampScale(Math.min(1, Math.floor((w / PAGE_W) * 1000) / 1000))
}
function measure() {
  if (!inner.value) return
  innerH.value = inner.value.offsetHeight || 794
  // how much each sheet must shrink to fit one A4 landscape page when printed
  inner.value.querySelectorAll<HTMLElement>('.inq-page').forEach((p) => {
    if (p.offsetHeight) p.style.setProperty('--inq-fit', String(Math.floor(Math.min(1, 772 / p.offsetHeight) * 1000) / 1000))
  })
}

async function load(version?: number) {
  err.value = ''
  try {
    const r = await apiFetch<Report | null>(`/purchases/flow/requests/${props.requestId}/inquiry-report`, { query: { version } })
    rep.value = r
    shown.value = r?.version ?? null
    await nextTick()
    if (autoFit.value) fit()
    measure()
  }
  catch (e) { err.value = e instanceof ApiError && e.status !== 403 ? e.message : ''; rep.value = null }
}

watch(shown, v => { if (v && rep.value && v !== rep.value.version) load(v) })
watch(() => props.refreshKey, () => load())
watch(pages, () => nextTick(measure))

let ro: ResizeObserver | null = null
onMounted(() => {
  load()
  // keep the sheet fitted when the window / sidebar / phone orientation changes
  ro = new ResizeObserver(() => { if (autoFit.value) fit(); measure() })
  watchEffect(() => {
    ro?.disconnect()
    if (box.value) ro?.observe(box.value)
    if (inner.value) ro?.observe(inner.value)
  })
})
onBeforeUnmount(() => ro?.disconnect())

// Printing uses a copy of the sheets placed directly under <body>: the rest of the page is removed from the print
// layout (hiding it with `visibility` kept its height and produced extra pages).
function cleanupPrint() {
  document.querySelector('.inq-portal')?.remove()
  document.body.classList.remove('inq-printing')
}
function preparePrint() {
  cleanupPrint()
  if (!inner.value) return
  measure()
  const portal = document.createElement('div')
  portal.className = 'inq-portal'
  portal.dir = 'rtl'
  inner.value.querySelectorAll('.inq-page').forEach((sheet) => {
    const paper = document.createElement('div')
    paper.className = 'inq-paper'
    paper.appendChild(sheet.cloneNode(true))
    portal.appendChild(paper)
  })
  document.body.appendChild(portal)
  document.body.classList.add('inq-printing')
}
onMounted(() => { window.addEventListener('beforeprint', preparePrint); window.addEventListener('afterprint', cleanupPrint) })
onBeforeUnmount(() => { window.removeEventListener('beforeprint', preparePrint); window.removeEventListener('afterprint', cleanupPrint); cleanupPrint() })
function print() { preparePrint(); window.print() }
async function word() {
  busy.value = true
  try { await apiDownload(`/purchases/flow/requests/${props.requestId}/inquiry-report.docx`, { version: rep.value ? String(rep.value.version) : undefined }, `inquiry-${d.value?.request_no}.docx`) }
  catch { err.value = 'دانلود فایل Word انجام نشد.' }
  finally { busy.value = false }
}
</script>

<style>
.inq-sheet{--inq-bg:#fff;--inq-fg:#000;--inq-line:#000;--inq-shade:#ddd9c3;--inq-val:#0b3a8a;
  --inq-font:'B Nazanin','Nazanin','IRANYekan','IRANYekanWeb','IranYekan','Vazirmatn',Tahoma,sans-serif;
  --inq-title-font:'B Titr','Titr','B Nazanin','IRANYekan','IRANYekanWeb','Vazirmatn',Tahoma,sans-serif;
  position:relative;box-sizing:border-box;width:1123px;height:794px;overflow:hidden;direction:rtl;text-align:start;
  background:var(--inq-bg);color:var(--inq-fg);font-family:var(--inq-font);font-weight:400;font-size:16px;line-height:1.2;
  -webkit-font-smoothing:antialiased;font-synthesis:none}
.dark .inq-sheet{--inq-bg:#14171c;--inq-fg:#ececec;--inq-line:#8e97a6;--inq-shade:#3a382c;--inq-val:#8fb8ff}
.inq-sheet *{box-sizing:border-box}
:where(.inq-sheet table.inq){border-collapse:collapse;table-layout:fixed;margin:0 auto;direction:rtl;color:inherit}
:where(.inq-sheet table.inq td){padding:0 7.2px;vertical-align:top;border:0 solid var(--inq-line);overflow:hidden;word-break:normal;overflow-wrap:anywhere}
.inq-sheet td.vm{vertical-align:middle}
.inq-sheet .p{line-height:0}
.inq-sheet .p>span,.inq-sheet .p>i{line-height:1.15}
.inq-sheet .p:empty::after{content:'\200b';display:inline-block;line-height:1.15}
.inq-sheet .p>span:empty{display:none}
.inq-sheet .tc{text-align:center}.inq-sheet .tl{text-align:end}
.inq-sheet .b{font-weight:700}
.inq-sheet .f11{font-size:7.33px}.inq-sheet .f12{font-size:8px}.inq-sheet .f14{font-size:9.33px}.inq-sheet .f16{font-size:10.67px}
.inq-sheet .f18{font-size:12px}.inq-sheet .f20{font-size:13.33px}.inq-sheet .f22{font-size:14.67px}.inq-sheet .f28{font-size:18.67px}
.inq-sheet td.b,.inq-sheet td .p{font-weight:700}
.inq-sheet td.shade{background:var(--inq-shade)}
.inq-sheet td.vert{writing-mode:vertical-rl;text-align:center;padding:0 2px}
.inq-sheet td.vert .p{white-space:nowrap}
/* border codes: t/b/s/e = top/bottom/inline-start/inline-end ; 1=.25pt 2=.5pt 3=.75pt d=dotted .5pt */
.inq-sheet .bt1{border-top-width:.25pt;border-top-style:solid}.inq-sheet .bt2{border-top-width:.5pt;border-top-style:solid}.inq-sheet .bt3{border-top-width:.75pt;border-top-style:solid}.inq-sheet .btd{border-top-width:.5pt;border-top-style:dotted}
.inq-sheet .bb1{border-bottom-width:.25pt;border-bottom-style:solid}.inq-sheet .bb2{border-bottom-width:.5pt;border-bottom-style:solid}.inq-sheet .bb3{border-bottom-width:.75pt;border-bottom-style:solid}.inq-sheet .bbd{border-bottom-width:.5pt;border-bottom-style:dotted}
.inq-sheet .bs1{border-inline-start-width:.25pt;border-inline-start-style:solid}.inq-sheet .bs2{border-inline-start-width:.5pt;border-inline-start-style:solid}.inq-sheet .bs3{border-inline-start-width:.75pt;border-inline-start-style:solid}.inq-sheet .bsd{border-inline-start-width:.5pt;border-inline-start-style:dotted}
.inq-sheet .be1{border-inline-end-width:.25pt;border-inline-end-style:solid}.inq-sheet .be2{border-inline-end-width:.5pt;border-inline-end-style:solid}.inq-sheet .be3{border-inline-end-width:.75pt;border-inline-end-style:solid}.inq-sheet .bed{border-inline-end-width:.5pt;border-inline-end-style:dotted}
.inq-sheet tr.rb>td{border-bottom:.75pt solid var(--inq-line)}
/* the empty tick-box (Wingdings ☐ in the Word form) */
.inq-sheet .cb{display:inline-block;width:.72em;height:.72em;border:1px solid currentColor;margin-inline:.18em;vertical-align:-.04em}
.inq-sheet .logo{display:block;margin:0 auto;width:135px;height:95px;object-fit:contain}
.inq-sheet .ltr{unicode-bidi:isolate;direction:ltr;display:inline-block}
.inq-sheet .t-head td:nth-child(2) .p{font-family:var(--inq-title-font)}
/* values typed into the form (not part of the printed labels) */
.inq-sheet .v{font-weight:400;color:var(--inq-val)}
.inq-sheet .pre{white-space:pre-line}
.inq-sheet .d{line-height:1.2}
.inq-sheet .dn{font-size:10px;line-height:1.15;font-weight:400;font-variant-numeric:tabular-nums}
.inq-sheet td .d{font-weight:400;color:var(--inq-val)}
.inq-sheet td.dl .d{font-size:12px;line-height:1.15;font-weight:600}
.inq-sheet td.dq{padding-inline:2px}
.inq-sheet td.dq .d{font-size:11px;line-height:1.05}
.inq-sheet td.dq .u{display:block;font-size:7px;line-height:1.1;overflow-wrap:normal;white-space:nowrap}
.inq-sheet td:has(>.dn){padding-inline:2px}
.inq-sheet .sp{display:block;height:0}
@media print{
  .inq-sheet,.inq-sheet *{-webkit-print-color-adjust:exact;print-color-adjust:exact}
  .dark .inq-sheet{--inq-bg:#fff;--inq-fg:#000;--inq-line:#000;--inq-shade:#ddd9c3;--inq-val:#0b3a8a}
}

.inq-sheet .t-meta td{white-space:nowrap;padding-inline:5px}
.inq-sheet .t-meta .v{font-size:11.5px}
.inq-sheet{min-height:794px;height:auto}
.inq-sheet .inq-sp{display:block}
.inq-print{position:relative}
.inq-portal{display:none}
@media print{
  @page{size:A4 landscape;margin:0}
  body.inq-printing{margin:0 !important;padding:0 !important;min-height:0 !important;background:#fff !important}
  body.inq-printing > *:not(.inq-portal){display:none !important}
  body.inq-printing .inq-portal{display:block}
  .inq-paper{height:208mm;overflow:hidden;break-after:page}
  .inq-paper:last-child{break-after:auto}
  .inq-portal .inq-page{zoom:var(--inq-fit,1);margin:0 auto !important;box-shadow:none !important}
}
</style>
