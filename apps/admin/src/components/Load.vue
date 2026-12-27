<script setup lang="ts">
import { LoaderCircle, CircleAlert, Inbox } from '@lucide/vue'
defineProps<{loading: boolean; error: string; empty?: boolean; hint?: string}>()
defineEmits<{retry:[]}>()
</script>
<template>
  <div v-if="error" role="alert" class="placeholder">
    <CircleAlert /><span>{{ error }}</span>
    <button class="btn" @click="$emit('retry')">重试</button>
  </div>
  <div v-else-if="loading" class="placeholder" role="status"><LoaderCircle class="spin" />正在加载</div>
  <div v-else-if="empty" class="placeholder"><Inbox />{{ hint || '暂无记录' }}<slot name="action" /></div>
  <slot v-else />
</template>
