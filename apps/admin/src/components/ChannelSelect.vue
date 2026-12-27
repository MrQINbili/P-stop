<script setup lang="ts">
import type {Channel} from '../api/types'
import {channels} from '../format'
const value = defineModel<Channel | ''>({required:true})
</script>
<template>
  <label>收款方式
    <select v-model="value" required>
      <option value="" disabled>请选择已确认的收款方式</option>
      <option v-for="(label,key) in channels" :key="key" :value="key">{{ label }}</option>
    </select>
  </label>
</template>
