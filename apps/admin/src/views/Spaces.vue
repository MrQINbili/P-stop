<script setup lang="ts">
import {computed, ref, shallowRef} from 'vue'
import {Grid2x2, List, MapPinned, RefreshCw, CarFront} from '@lucide/vue'
import {api, patch, useAction, useLoad, isAdmin, notify} from '../api'
import {spaceState, serviceStates, duration, displayTime, normalize} from '../format'
import type {Area,Space} from '../api/types'
import Heading from '../components/Heading.vue'
import Load from '../components/Load.vue'
import Modal from '../components/Modal.vue'

const {data,loading,error,refresh}=useLoad(async()=>{
  const [areas,spaces]=await Promise.all([api<Area[]>('/areas'),api<Space[]>('/spaces')])
  return {areas,spaces}
},[],true)
const area = ref<number|''>('')
const state = ref('')
const keyword = ref('')
const asList = ref(false)
const selected = shallowRef<Space>()
const nextState = ref<Space['service_state']>('OPEN')
const type = ref('')
const {busy,issue,run} = useAction()
const base=computed(()=>data.value?.spaces.filter(s=>!area.value || s.area_id===area.value) || [])
const states=['空闲','占用','维修','停用']
const colors:Record<string,string>={'空闲':'good','占用':'info','维修':'warn'}
const filtered=computed(()=>base.value.filter(s=>(!state.value || spaceState(s)===state.value)
  && normalize(s.code+' '+(s.plate || '')).includes(normalize(keyword.value))))
const groups=computed(()=>data.value?.areas.map(a=>({...a, spaces:filtered.value.filter(s=>s.area_id===a.area_id)})).filter(a=>a.spaces.length))
function show(s: Space) {
  selected.value=s
  nextState.value=s.service_state
  type.value=s.space_type
  issue.value=''
}
function save() {
  run(async()=>{
    await patch('/spaces/'+selected.value!.space_id,{service_state:nextState.value,space_type:type.value})
    selected.value=undefined
    notify('车位已更新')
    await refresh()
  })
}
</script>
<template>
  <Heading sub="选择车位查看详情，或直接办理入场与出场。">
    <button class="btn icon" aria-label="刷新车位" title="刷新车位" @click="refresh"><RefreshCw /></button>
    <RouterLink v-if="isAdmin" class="btn" to="/areas"><MapPinned/>区域与车位</RouterLink>
    <RouterLink to="/entry" class="btn primary">车辆入场</RouterLink>
  </Heading>
  <Load :error="error" :loading="loading" @retry="refresh">
    <div class="panel stack" v-if="data">
      <div class="toolbar">
        <label>区域<select v-model="area"><option value="">全部区域</option><option v-for="a in data.areas" :key="a.area_id" :value="a.area_id">{{ a.area_name }}</option></select></label>
        <label class="search">查找车位<input v-model.trim="keyword" type="search" placeholder="车位编号或车牌" /></label>
        <div class="segments layout-toggle">
          <button aria-label="车位图" :class="{selected:!asList}" @click="asList=false"><Grid2x2/></button>
          <button aria-label="车位列表" :class="{selected:asList}" @click="asList=true"><List/></button>
        </div>
      </div>
      <div class="actions filters">
        <button v-for="s in ['',...states]" :key="s" :aria-pressed="s===state" @click="state=s">
          {{ s || '全部' }} {{ s ? base.filter(p=>spaceState(p)===s).length : base.length }}
        </button>
      </div>
      <div class="placeholder" v-if="!filtered.length">
        {{ data.spaces.length?'没有符合条件的车位':'暂无车位，请管理员先创建。' }}
        <RouterLink v-if="isAdmin && !data.spaces.length" to="/areas" class="btn">创建区域与车位</RouterLink>
      </div>
      <div v-else-if="asList" class="table-wrap"><table>
        <thead><tr><th>区域</th><th>车位编号</th><th>类型</th><th>状态</th><th>车牌</th><th>入场时间</th><th>操作</th></tr></thead>
        <tbody><tr v-for="s in filtered" :key="s.space_id">
          <td>{{s.area_name}}</td><td>{{s.code}}</td><td>{{s.space_type}}</td>
          <td><span class="tag" :class="colors[spaceState(s)]">{{spaceState(s)}}</span></td>
          <td>{{s.plate || '—'}}</td><td>{{displayTime(s.entered_at)}}</td><td><button class="link" @click="show(s)">查看详情</button></td>
        </tr></tbody>
      </table></div>
      <template v-else>
        <section class="stack zone" v-for="a in groups" :key="a.area_id">
          <div class="panel-head"><h2>{{a.area_name}}</h2><small>{{a.floor_label}}　{{a.spaces.length}} 个车位</small></div>
          <div class="lots">
            <button v-for="s in a.spaces" :key="s.space_id" class="slot" :class="colors[spaceState(s)]" @click="show(s)">
              <strong>{{s.code}}</strong>
              <span><CarFront v-if="s.occupied"/>{{s.plate || spaceState(s)}}</span>
              <small v-if="s.occupied">占用</small>
            </button>
          </div>
        </section>
      </template>
    </div>
  </Load>
  <Modal v-if="selected" :title="selected.area_name + ' · ' + selected.code" :busy="busy" @close="selected=undefined">
    <form class="stack" @submit.prevent="save">
      <dl class="details">
        <dt>当前状态</dt><dd>{{ spaceState(selected) }}</dd>
        <dt>车位类型</dt><dd>{{selected.space_type}}</dd>
        <template v-if="selected.occupied">
          <dt>车牌号码</dt><dd>{{ selected.plate }}</dd>
          <dt>入场时间</dt><dd>{{ displayTime(selected.entered_at) }}</dd>
          <dt>停车时长</dt><dd>{{ duration(selected.elapsed_seconds ?? 0) }}</dd>
          <dt>入场身份</dt><dd>{{ selected.card_id?'月卡车辆':'临时车辆' }}</dd>
        </template>
      </dl>
      <div class="grid" v-if="isAdmin && !selected.occupied">
        <label>车位类型<input required maxlength="32" v-model.trim="type"/></label>
        <label>服务状态<select v-model="nextState"><option v-for="(s,key) in serviceStates" :key="key" :value="key">{{s}}</option></select></label>
      </div>
      <p class="notice" v-if="!selected.area_enabled">所属区域已停用。</p>
      <p class="error" role="alert" v-if="issue">{{issue}}</p>
      <footer class="dialog-foot">
        <button class="btn" v-if="isAdmin && !selected.occupied && (nextState!==selected.service_state || type!==selected.space_type)" :disabled="busy">保存变更</button>
        <RouterLink v-else-if="selected.is_available" class="btn primary" :to="'/entry?space='+selected.space_id">分配此车位</RouterLink>
        <RouterLink v-else-if="selected.occupied" class="btn primary" :to="'/exit?plate='+selected.plate">查看费用并结算</RouterLink>
        <button v-else type="button" class="btn" @click="selected=undefined">关闭</button>
      </footer>
    </form>
  </Modal>
</template>
<style scoped>
.layout-toggle {margin-left:auto}
.layout-toggle button {display:grid;place-items:center;min-height:var(--pad)}
.filters button {padding:var(--s) var(--m);border-radius:var(--r);color:var(--muted)}
.filters button[aria-pressed=true] {background:var(--ice);color:var(--active);font-weight:600}
.zone {border-top:var(--border);padding-top:var(--l)}
.lots {display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,var(--cell)),1fr));gap:var(--m)}
.slot {display:flex;flex-direction:column;align-items:center;justify-content:center;gap:var(--xs);color:var(--muted);background:var(--subtle);border:var(--border);border-radius:var(--r);padding:var(--m) var(--xs);min-height:var(--space-height);transition:transform var(--fast)}
.slot:hover {transform:translateY(calc(-.5 * var(--xs)));border-color:currentColor}
.slot strong {font-size:var(--large);overflow-wrap:anywhere}
.slot span {display:flex;align-items:center;gap:var(--xs);font-size:var(--small);overflow-wrap:anywhere}
.slot small {color:inherit;font-size:var(--tiny)}
.slot.good {color:var(--teal);background:var(--mint);border-color:var(--mint-border)}
.slot.info {color:var(--active);background:var(--ice);border-color:var(--blue-border)}
.slot.warn {color:var(--amber);background:var(--peach)}
</style>
