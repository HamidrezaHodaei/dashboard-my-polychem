<!-- Kept for existing callers: the finance lists now get the same numbered pagination as the customer bank. -->
<script setup lang="ts">
defineProps<{ page: number, pageSize: number, total: number }>()
defineEmits<{ (e: 'update:page', v: number): void }>()
</script>

<template>
  <NumberedPagination
    :page="page"
    :page-size="pageSize"
    :total="total"
    @update:page="(p: number) => $emit('update:page', p)"
  />
</template>
