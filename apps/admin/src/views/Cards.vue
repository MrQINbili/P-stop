<script setup lang="ts">
import { computed, ref, shallowRef, watch } from 'vue'
import { useRoute } from 'vue-router'
import { Plus, Search } from '@lucide/vue'
import { api, isAdmin, notify, post, query, useAction, useList, useLoad } from '../api'
import type { Card, Channel, Page, Plan, Term, Vehicle } from '../api/types'
import { cardStates, channels, displayTime, money, normalize } from '../format'
import ChannelSelect from '../components/ChannelSelect.vue'
import Heading from '../components/Heading.vue'
import Load from '../components/Load.vue'
import Modal from '../components/Modal.vue'
import Pager from '../components/Pager.vue'

type CardRow = Card & {remaining_days:number}
const route = useRoute()
const plate = ref(normalize(String(route.query.plate ?? '')))
const {data, loading, error, page, size, refresh, search} = useList<CardRow>('/cards', {plate:plate.value})
const {busy, issue, run} = useAction()
const mode = ref<'issue'|'renew'|'terms'|'disable'|''>('')
const current = shallowRef<CardRow>()
const lookup = ref('')
const match = ref('')
const planId = ref<number|''>('')
const channel = ref<Channel|''>('')
const confirmed = ref(false)
const billing = computed(()=>mode.value==='issue' || mode.value==='renew')
const title = computed(()=>mode.value==='issue' ? '新办月卡' : mode.value==='renew' ? '月卡续费' :
  mode.value==='terms' ? '权益明细' : '停用月卡')

const terms = useLoad(async()=>mode.value==='terms' && current.value
  ? api<Term[]>('/cards/'+current.value.card_id+'/terms') : [], [mode,current])
const packages = useLoad(async()=>billing.value ? api<Plan[]>('/packages') : [], [billing])
const check = useLoad(async()=>{
  if (mode.value!=='issue' || !match.value) return
  const key=match.value
  const filter=query({plate:key,page_size:1})
  const [vehicles, cards] = await Promise.all([
    api<Page<Vehicle>>('/vehicles'+filter), api<Page<CardRow>>('/cards'+filter),
  ])
  return {
    vehicle:vehicles.items.find(v=>v.plate===key),
    card:cards.items.find(c=>c.plate===key && c.status!=='DISABLED'),
  }
}, [mode,match])

const vehicle = computed(()=>mode.value==='renew' ? current.value : check.data.value?.vehicle)
const plans = computed(()=>packages.data.value?.filter(p=>p.is_enabled && p.type_id===vehicle.value?.type_id) ?? [])
const selected = computed(()=>plans.value.find(p=>p.package_id===planId.value))
watch([planId,channel],()=>{confirmed.value=false})

function find(value:string) {
  plate.value=normalize(value)
  search({plate:plate.value})
}
function open(action:typeof mode.value,item?:CardRow) {
  mode.value=action
  current.value=item
  lookup.value=action==='issue' ? normalize(plate.value) : ''
  match.value=lookup.value
  clearCharge()
}
function clearCharge() {
  planId.value=''
  channel.value=''
  confirmed.value=false
  issue.value=''
}
function findVehicle() {
  clearCharge()
  const value = normalize(lookup.value)
  if (value && match.value===value) void check.refresh()
  else match.value=value
}
function close() {
  mode.value=''
  current.value=undefined
}
function save() {
  run(async()=>{
    const card=current.value, car=vehicle.value, plan=selected.value
    if (mode.value==='disable' && card) {
      await post('/cards/'+card.card_id+'/disable')
      notify('月卡已停用')
      close()
      await refresh()
      return
    }
    if (!car || !plan || !channel.value || !confirmed.value) throw new Error('请先核对车辆、套餐和实收。')
    const charge={package_id:plan.package_id,confirmed_amount:plan.price,channel:channel.value}
    const receipt = card
      ? await post<{valid_until:string}>('/cards/'+card.card_id+'/renew',{...charge,expected_term_id:card.term_id})
      : await post<{valid_until:string}>('/cards',{...charge,vehicle_id:car.vehicle_id})
    notify((card ? '已续费' : '已开卡') + '，有效至 ' + displayTime(receipt.valid_until))
    close()
    find(car.plate)
  })
}
</script>

<template>
  <Heading sub="按车牌办理月卡，查看到期时间和历次续费。">
    <RouterLink v-if="isAdmin" class="btn" to="/pricing?tab=plans">月卡套餐</RouterLink>
    <button class="btn primary" @click="open('issue')"><Plus/>新办月卡</button>
  </Heading>
  <section class="panel stack">
    <form class="toolbar" @submit.prevent="find(plate)">
      <label class="search">车牌号码<input v-model="plate" type="search" maxlength="20" placeholder="输入全部或部分车牌" /></label>
      <button class="btn primary"><Search/>查询</button>
      <button class="btn" type="button" @click="find('')">重置</button>
    </form>
    <Load :loading="loading" :error="error" :empty="!data?.items.length" hint="暂无匹配的月卡" @retry="refresh">
      <div class="table-wrap">
        <table>
          <thead><tr><th>车牌号码</th><th>最新套餐</th><th>到期时间</th><th>状态</th><th>操作</th></tr></thead>
          <tbody><tr v-for="card in data?.items" :key="card.card_id">
            <td><span class="plate">{{ card.plate }}</span><br/><small>卡号 #{{ card.card_id }}</small></td>
            <td>{{ card.package_name }}<br/><small>{{ card.type_name }}</small></td>
            <td>{{ displayTime(card.valid_until) }}<br/>
              <small v-if="card.status==='ACTIVE'">{{ card.remaining_days===0?'今天到期':card.remaining_days===1?'明天到期':card.remaining_days+' 天后到期' }}</small>
              <small v-else-if="card.disabled_at">停用时间 {{ displayTime(card.disabled_at) }}</small>
            </td>
            <td><span class="tag" :class="{good:card.status==='ACTIVE',warn:card.status==='EXPIRED'}">{{ cardStates[card.status] }}</span></td>
            <td><div class="actions">
              <button class="link" @click="open('terms',card)">权益明细</button>
              <button v-if="card.status!=='DISABLED'" class="link" @click="open('renew',card)">续费</button>
              <button v-if="isAdmin && card.status!=='DISABLED'" class="link danger" @click="open('disable',card)">停用</button>
            </div></td>
          </tr></tbody>
        </table>
      </div>
    </Load>
    <Pager v-if="data && !loading" v-model="page" :size="size" :total="data.total" />
  </section>

  <Modal v-if="mode" :key="mode" :title="title" :busy="busy" :wide="mode==='terms'" @close="close">
    <div v-if="mode==='terms' && current" class="stack">
      <h3>{{ current.plate }} · 卡号 #{{ current.card_id }}</h3>
      <p v-if="current.disabled_at" class="notice">已于 {{ displayTime(current.disabled_at) }} 停用，以下为原权益期。</p>
      <Load :loading="terms.loading.value" :error="terms.error.value" :empty="!terms.data.value?.length" @retry="terms.refresh">
        <div class="table-wrap">
          <table>
            <thead><tr><th>业务</th><th>套餐</th><th>权益起止</th><th>收款方式</th><th class="num">实收</th></tr></thead>
            <tbody><tr v-for="term in terms.data.value" :key="term.term_id">
              <td>{{ term.term_kind==='ISSUE'?'新办':'续费' }} #{{ term.term_id }}</td>
              <td>{{ term.package_name }}</td><td>{{ displayTime(term.valid_from) }}<br/>至 {{ displayTime(term.valid_until) }}</td>
              <td>{{ term.channel ? channels[term.channel] : '—' }}</td>
              <td class="num">{{ money(term.amount) }}</td>
            </tr></tbody>
          </table>
        </div>
      </Load>
      <small v-if="!isAdmin">仅显示本人经办的收款信息。</small>
    </div>
    <form v-else class="stack" @submit.prevent="save">
      <template v-if="mode==='disable' && current">
        <p>确定停用 <strong>{{ current.plate }}</strong> 的月卡 #{{ current.card_id }} 吗？</p>
        <p class="notice">停用后立即停止减免，保留原有权益与收款记录。该卡无法再续费。</p>
      </template>
      <template v-if="mode==='issue'">
        <div class="toolbar">
          <label class="search">车牌号码
            <input v-model="lookup" maxlength="20" required placeholder="请输入完整车牌" :disabled="busy"
              @input="match='';clearCharge()" @keydown.enter.prevent="findVehicle()" />
          </label>
          <button class="btn" type="button" :disabled="busy || !normalize(lookup)" @click="findVehicle()">查找车辆</button>
        </div>
        <Load v-if="match" :loading="check.loading.value" :error="check.error.value" @retry="check.refresh">
          <div v-if="check.data.value?.card" class="notice">
            {{ match }} 已有月卡。
            <button type="button" class="link" @click="open('renew',check.data.value.card)">办理续费</button>
          </div>
          <div v-else-if="!vehicle" class="notice">
            未查到该车档案。<RouterLink :to="{path:'/vehicles',query:{plate:match}}">前往建档</RouterLink>
          </div>
        </Load>
      </template>
      <template v-if="billing && vehicle && !check.data.value?.card">
        <dl class="details">
          <dt>办理车辆</dt><dd>{{ vehicle.plate }} · {{ vehicle.type_name }}</dd>
          <template v-if="current">
            <dt>原到期时间</dt><dd>{{ displayTime(current.valid_until) }}</dd>
            <dt>续费起算</dt><dd>{{ current.status==='ACTIVE' ? '从原到期时间顺延' : '从本次办理时间起算' }}</dd>
          </template>
        </dl>
        <Load :loading="packages.loading.value" :error="packages.error.value" @retry="packages.refresh">
          <p v-if="!plans.length" class="notice">该车型暂无可用套餐。
            <RouterLink v-if="isAdmin" to="/pricing?tab=plans">前往添加套餐</RouterLink><span v-else>请联系管理员。</span>
          </p>
          <template v-else>
            <label>月卡套餐
              <select v-model="planId" required :disabled="busy">
                <option value="" disabled>请选择套餐</option>
                <option v-for="plan in plans" :key="plan.package_id" :value="plan.package_id">
                  {{ plan.package_name }} · {{ plan.months }} 个月 · {{ money(plan.price) }}
                </option>
              </select>
            </label>
            <template v-if="selected">
              <fieldset class="method" :disabled="busy"><ChannelSelect v-model="channel"/></fieldset>
              <label class="inline"><input type="checkbox" v-model="confirmed" required :disabled="busy || !channel" />
                已确认收款 <strong class="amount">{{ money(selected.price) }}</strong>
              </label>
            </template>
          </template>
        </Load>
      </template>
      <p class="error" v-if="issue" role="alert">{{ issue }}</p>
      <footer class="dialog-foot">
        <button type="button" class="btn" :disabled="busy" @click="close">取消</button>
        <button v-if="mode==='disable'" class="btn danger" :disabled="busy">确认停用</button>
        <button v-else class="btn primary" :disabled="busy || !selected || !confirmed || !channel">{{ mode==='issue'?'确认开卡':'确认续费' }}</button>
      </footer>
    </form>
  </Modal>
</template>

<style scoped>
.method {padding:0;border:0;min-width:0}
</style>
