<script setup lang="ts">
defineProps<{title?: string; sub?: string}>()
</script>
<template>
  <header class="heading">
    <div><h1>{{ title ?? $route.meta.title }}</h1><p v-if="sub" class="muted">{{ sub }}</p></div>
    <div class="actions"><slot /></div>
  </header>
</template>
