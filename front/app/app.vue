<template>
  <AppConfigProvider>
    <NuxtLoadingIndicator :color="'var(--primary)'" />
    <NuxtRouteAnnouncer />
    <NuxtLayout>
      <!-- No out-in page transition: with a layout switch (default -> blank on the way to the
           sign-in page) it could leave the screen empty/black until a manual reload. -->
      <NuxtPage />
    </NuxtLayout>
    <ClientOnly>
      <Toaster
        :theme="colorMode.value === 'dark' ? 'dark' : 'light'"
        rich-colors
      />
      <WmsUiToastHost />
      <AppConfirmDialog />
      <AppFilePreview />
      <PwaStatus />
    </ClientOnly>
  </AppConfigProvider>
</template>

<script lang="ts" setup>
const $config = useRuntimeConfig()
const { title, description } = useAppConfig()
const ogImage = `${$config.public.siteUrl}/og-banner.png`

const colorMode = useColorMode()
const { palette } = useAppearance()

useHead({ htmlAttrs: { 'data-palette': palette } })

useSeoMeta({
  title,
  ogTitle: () => title || $config.public.siteName || undefined,
  ogType: 'website',
  ogUrl: () => $config.public.siteUrl || undefined,
  description,
  ogDescription: description,
  ogImage,
  twitterTitle: () => title || $config.public.siteName || undefined,
  twitterDescription: description,
  twitterImage: ogImage,
  twitterCard: 'summary_large_image',
})
</script>
