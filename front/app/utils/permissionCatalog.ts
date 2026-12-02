// کاتالوگ فارسی مجوزها برای صفحهٔ «مدیریت دسترسی کاربران».
//
// فقط برای نمایش است: کلیدهای داخلی مجوز (مثل crm.customer.read) همان‌هایی هستند که سرور برمی‌گرداند و
// در هیچ جا تغییر نمی‌کنند. اگر سرور بخش یا امکان تازه‌ای بفرستد که اینجا نباشد، با عنوان فارسی عمومی
// در گروه «سایر بخش‌ها» نمایش داده می‌شود (هیچ کد انگلیسی‌ای به کاربر نشان داده نمی‌شود).

export interface ActionText { label: string, hint: string }

export interface SectionText {
  title: string
  description: string
  /** ترتیب نمایش امکانات؛ هر چیزی که اینجا نباشد بعد از این‌ها می‌آید. */
  actions: Record<string, ActionText>
  /** بخشی که کلید مجوزش زیر نام دیگری ذخیره می‌شود (مثل «درخواست پرداخت»). */
  permissionPrefix?: string
}

export interface GroupText { id: string, title: string, description: string, sections: string[] }

const crud = (what: string, plural = what): Record<string, ActionText> => ({
  read: { label: `مشاهده ${plural}`, hint: `فقط دیدن اطلاعات ${plural}؛ بدون امکان تغییر.` },
  create: { label: `ثبت ${what} جدید`, hint: `افزودن ${what} تازه به سامانه.` },
  update: { label: `ویرایش ${plural}`, hint: `تغییر اطلاعاتی که قبلاً ثبت شده است.` },
  delete: { label: `حذف ${plural}`, hint: `پاک‌کردن ${plural} از سامانه. این کار معمولاً قابل بازگشت نیست.` },
})

export const SECTIONS: Record<string, SectionText> = {
  // ── الف) مدیریت کاربران و ساختار سازمانی
  'core.user': {
    title: 'کاربران',
    description: 'حساب کارکنان در پرتال.',
    actions: {
      read: { label: 'مشاهده کاربران', hint: 'دیدن فهرست و اطلاعات کارکنان.' },
      create: { label: 'افزودن کاربر جدید', hint: 'ساختن حساب برای یک همکار تازه.' },
      update: { label: 'ویرایش کاربران', hint: 'تغییر اطلاعات، فعال یا غیرفعال‌کردن حساب و تعیین نقش کاربران.' },
      delete: { label: 'حذف کاربران', hint: 'حذف حساب یک همکار؛ او دیگر نمی‌تواند وارد پرتال شود.' },
    },
  },
  'core.role': {
    title: 'نقش‌های سازمانی',
    description: 'نقش‌ها مجموعه‌ای از دسترسی‌ها هستند که به چند نفر با هم داده می‌شوند.',
    actions: {
      read: { label: 'مشاهده نقش‌ها', hint: 'دیدن فهرست نقش‌ها و دسترسی‌های هر کدام.' },
      create: { label: 'ساخت نقش جدید', hint: 'تعریف یک نقش تازه در سازمان.' },
      update: { label: 'ویرایش نقش‌ها', hint: 'تغییر نام و دسترسی‌های یک نقش؛ روی همهٔ دارندگان آن نقش اثر می‌گذارد.' },
      delete: { label: 'حذف نقش‌ها', hint: 'پاک‌کردن یک نقش از سازمان.' },
    },
  },
  'core.permission': {
    title: 'مجوزهای دسترسی',
    description: 'تعیین اینکه چه کسی به چه چیزی دسترسی دارد.',
    actions: {
      read: { label: 'مشاهده مجوزها', hint: 'دیدن فهرست دسترسی‌های تعریف‌شده.' },
      create: { label: 'تعریف مجوز جدید', hint: 'افزودن یک نوع دسترسی تازه.' },
      update: { label: 'تغییر دسترسی افراد', hint: 'روشن و خاموش‌کردن دسترسی کاربران و نقش‌ها (همین صفحه).' },
      delete: { label: 'حذف مجوزها', hint: 'پاک‌کردن یک نوع دسترسی.' },
    },
  },
  'core.organization': {
    title: 'واحدهای سازمانی',
    description: 'شرکت‌ها و مجموعه‌هایی که کارکنان به آن‌ها تعلق دارند.',
    actions: crud('واحد سازمانی', 'واحدهای سازمانی'),
  },
  'core.department': {
    title: 'دپارتمان‌ها',
    description: 'بخش‌های داخل هر واحد سازمانی، مثل فروش یا مالی.',
    actions: crud('دپارتمان', 'دپارتمان‌ها'),
  },
  'core.team': {
    title: 'تیم‌ها',
    description: 'گروه‌های کاری کوچک‌تر داخل یک دپارتمان.',
    actions: crud('تیم', 'تیم‌ها'),
  },

  // ── ب) امور محوله
  'tasks.task': {
    title: 'امور محوله',
    description: 'کارها و پروژه‌هایی که به افراد و واحدها سپرده می‌شود.',
    actions: {
      read: { label: 'مشاهده امور محوله', hint: 'دیدن کارها و پیام‌های مربوط به آن‌ها در واحد خود.' },
      create: { label: 'ایجاد مورد جدید', hint: 'ثبت کار تازه و واگذاری آن به همکاران.' },
      update: { label: 'ویرایش و بررسی', hint: 'تغییر جزئیات کار و تغییر وضعیت آن.' },
      delete: { label: 'حذف امور محوله', hint: 'پاک‌کردن یک کار از فهرست.' },
    },
  },

  // ── ج) مشتریان و فروش
  'crm.customer': {
    title: 'مشتریان',
    description: 'اطلاعات مشتریان و درخواست‌های ثبت‌نام آن‌ها.',
    actions: {
      read: { label: 'مشاهده اطلاعات', hint: 'دیدن فهرست و مشخصات مشتریان.' },
      create: { label: 'ثبت مشتری جدید', hint: 'افزودن یک مشتری تازه.' },
      update: { label: 'ویرایش اطلاعات', hint: 'تغییر مشخصات مشتریان ثبت‌شده.' },
      delete: { label: 'حذف اطلاعات', hint: 'پاک‌کردن مشتری از سامانه.' },
      review: { label: 'بررسی درخواست ثبت‌نام', hint: 'تأیید یا رد درخواست‌هایی که مشتریان برای ثبت‌نام فرستاده‌اند.' },
      export: { label: 'دریافت خروجی', hint: 'گرفتن فهرست مشتریان به‌صورت فایل اکسل یا ورد.' },
    },
  },
  'crm.sale': {
    title: 'فروش',
    description: 'سندهای فروش و گزارش‌های آن.',
    actions: {
      read: { label: 'مشاهده فروش‌ها', hint: 'دیدن سندهای فروش و گزارش‌های فروش.' },
      create: { label: 'ثبت فروش جدید', hint: 'ثبت یک سند فروش تازه.' },
      update: { label: 'ویرایش فروش‌ها', hint: 'تغییر سندهای فروش ثبت‌شده.' },
      delete: { label: 'حذف فروش‌ها', hint: 'پاک‌کردن سند فروش.' },
      export: { label: 'دریافت خروجی', hint: 'گرفتن گزارش فروش به‌صورت فایل.' },
      print: { label: 'چاپ گزارش فروش', hint: 'چاپ گزارش فروش روی کاغذ.' },
    },
  },
  'crm.product': {
    title: 'محصولات',
    description: 'فهرست کالاها و روش‌های پرداخت که در فروش استفاده می‌شود.',
    actions: crud('محصول', 'محصولات'),
  },
  'crm.request_sample': {
    title: 'درخواست نمونه',
    description: 'درخواست نمونهٔ محصول از طرف مشتری تا تبدیل‌شدن به فروش.',
    actions: {
      read: { label: 'مشاهده درخواست‌ها', hint: 'دیدن درخواست‌های نمونه و وضعیت هر کدام.' },
      create: { label: 'ثبت درخواست جدید', hint: 'ثبت درخواست نمونه برای یک مشتری.' },
      update: { label: 'ویرایش درخواست‌ها', hint: 'تغییر اطلاعات درخواست‌های ثبت‌شده.' },
      delete: { label: 'حذف درخواست‌ها', hint: 'پاک‌کردن یک درخواست نمونه.' },
      approve: { label: 'تأیید درخواست', hint: 'موافقت با ارسال نمونه.' },
      reject: { label: 'رد درخواست', hint: 'مخالفت با درخواست نمونه.' },
      dispatch: { label: 'ارسال نمونه', hint: 'ثبت اینکه نمونه برای مشتری فرستاده شد.' },
      follow_up: { label: 'پیگیری وضعیت', hint: 'ثبت پیگیری پس از ارسال نمونه.' },
      feedback: { label: 'ثبت بازخورد', hint: 'ثبت نظر مشتری دربارهٔ نمونه.' },
      convert: { label: 'تبدیل به فروش', hint: 'تبدیل درخواست نمونه به یک سند فروش.' },
      export: { label: 'دریافت خروجی', hint: 'گرفتن فهرست درخواست‌ها به‌صورت فایل.' },
      manage_catalog: { label: 'مدیریت روش‌های ارسال', hint: 'افزودن، ویرایش و حذف روش‌های ارسال نمونه.' },
    },
  },

  // ── د) امور مالی و انبار
  'finance.transaction': {
    title: 'امور مالی',
    description: 'تراکنش‌ها و اطلاعات مالی سازمان. این دسترسی حساس است.',
    actions: crud('تراکنش', 'تراکنش‌ها'),
  },
  'procurement.payment_request': {
    title: 'درخواست پرداخت',
    description: 'مرحلهٔ پرداخت درخواست‌های خرید در واحد مالی.',
    permissionPrefix: 'procurement.purchase',
    actions: {
      finance: {
        label: 'ثبت پرداخت و بازگرداندن درخواست',
        hint: 'ثبت پرداخت نقدی یا چکی برای درخواست خرید و بازگرداندن آن به واحد تدارکات.',
      },
    },
  },
  'warehouse.stock': {
    title: 'انبار',
    description: 'کالاها و موجودی انبار.',
    actions: {
      read: { label: 'مشاهده موجودی', hint: 'دیدن کالاها و مقدار موجودی انبار.' },
      create: { label: 'ثبت کالا یا موجودی جدید', hint: 'افزودن کالا یا ثبت ورود کالا به انبار.' },
      update: { label: 'ویرایش موجودی', hint: 'تغییر اطلاعات و مقدار موجودی ثبت‌شده.' },
      delete: { label: 'حذف موجودی', hint: 'پاک‌کردن کالا یا ردیف موجودی از انبار.' },
    },
  },

  // ── هـ) تدارکات و لجستیک
  'procurement.supplier': {
    title: 'تأمین‌کنندگان',
    description: 'شرکت‌هایی که کالا یا خدمات به سازمان می‌فروشند.',
    actions: {
      read: { label: 'مشاهده تأمین‌کنندگان', hint: 'دیدن فهرست و مشخصات تأمین‌کنندگان.' },
      create: { label: 'افزودن تأمین‌کننده', hint: 'ثبت یک تأمین‌کنندهٔ تازه.' },
      update: { label: 'ویرایش تأمین‌کنندگان', hint: 'تغییر مشخصات تأمین‌کنندگان.' },
      delete: { label: 'حذف تأمین‌کنندگان', hint: 'پاک‌کردن تأمین‌کننده از سامانه.' },
      review: { label: 'بررسی درخواست ثبت‌نام', hint: 'تأیید یا رد درخواست‌هایی که تأمین‌کنندگان فرستاده‌اند.' },
      export: { label: 'دریافت خروجی', hint: 'گرفتن فهرست تأمین‌کنندگان به‌صورت فایل.' },
    },
  },
  'procurement.purchase': {
    title: 'درخواست‌ها و گزارش‌های خرید',
    description: 'ثبت درخواست خرید، قیمت‌گیری، تأیید و تحویل کالا.',
    actions: {
      read: { label: 'مشاهده گزارش‌های خرید', hint: 'دیدن درخواست‌ها و گزارش‌های خرید.' },
      create: { label: 'ثبت گزارش خرید', hint: 'ثبت یک مورد خرید تازه.' },
      update: { label: 'ویرایش گزارش‌های خرید', hint: 'تغییر اطلاعات خریدهای ثبت‌شده.' },
      delete: { label: 'حذف گزارش‌های خرید', hint: 'پاک‌کردن یک گزارش خرید.' },
      approve: { label: 'تأیید قیمت مرجع', hint: 'تأیید قیمت مرجع یا بازکردن دوبارهٔ خرید بسته‌شده.' },
      export: { label: 'دریافت خروجی', hint: 'گرفتن گزارش‌های خرید به‌صورت فایل یا چاپ.' },
      manage_catalog: { label: 'مدیریت فهرست کالاها', hint: 'افزودن، ویرایش و حذف کالاهای قابل خرید.' },
      warehouse: { label: 'ثبت درخواست از طرف انبار', hint: 'ثبت درخواست خرید، دیدن وضعیت و ثبت رسید دریافت کالا.' },
      procure: { label: 'کارتابل تدارکات', hint: 'پیگیری درخواست‌ها، قیمت‌گیری، حمل و تحویل.' },
      manager: { label: 'تأیید قیمت توسط مدیر', hint: 'تأیید یا بازگرداندن قیمت پیشنهادی هر قلم.' },
      settings: { label: 'تنظیمات فرم خرید', hint: 'تعیین گزینه‌های فرم درخواست و مهلت تحویل هر اولویت.' },
    },
  },
  'logistics.company': {
    title: 'شرکت‌های حمل‌ونقل',
    description: 'شرکت‌های حمل‌ونقلی که ثبت‌نام کرده‌اند.',
    actions: {
      read: { label: 'مشاهده شرکت‌ها', hint: 'دیدن فهرست شرکت‌های حمل‌ونقل.' },
      create: { label: 'افزودن شرکت', hint: 'ثبت یک شرکت حمل‌ونقل تازه.' },
      update: { label: 'ویرایش شرکت‌ها', hint: 'تغییر مشخصات شرکت‌ها.' },
      delete: { label: 'حذف شرکت‌ها', hint: 'پاک‌کردن شرکت از سامانه.' },
      review: { label: 'بررسی ثبت‌نام', hint: 'تأیید، رد یا تعلیق شرکت‌های ثبت‌نام‌کرده.' },
      export: { label: 'دریافت خروجی', hint: 'گرفتن فهرست شرکت‌ها به‌صورت فایل.' },
    },
  },
  'logistics.driver': {
    title: 'رانندگان',
    description: 'رانندگانی که ثبت‌نام کرده‌اند.',
    actions: {
      read: { label: 'مشاهده رانندگان', hint: 'دیدن فهرست رانندگان.' },
      create: { label: 'افزودن راننده', hint: 'ثبت یک رانندهٔ تازه.' },
      update: { label: 'ویرایش رانندگان', hint: 'تغییر مشخصات رانندگان.' },
      delete: { label: 'حذف رانندگان', hint: 'پاک‌کردن راننده از سامانه.' },
      review: { label: 'بررسی ثبت‌نام', hint: 'تأیید، رد یا تعلیق رانندگان ثبت‌نام‌کرده.' },
      export: { label: 'دریافت خروجی', hint: 'گرفتن فهرست رانندگان به‌صورت فایل.' },
    },
  },

  // ── و) سایر بخش‌ها
  'website.page': {
    title: 'وب‌سایت',
    description: 'صفحه‌ها و محتوای وب‌سایت شرکت.',
    actions: crud('صفحه', 'صفحه‌ها'),
  },
  'reports.report': {
    title: 'گزارش‌ها',
    description: 'گزارش‌های تحلیلی و آماری پرتال.',
    actions: crud('گزارش', 'گزارش‌ها'),
  },
  'correspondence.mail': {
    title: 'مکاتبات سازمانی',
    description: 'نامه‌ها و پیام‌های داخلی سازمان.',
    actions: {
      read: { label: 'باز کردن صندوق نامه‌ها', hint: 'دیدن نامه‌های دریافتی و ارسالی.' },
      create: { label: 'نوشتن و ارسال نامه', hint: 'نوشتن نامهٔ تازه، پاسخ‌دادن و ارجاع.' },
      update: { label: 'مرتب‌سازی نامه‌ها', hint: 'ستاره‌دار کردن، برچسب‌زدن، بایگانی و علامت‌گذاری نامه‌ها.' },
      delete: { label: 'حذف نامه‌ها', hint: 'انتقال نامه به سطل زباله و پاک‌کردن نسخهٔ خود.' },
    },
  },
  // ── پرتال مشتریان (portal.polychemmb.com)
  'portal.customer': {
    title: 'پرتال مشتریان — مشتریان',
    description: 'دیدن مشتریان بانک اطلاعات و آمار پرتال.',
    actions: {
      read: { label: 'دیدن مشتریان و آمار پرتال', hint: 'فهرست مشتریان، وضعیت حساب‌ها و آخرین ورودها.' },
      create: { label: '—', hint: 'در حال حاضر کاربردی ندارد.' },
      update: { label: '—', hint: 'در حال حاضر کاربردی ندارد.' },
      delete: { label: '—', hint: 'در حال حاضر کاربردی ندارد.' },
    },
  },
  'portal.account': {
    title: 'پرتال مشتریان — حساب‌های کاربری',
    description: 'ساخت و مدیریت نام کاربری و رمز عبور مشتریان.',
    actions: {
      read: { label: 'دیدن حساب‌ها و گزارش فعالیت', hint: 'حساب‌های هر شرکت، آخرین ورود و فعالیت‌ها.' },
      create: { label: 'ساخت حساب برای مشتری', hint: 'تعریف کاربر تازه برای یک شرکت.' },
      update: { label: 'ویرایش، رمز، فعال/غیرفعال و سطح دسترسی', hint: 'مدیریت حساب‌های موجود.' },
      delete: { label: 'حذف حساب', hint: 'برداشتن دسترسی یک کاربر از پرتال.' },
    },
  },
  'portal.price': {
    title: 'پرتال مشتریان — قیمت‌ها',
    description: 'لیست قیمت، بسته‌بندی، شرایط پرداخت و قیمت ویژه مشتریان.',
    actions: {
      read: { label: 'دیدن قیمت‌ها', hint: 'لیست قیمت و قیمت‌های ویژه.' },
      create: { label: 'افزودن محصول و گزینه', hint: 'محصول، دسته، بسته‌بندی و شرط پرداخت تازه.' },
      update: { label: 'ویرایش قیمت‌ها', hint: 'تغییر قیمت‌ها، هزینه حمل و قیمت ویژهٔ مشتری.' },
      delete: { label: 'حذف / غیرفعال‌سازی', hint: 'برداشتن گزینه‌ها از لیست مشتریان.' },
    },
  },
  'portal.order': {
    title: 'پرتال مشتریان — سفارش‌ها',
    description: 'سفارش‌هایی که مشتریان ثبت کرده‌اند.',
    actions: {
      read: { label: 'دیدن سفارش‌ها', hint: 'سفارش‌ها و فایل‌های آنها.' },
      create: { label: '—', hint: 'سفارش را مشتری ثبت می‌کند.' },
      update: { label: 'تغییر وضعیت و اطلاعات حمل', hint: 'پیش‌فاکتور، وضعیت، راننده و تاریخ تحویل.' },
      delete: { label: '—', hint: 'در حال حاضر کاربردی ندارد.' },
    },
  },
  'portal.ticket': {
    title: 'پرتال مشتریان — تیکت‌ها',
    description: 'پیام‌ها و تیکت‌های مشتریان.',
    actions: {
      read: { label: 'دیدن تیکت‌ها', hint: 'تیکت‌ها و پیام‌های مشتریان.' },
      create: { label: '—', hint: 'تیکت را مشتری ثبت می‌کند.' },
      update: { label: 'پاسخ و تغییر وضعیت', hint: 'پاسخ به مشتری، بستن و بازگشایی تیکت.' },
      delete: { label: '—', hint: 'در حال حاضر کاربردی ندارد.' },
    },
  },
}

export const GROUPS: GroupText[] = [
  {
    id: 'org',
    title: 'مدیریت کاربران و ساختار سازمانی',
    description: 'کاربران، نقش‌ها، دپارتمان‌ها و تیم‌ها.',
    sections: ['core.user', 'core.role', 'core.permission', 'core.organization', 'core.department', 'core.team'],
  },
  {
    id: 'tasks',
    title: 'امور محوله',
    description: 'کارهایی که به افراد و واحدها سپرده می‌شود.',
    sections: ['tasks.task'],
  },
  {
    id: 'sales',
    title: 'مشتریان و فروش',
    description: 'مشتریان، فروش، محصولات و درخواست نمونه.',
    sections: ['crm.customer', 'crm.sale', 'crm.product', 'crm.request_sample'],
  },
  {
    id: 'finance',
    title: 'امور مالی و انبار',
    description: 'تراکنش‌های مالی، پرداخت و موجودی انبار.',
    sections: ['finance.transaction', 'procurement.payment_request', 'warehouse.stock'],
  },
  {
    id: 'procurement',
    title: 'تدارکات و لجستیک',
    description: 'تأمین‌کنندگان، خرید، شرکت‌های حمل‌ونقل و رانندگان.',
    sections: ['procurement.supplier', 'procurement.purchase', 'logistics.company', 'logistics.driver'],
  },
  {
    id: 'other',
    title: 'سایر بخش‌ها',
    description: 'وب‌سایت، گزارش‌ها و مکاتبات.',
    sections: ['website.page', 'reports.report', 'correspondence.mail'],
  },
  {
    id: 'portal',
    title: 'پرتال مشتریان',
    description: 'حساب‌ها، قیمت‌ها، سفارش‌ها و تیکت‌های پرتال مشتریان.',
    sections: ['portal.customer', 'portal.account', 'portal.price', 'portal.order', 'portal.ticket'],
  },
]

export const FALLBACK_GROUP: GroupText = {
  id: 'misc', title: 'بخش‌های دیگر', description: 'بخش‌هایی که به‌تازگی به سامانه اضافه شده‌اند.', sections: [],
}

const GENERIC_ACTIONS: Record<string, ActionText> = {
  read: { label: 'مشاهده', hint: 'فقط دیدن اطلاعات.' },
  create: { label: 'ثبت مورد جدید', hint: 'افزودن مورد تازه.' },
  update: { label: 'ویرایش', hint: 'تغییر اطلاعات ثبت‌شده.' },
  delete: { label: 'حذف', hint: 'پاک‌کردن اطلاعات.' },
}
const GENERIC_ORDER = ['read', 'create', 'update', 'delete']

/** متن یک بخش؛ برای بخش ناشناخته عنوان فارسی عمومی برمی‌گرداند. */
export function sectionText(moduleKey: string): SectionText {
  return SECTIONS[moduleKey] ?? { title: 'بخش جدید', description: 'این بخش به‌تازگی به سامانه اضافه شده است.', actions: {} }
}

export function actionText(moduleKey: string, action: string): ActionText {
  return SECTIONS[moduleKey]?.actions[action] ?? GENERIC_ACTIONS[action] ?? { label: 'امکان دیگر', hint: 'یکی از امکانات این بخش.' }
}

/** امکانات یک بخش به ترتیب نمایش (ترتیب کاتالوگ، سپس موارد ناشناخته). */
export function orderedActions(moduleKey: string, available: string[]): string[] {
  const known = Object.keys(SECTIONS[moduleKey]?.actions ?? {})
  const order = known.length ? known : GENERIC_ORDER
  return [
    ...order.filter(a => available.includes(a)),
    ...available.filter(a => !order.includes(a)),
  ]
}

/** گروه هر بخش؛ بخش‌های ناشناخته در «بخش‌های دیگر» قرار می‌گیرند. */
export function groupOf(moduleKey: string): GroupText {
  return GROUPS.find(g => g.sections.includes(moduleKey)) ?? FALLBACK_GROUP
}

/** کلید مجوز پشت‌صحنه (برای پیدا کردن متن فارسی پیام‌های خطای سرور؛ هرگز نمایش داده نمی‌شود). */
export function permissionKeyOf(moduleKey: string, action: string): string {
  return `${SECTIONS[moduleKey]?.permissionPrefix ?? moduleKey}.${action}`
}

/** متن فارسی یک مجوز از روی کلید پشت‌صحنه، مثلاً «مشتریان — حذف اطلاعات». */
export function labelForPermissionKey(key: string): string | null {
  for (const moduleKey of Object.keys(SECTIONS)) {
    for (const action of Object.keys(SECTIONS[moduleKey]!.actions)) {
      if (permissionKeyOf(moduleKey, action) === key) {
        return `${SECTIONS[moduleKey]!.title} — ${SECTIONS[moduleKey]!.actions[action]!.label}`
      }
    }
  }
  return null
}

/** پیام‌های خطای شناخته‌شدهٔ سرور به فارسی ساده. */
export function persianAccessError(message: string | undefined, status?: number): string {
  const msg = message || ''
  if (/cannot change your own permissions/i.test(msg)) return 'نمی‌توانید دسترسی‌های خودتان را تغییر دهید.'
  const grant = msg.match(/cannot grant '([^']+)'/i)
  if (grant) {
    const label = labelForPermissionKey(grant[1]!)
    return label
      ? `نمی‌توانید «${label}» را به دیگری بدهید، چون خودتان این دسترسی را ندارید.`
      : 'نمی‌توانید دسترسی‌ای را به دیگری بدهید که خودتان ندارید.'
  }
  if (/Missing permission/i.test(msg) || status === 403) return 'اجازهٔ تغییر دسترسی‌ها را ندارید.'
  if (status === 404) return 'این کاربر پیدا نشد.'
  if (status === 0) return 'ارتباط با سرور برقرار نشد. اتصال اینترنت را بررسی کنید.'
  if (status === 409) return 'تغییرات ارسال‌شده معتبر نبود. صفحه را تازه کنید و دوباره تلاش کنید.'
  return 'ذخیره‌سازی انجام نشد. لطفاً دوباره تلاش کنید.'
}
