<script setup lang="ts">
import { ref,shallowRef,computed,onMounted } from 'vue'
import {useRoute} from 'vue-router'
import {Search,RefreshCw,CircleCheck} from '@lucide/vue'
import {api,post,query,useAction,RequestError} from '../api'
import type {Channel,Stay,Page,Quote,Receipt} from '../api/types'
import {periodText, normalize,channels,displayTime,duration,money,units} from '../format'
import Heading from '../components/Heading.vue'
import ChannelSelect from '../components/ChannelSelect.vue'
import Modal from '../components/Modal.vue'

const plate=ref(String(useRoute().query.plate || ''))
const match=shallowRef<Stay>()
const quote=shallowRef<Quote>()
const receipt=shallowRef<Receipt>()
const confirming=ref(false)
const channel=ref<Channel | ''>('')
const {busy,issue,run}=useAction()
const paid=computed(()=>Number(quote.value?.amount_due)>0)
const free=computed(()=>quote.value && quote.value.billable_seconds<=quote.value.free_minutes*60)
const uncertain=ref(false)

function clear(){
  quote.value=undefined
  receipt.value=undefined
  match.value=undefined
  channel.value=''
  uncertain.value=false
  issue.value=''
}
function lookup(){
  run(async()=>{
    const p=normalize(plate.value)
    clear()
    if(!p)throw new Error('请输入完整的车牌号码。')
    const result=await api<Page<Stay>>('/records'+query({status:'active',plate:p}))
    const exact=result.items.find(r=>r.plate===p)
    if(!exact)throw new Error('未找到对应的在场车辆，请核对完整车牌或停车记录。')
    match.value=exact
    quote.value=await api<Quote>('/records/'+exact.record_id+'/quote')
  })
}
function settle(){
  run(async()=>{
    const q=quote.value!
    try {
      receipt.value=await post<Receipt>('/records/'+q.record_id+'/exit',{expected_amount:q.amount_due,channel:paid.value?channel.value:null})
      quote.value=undefined
    } catch(e) {
      uncertain.value=!(e instanceof RequestError) || e.status===0 || e.status>=500
      quote.value=undefined
      throw e
    } finally { confirming.value=false }
  })
}
onMounted(()=>{ if(plate.value)lookup() })
</script>
<template>
  <Heading sub="输入完整车牌，核实停车费用后办理出场。"><RouterLink to="/active" class="btn">查看在场车辆</RouterLink></Heading>
  <div class="stack">
    <form class="panel toolbar" @submit.prevent="lookup">
      <label class="search">车牌号码<input autocomplete="off" required v-model="plate" @input="clear" :disabled="busy" maxlength="20" placeholder="请输入完整车牌" /></label>
      <button class="btn primary" :disabled="busy"><Search/>{{busy?'请稍候…':'查询费用'}}</button>
      <RouterLink v-if="plate" :to="{path:'/history',query:{plate:normalize(plate)}}" class="btn">核对记录</RouterLink>
    </form>
    <div v-if="issue" class="error" role="alert">{{issue}}<strong v-if="uncertain"> 如已收款，请核对流水，勿再次收款。</strong></div>
    <section class="panel stack" v-if="receipt && match">
      <div class="success inline"><CircleCheck/>{{match.plate}} 已出场，车位已释放。</div>
      <dl class="details">
        <dt>出场时间</dt><dd>{{displayTime(receipt.exited_at)}}</dd>
        <dt>结算金额</dt><dd>{{money(receipt.amount_due)}}</dd>
        <dt>收款方式</dt><dd>{{receipt.channel ? channels[receipt.channel]:'免费放行'}}</dd>
        <template v-if="receipt.payment_id"><dt>流水编号</dt><dd>{{receipt.payment_id}}</dd></template>
      </dl>
      <RouterLink class="btn" to="/active">返回在场车辆</RouterLink>
    </section>
    <div v-if="quote && match" class="grid">
      <section class="panel stack">
        <div class="panel-head"><h2 class="plate">{{match.plate}}</h2><span class="tag info">{{match.card_id?'月卡车辆':'临时车辆'}}</span></div>
        <dl class="details">
          <dt>车位</dt><dd>{{match.area_name}} / {{match.code}}</dd>
          <dt>计费车型</dt><dd>{{match.type_name}}</dd>
          <dt>入场时间</dt><dd>{{displayTime(match.entered_at)}}</dd>
          <dt>计费截至</dt><dd>{{displayTime(quote.quoted_at)}}</dd>
          <dt>停车总时长</dt><dd>{{duration(quote.total_seconds)}}</dd>
          <dt>月卡覆盖</dt><dd>{{duration(quote.covered_seconds)}}</dd>
          <dt>未覆盖时长</dt><dd>{{duration(quote.billable_seconds)}}</dd>
          <dt>免费门槛</dt><dd>{{quote.free_minutes}} 分钟（{{free?'未超过':'已超过'}}）</dd>
        </dl>
        <p class="notice">首 {{periodText(quote.first_minutes)}} {{money(quote.first_fee)}}，其后每 {{periodText(quote.step_minutes)}} {{money(quote.step_fee)}}。每 {{periodText(quote.cap_minutes)}}封顶 {{money(quote.cap_fee)}}。</p>
      </section>
      <form class="panel stack" @submit.prevent="confirming=true">
        <div class="panel-head"><h2>结算明细</h2><button class="link inline" type="button" @click="lookup" :disabled="busy"><RefreshCw/>更新报价</button></div>
        <dl class="details">
          <dt>全程临停原价</dt><dd>{{money(quote.gross_fee)}}</dd>
          <dt>月卡减免</dt><dd>{{money(Number(quote.gross_fee)-Number(quote.amount_due))}}</dd>
          <dt>计入首段</dt><dd>{{money(free ? 0 : quote.first_fee)}}</dd>
          <dt>续费单位数</dt><dd>{{units(quote)}}</dd>
          <dt>应收金额</dt><dd class="value amount">{{money(quote.amount_due)}}</dd>
        </dl>
        <ChannelSelect v-if="paid" v-model="channel"/>
        <p v-else class="success">{{quote.covered_seconds>0?'月卡减免后无需缴费。':'本次无需缴费。'}}</p>
        <button type="submit" class="btn primary large" :disabled="busy">{{paid?'确认收款并出场':'免费放行'}}</button>
      </form>
      <Modal v-if="confirming" title="确认出场" :busy="busy" @close="confirming=false">
        <div class="stack">
          <p>{{match.plate}} · {{match.area_name}} / {{match.code}}</p>
          <p v-if="paid && channel">请确认已通过{{channels[channel]}}收到 <strong>{{money(quote.amount_due)}}</strong>。</p>
          <p v-else>本次免费，确认放行并释放车位吗？</p>
          <footer class="dialog-foot"><button class="btn" @click="confirming=false" :disabled="busy">取消</button>
            <button class="btn primary" @click="settle" :disabled="busy">确认出场</button>
          </footer>
        </div>
      </Modal>
    </div>
  </div>
</template>
