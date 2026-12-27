<script setup lang="ts">
import { ref, onMounted, onBeforeUnmount } from 'vue'
import { X } from '@lucide/vue'
const props = defineProps<{title:string; busy?:boolean; wide?:boolean}>()
const emit = defineEmits<{close:[]}>()
const dialog = ref<HTMLDialogElement>()
function close() { if (!props.busy) emit('close') }
onMounted(()=>dialog.value?.showModal())
onBeforeUnmount(()=>dialog.value?.close())
</script>
<template>
  <dialog ref="dialog" :class="{wide}" :aria-label="title" @cancel.prevent="close">
    <div class="dialog-head">
      <h2>{{ title }}</h2>
      <button type="button" class="icon" aria-label="关闭" :disabled="busy" @click="close"><X /></button>
    </div>
    <slot />
  </dialog>
</template>
