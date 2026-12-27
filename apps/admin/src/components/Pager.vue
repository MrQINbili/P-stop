<script setup lang="ts">
import { computed } from 'vue'
import { ChevronLeft, ChevronRight } from '@lucide/vue'
const props = defineProps<{total:number; size:number}>()
const page = defineModel<number>({required:true})
const last = computed(()=>Math.max(1, Math.ceil(props.total / props.size)))
</script>
<template>
  <footer v-if="total > 0 || page > 1" class="pager">
    <span>共 {{ total }} 条</span>
    <button class="btn icon" aria-label="上一页" :disabled="page <= 1" @click="page--"><ChevronLeft /></button>
    {{ page }} / {{ last }}
    <button class="btn icon" aria-label="下一页" :disabled="page >= last" @click="page++"><ChevronRight /></button>
  </footer>
</template>
