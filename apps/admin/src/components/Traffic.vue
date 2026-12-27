<script setup lang="ts">
import {computed} from 'vue'
import type {Day} from '../api/types'
const props = defineProps<{days:Day[]}>()
const ceiling = computed(()=>Math.max(1,...props.days.flatMap(day=>[day.entries,day.exits])))
</script>

<template>
  <div class="panel-head">
    <h2>近七日车流</h2>
    <div class="inline"><small>入场</small><small>出场</small></div>
  </div>
  <div class="chart" role="list">
    <div v-for="day in days" :key="day.date" class="day" role="listitem"
      :aria-label="day.date+' 入场 '+day.entries+' 辆，出场 '+day.exits+' 辆'"
      :title="day.date+' 入场 '+day.entries+' 辆，出场 '+day.exits+' 辆'">
      <div class="bars">
        <div :style="{height:(day.entries/ceiling*100)+'%'}"><span>{{ day.entries }}</span></div>
        <div :style="{height:(day.exits/ceiling*100)+'%'}"><span>{{ day.exits }}</span></div>
      </div>
      <time>{{ day.date.slice(5).replace('-','/') }}</time>
    </div>
  </div>
</template>
<style scoped>
.chart {display:grid;grid-template-columns:repeat(7,minmax(0,1fr));gap:var(--xs);padding-top:var(--xxl)}
.day {text-align:center;color:var(--muted);font-size:var(--tiny)}
.bars {display:flex;gap:var(--xs);height:calc(var(--chart) - var(--block));margin-bottom:var(--s);align-items:flex-end;justify-content:center;border-bottom:var(--border)}
.bars div {position:relative;width:min(var(--xl),36%);border-radius:var(--xs) var(--xs) 0 0;background:var(--primary)}
.bars span {position:absolute;bottom:100%;left:50%;transform:translateX(-50%)}
.bars div+div,small+small::before {background:var(--green)}
small::before {content:"";display:inline-block;width:var(--s);height:var(--s);background:var(--primary);border-radius:50%;margin-right:var(--xs)}
@media (max-width:44rem) {.bars span {display:none}}
</style>
