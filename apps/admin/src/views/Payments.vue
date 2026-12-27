<script setup lang="ts">
import { onScopeDispose, reactive } from 'vue'
import { useRoute } from 'vue-router'
import { Download, Search } from '@lucide/vue'
import { api, isAdmin, query, useAction, useList } from '../api'
import type { Page, Payment } from '../api/types'
import { channels, displayTime, money, normalize } from '../format'
import Heading from '../components/Heading.vue'
import Load from '../components/Load.vue'
import Pager from '../components/Pager.vue'

const route = useRoute()
const blank = {plate:'',channel:'',kind:'',date_from:'',date_to:''}
const date = String(route.query.date || '')
const form = reactive({...blank, plate:normalize(String(route.query.plate ?? '')),date_from:date,date_to:date})
const {busy,issue,run} = useAction()
let filters={...form}
let closed=false
onScopeDispose(()=>{closed=true})
const {data, loading, error, page, size, refresh, search} = useList<Payment>('/payments', filters)
function kindLabel(item:Payment) {
  return item.kind==='parking' ? '停车费' : item.term_kind==='ISSUE' ? '月卡新办' : '月卡续费'
}
function find() {
  issue.value=''
  form.plate=normalize(form.plate)
  filters={...form}
  search(filters)
}
function reset() {
  Object.assign(form,blank)
  find()
}
// 输出当前已查询条件的全部页，逐格转义引号及电子表格公式前缀。
function csvCell(raw:string | number) {
  const text=String(raw).replace(/^[\s\uFEFF]*[=+@\-＝＋＠－]/u, value=>"'"+value)
  return '"'+text.replaceAll('"','""')+'"'
}
function download() {
  run(async()=>{
    const scope=filters
    const expected=data.value?.total ?? 0
    const ids=new Set<number>()
    const lines=['流水号,收款时间,车牌号码,类型,收款方式,实收金额（元）,经办人,停车记录号,权益期编号,月卡套餐']
    for (let n=1;ids.size<expected;n++) {
      const batch=await api<Page<Payment>>('/payments'+query({...scope,page:n,page_size:100}))
      if (closed) return
      if (batch.total!==expected || !batch.items.length || batch.items.some(row=>ids.has(row.payment_id))) {
        throw new Error('收款记录已变化，请重新查询后再导出。')
      }
      for (const row of batch.items) {
        ids.add(row.payment_id)
        lines.push([row.payment_id,displayTime(row.paid_at),row.plate,kindLabel(row),channels[row.channel],
          row.amount,row.operator_name,row.record_id ?? '',row.term_id ?? '',row.package_name ?? ''].map(csvCell).join(','))
      }
    }
    const file=document.createElement('a')
    file.href=URL.createObjectURL(new Blob(['\uFEFF',lines.join('\r\n')],{type:'text/csv;charset=utf-8'}))
    file.download='收款流水.csv'
    file.click()
    setTimeout(()=>URL.revokeObjectURL(file.href),0)
  })
}
</script>

<template>
  <Heading :sub="isAdmin ? '按实际收款时间查询全场停车费与月卡收入。' : '仅显示由本人经办的收款。'">
    <button class="btn" :disabled="busy || !data?.total || loading" @click="download"><Download/>{{ busy?'导出中…':'导出查询结果' }}</button>
  </Heading>
  <section class="panel stack">
    <form class="toolbar" @submit.prevent="find">
      <label class="search">车牌号码<input v-model="form.plate" type="search" maxlength="20" placeholder="输入全部或部分车牌" /></label>
      <label>收款类型
        <select v-model="form.kind">
          <option value="">全部类型</option><option value="parking">停车费</option><option value="card">月卡费</option>
        </select>
      </label>
      <label>收款方式
        <select v-model="form.channel">
          <option value="">全部方式</option>
          <option v-for="(name,key) in channels" :key="key" :value="key">{{ name }}</option>
        </select>
      </label>
      <label>开始日期<input v-model="form.date_from" type="date" :max="form.date_to || undefined" /></label>
      <label>结束日期<input v-model="form.date_to" type="date" :min="form.date_from || undefined" /></label>
      <button class="btn primary" :disabled="busy"><Search/>查询</button>
      <button type="button" class="btn" :disabled="busy" @click="reset">重置</button>
    </form>
    <p class="error" role="alert" v-if="issue">{{ issue }}</p>
    <Load :loading="loading" :error="error" :empty="!data?.items.length" hint="暂无匹配的收款流水" @retry="refresh">
      <div class="table-wrap">
        <table>
          <thead><tr><th>流水号</th><th>收款时间</th><th>车牌号码</th><th>类型</th><th>收款方式</th><th class="num">实收金额</th><th>经办人</th><th>关联业务</th></tr></thead>
          <tbody><tr v-for="item in data?.items" :key="item.payment_id">
            <td>#{{ item.payment_id }}</td>
            <td>{{ displayTime(item.paid_at) }}</td>
            <td class="plate">{{ item.plate }}</td>
            <td><span class="tag" :class="item.kind==='card' ? 'info':'good'">
              {{ kindLabel(item) }}
            </span></td>
            <td>{{ channels[item.channel] }}</td>
            <td class="num amount">{{ money(item.amount) }}</td>
            <td>{{ item.operator_name }}</td>
            <td>
              <RouterLink v-if="item.kind==='parking'" :to="{path:'/history',query:{plate:item.plate}}">停车记录 #{{ item.record_id }}</RouterLink>
              <RouterLink v-else :to="{path:'/cards',query:{plate:item.plate}}">{{ item.package_name }} · 权益 #{{ item.term_id }}</RouterLink>
            </td>
          </tr></tbody>
        </table>
      </div>
    </Load>
    <Pager v-if="data && !loading" v-model="page" :size="size" :total="data.total" />
  </section>
</template>
