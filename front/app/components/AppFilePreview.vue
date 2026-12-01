<!-- <AppFilePreview /> : the single shared viewer behind viewOrDownload(). Mounted once in app.vue. -->
<template>
  <Dialog :open="st.open" @update:open="v => { if (!v) closePreview() }">
    <DialogContent dir="rtl" class="flex h-[92dvh] w-[96vw] max-w-5xl flex-col gap-0 overflow-hidden p-0 max-sm:h-dvh max-sm:w-screen max-sm:max-w-none max-sm:rounded-none">
      <DialogHeader class="border-b px-4 py-3 text-right">
        <DialogTitle class="truncate pe-8 text-base" dir="auto">{{ st.name }}</DialogTitle>
        <DialogDescription class="sr-only">پیش‌نمایش فایل</DialogDescription>
      </DialogHeader>

      <div class="flex flex-wrap items-center gap-2 border-b bg-muted/30 px-4 py-2">
        <template v-if="st.kind === 'image'">
          <Button variant="outline" size="sm" class="h-10 sm:h-9" :disabled="zoom <= 0.25" @click="zoom = Math.max(0.25, zoom - 0.25)">−</Button>
          <span class="w-14 text-center text-xs tabular-nums">{{ toPersianDigits(Math.round(zoom * 100)) }}٪</span>
          <Button variant="outline" size="sm" class="h-10 sm:h-9" :disabled="zoom >= 4" @click="zoom = Math.min(4, zoom + 0.25)">+</Button>
          <Button variant="outline" size="sm" class="h-10 sm:h-9" @click="zoom = 1">اندازهٔ اصلی</Button>
        </template>
        <p v-else class="text-xs text-muted-foreground">برای ورق زدن صفحات و بزرگ‌نمایی از ابزار نمایشگر PDF مرورگر در همین قاب استفاده کنید.</p>
        <Button variant="default" size="sm" class="ms-auto h-10 sm:h-9" :disabled="!st.blob" @click="st.blob && downloadBlob(st.name, st.blob)">دانلود</Button>
      </div>

      <div class="min-h-0 flex-1 overflow-auto bg-muted/40">
        <p v-if="st.loading" class="p-10 text-center text-sm text-muted-foreground">در حال بارگذاری…</p>
        <p v-else-if="st.error" class="p-10 text-center text-sm text-destructive">{{ st.error }}</p>
        <div v-else-if="st.url && st.kind === 'image'" class="flex min-h-full min-w-full items-start justify-center p-3">
          <img :src="st.url" :alt="st.name" class="max-w-none select-none" :style="{ width: zoom === 1 ? 'auto' : `${zoom * 100}%`, maxWidth: zoom === 1 ? '100%' : 'none' }">
        </div>
        <object v-else-if="st.url && st.kind === 'pdf'" :data="`${st.url}#toolbar=1&navpanes=0`" type="application/pdf" class="h-full min-h-[70dvh] w-full">
          <div class="space-y-3 p-8 text-center text-sm">
            <p>مرورگر شما نمایش مستقیم PDF را پشتیبانی نمی‌کند.</p>
            <Button @click="st.blob && downloadBlob(st.name, st.blob)">دانلود فایل</Button>
          </div>
        </object>
      </div>
    </DialogContent>
  </Dialog>
</template>

<script setup lang="ts">
const st = usePreviewState()
const zoom = ref(1)
watch(() => st.url, () => { zoom.value = 1 })
</script>
