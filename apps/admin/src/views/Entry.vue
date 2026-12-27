<script setup lang="ts">
import {ref, computed, watch} from 'vue'
import {useRoute,useRouter} from 'vue-router'
import {CarFront, Shuffle} from '@lucide/vue'
import {api,post,notify,useLoad,useAction,query,problem} from '../api'
import type {Space,Vehicle,Rule,Page,Card} from '../api/types'
import {periodText, normalize,money} from '../format'
import Heading from '../components/Heading.vue'
import Load from '../components/Load.vue'

const route=useRoute(), router=useRouter()
const plate=ref(String(route.query.plate || ''))
const area=ref<number|''>('')
const space=ref(Number(route.query.space) || 0)
const type=ref<number|''>('')
const {busy,issue,run}=useAction()
const {data,loading,error,refresh}=useLoad(async()=>{
  const [all,rules]=await Promise.all([api<Space[]>('/spaces'),api<Rule[]>('/rules')])
  return {all:all.filter(s=>s.is_available),rules:rules.filter(r=>r.is_current)}
})
const areas=computed(()=>new Map(data.value?.all.map(s=>[s.area_id,s.area_name])))
const vacant=computed(()=>data.value?.all.filter(s=>!area.value || area.value===s.area_id) || [])
const chosen=computed(()=>vacant.value.find(s=>s.space_id===space.value))
const current=computed(()=>data.value?.rules.find(r=>r.type_id===type.value))
const vehicle=ref<Vehicle>()
const card=ref<Card>()
const looking=ref(false)
const lookupError=ref('')
const normalized=computed(()=>normalize(plate.value))
watch([normalized,data],async([v,d],_,onCleanup)=>{
  let valid=true
  onCleanup(()=>{valid=false})
  lookupError.value=''
  vehicle.value=undefined
  card.value=undefined
  type.value=d?.rules.length===1 ? d.rules[0].type_id : ''
  looking.value=false
  if (!d || ![7,8].includes(v.length)) return
  looking.value=true
  try {
    const [vehicles,cards]=await Promise.all([api<Page<Vehicle>>('/vehicles'+query({plate:v})),api<Page<Card>>('/cards'+query({plate:v}))])
    if(!valid)return
    vehicle.value=vehicles.items.find(x=>x.plate===v)
    card.value=cards.items.find(x=>x.plate===v && x.status==='ACTIVE')
    if(vehicle.value) type.value=vehicle.value.type_id
  } catch(e) { if(valid) lookupError.value=problem(e) }
  finally { if(valid) looking.value=false }
})
watch(data,(d)=>{
  const requested=d?.all.find(s=>s.space_id===space.value)
  if(requested) area.value=requested.area_id
  else { space.value=0; if(!areas.value.has(Number(area.value))) area.value='' }
})
function enter() {
  run(async()=>{
    if (![7,8].includes(normalized.value.length)) throw new Error('请输入完整的普通或新能源车牌。')
    if (!chosen.value || !current.value) throw new Error('请选择空闲车位和有生效费率的车型。')
    const p=normalized.value
    const code=chosen.value.code
    await post('/entries',{plate:p,space_id:space.value,type_id:type.value})
    notify(p+' 已入场 · '+code)
    await router.replace('/active?plate='+encodeURIComponent(p))
  })
}
</script>
<template>
  <Heading sub="按车牌核对车辆档案与月卡资格。"><RouterLink class="btn" to="/spaces">查看车位图</RouterLink></Heading>
  <Load :loading="loading" :error="error" @retry="refresh">
    <div class="grid" v-if="data">
      <form class="panel stack" @submit.prevent="enter">
        <h2>入场登记</h2>
        <label>车牌号码<input v-model.trim="plate" required maxlength="20" autocomplete="off" placeholder="请输入普通或新能源车牌" /></label>
        <small v-if="looking">正在查询车辆…</small>
        <p v-else-if="lookupError" class="error">{{lookupError}}</p>
        <p class="notice" v-else-if="vehicle?.active_record_id">该车已在场。<RouterLink :to="'/exit?plate='+normalized">办理出场</RouterLink></p>
        <p v-else-if="[7,8].includes(normalized.length)" class="notice">{{vehicle?'已匹配车辆档案':'首次登记，入场时将创建车辆档案'}} · {{card?'有效月卡':'临时停车'}}</p>
        <label>计费车型<select v-model="type" required :disabled="!!vehicle">
          <option value="" disabled>选择车型</option>
          <option v-if="vehicle && !current" :value="vehicle.type_id">{{vehicle.type_name}}（无有效费率）</option>
          <option v-for="r in data.rules" :key="r.type_id" :value="r.type_id">{{r.type_name}}</option>
        </select></label>
        <label>停车区域<select v-model="area" @change="space=0">
          <option value="">全部区域</option><option v-for="[id,name] of areas" :key="id" :value="id">{{name}}</option>
        </select></label>
        <label>空闲车位<select v-model="space" required>
          <option :value="0" disabled>选择车位</option>
          <option v-for="s in vacant" :key="s.space_id" :value="s.space_id">{{s.area_name}} · {{s.code}} · {{s.space_type}}</option>
        </select></label>
        <div class="pair"><small>当前可用 {{vacant.length}} 个</small>
          <button type="button" class="link inline" :disabled="!vacant.length || busy" @click="space=vacant[0].space_id"><Shuffle/>分配首个空位</button>
        </div>
        <div class="actions" v-if="!vacant.length || issue || lookupError"><button class="link" type="button" @click="refresh">重新查询车位与车辆</button></div>
        <p class="error" role="alert" v-if="issue">{{issue}}</p>
        <button class="btn primary large" :disabled="busy || looking || !!lookupError || !!vehicle?.active_record_id || !chosen || !current">确认入场</button>
      </form>
      <section class="panel stack preview">
        <h2>登记信息</h2>
        <div class="preview-plate"><CarFront/><span>{{normalized || '等待输入车牌'}}</span></div>
        <dl class="details">
          <dt>分配车位</dt><dd>{{chosen ? chosen.area_name+' · '+chosen.code : '未选择'}}</dd>
          <dt>停车身份</dt><dd>{{looking || lookupError || !normalized ? '待核对' : card?'月卡车辆':'临时车辆'}}</dd>
          <template v-if="current">
            <dt>免费时长</dt><dd>{{current.free_minutes}} 分钟</dd>
            <dt>首段费用</dt><dd>{{periodText(current.first_minutes)}} · {{money(current.first_fee)}}</dd>
            <dt>续费标准</dt><dd>每 {{periodText(current.step_minutes)}} {{money(current.step_fee)}}</dd>
            <dt>周期封顶</dt><dd>每 {{periodText(current.cap_minutes)}} {{money(current.cap_fee)}}</dd>
          </template>
        </dl>
        <p v-if="!data.rules.length || (vehicle && !current)" class="error">该车型尚无生效费率，请联系管理员。</p>
        <p v-if="!data.all.length" class="notice">暂无可用车位，请先核对区域或等待车辆出场。</p>
      </section>
    </div>
  </Load>
</template>
<style scoped>
.preview {align-self:start}
.preview-plate {display:flex;align-items:center;gap:var(--m);padding:var(--xl);background:var(--ice);color:var(--active);border-radius:var(--r);font-size:var(--xl);font-weight:600;overflow-wrap:anywhere}
.preview-plate svg {width:var(--xxl);height:var(--xxl)}
</style>
