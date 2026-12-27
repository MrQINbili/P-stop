<script setup lang="ts">
import type { Area } from '../api/types'
defineProps<{areas:Area[]}>()
</script>
<template>
  <div class="area-bars stack">
    <div v-for="area in areas" :key="area.area_id">
      <div class="pair">
        <span>{{ area.area_name }}</span>
        <small v-if="area.open_count">{{ area.occupied_count }} / {{ area.open_count }} · {{ Number(area.usage_percent) }}%</small>
        <small v-else>{{ area.is_enabled ? '无开放车位' : '已停用' }}</small>
      </div>
      <progress :value="Number(area.usage_percent || 0)" max="100" :aria-label="area.area_name + '使用率'"></progress>
    </div>
  </div>
</template>
<style scoped>
.area-bars {overflow:auto;max-height:var(--empty-height)}
.pair span {overflow-wrap:anywhere}
small {flex-shrink:0}
progress {display:block;appearance:none;border:0;width:100%;height:var(--s);margin-top:var(--s);border-radius:var(--pill);overflow:hidden;background:var(--subtle);accent-color:var(--primary)}
progress::-webkit-progress-bar {background:var(--subtle)}
progress::-webkit-progress-value {background:var(--primary);border-radius:var(--pill)}
</style>
