<script setup lang="ts">
import {computed, ref} from 'vue'
import {Download,Search} from '@lucide/vue'
import {api,isAdmin,useLoad,query} from '../api'
import type {Area,Report,Money} from '../api/types'
import {money,channels} from '../format'
import Heading from '../components/Heading.vue'
import Load from '../components/Load.vue'
import AreaBars from '../components/AreaBars.vue'

const start=ref(''), end=ref('')
const period=ref('')
const {data,error,loading,refresh}=useLoad(async()=>{
  const [report,areas]=await Promise.all([api<Report>('/reports'+period.value),api<Area[]>('/areas')])
  start.value=report.days[0].date
  end.value=report.days.at(-1)!.date
  return {report,areas}
},[period])

function filter(){
  const next=query({date_from:start.value,date_to:end.value})
  if(period.value===next)void refresh()
  else period.value=next
}
function cents(value:Money){return Math.round(Number(value)*100)}
const total=computed(()=>(data.value?.report.days||[]).reduce((s,d)=>({
  entries:s.entries+d.entries,exits:s.exits+d.exits, count:s.count+d.payment_count,
  income:s.income+cents(d.total_revenue),
}),{entries:0, exits:0, count:0, income:0}))
const headings=['日期','入场车辆','出场车辆','临停收入（元）','月卡收入（元）','合计（元）','收款笔数']
function download(){
  const rows=data.value!.report.days.map(d=>[d.date,d.entries,d.exits,d.parking_revenue,d.card_revenue,d.total_revenue,d.payment_count])
  const csv=[headings,...rows].map(row=>row.join(',')).join('\r\n')
  const a=document.createElement('a')
  a.href=URL.createObjectURL(new Blob(['\uFEFF',csv],{type:'text/csv;charset=utf-8'}))
  a.download='停车日报-'+rows[0][0]+'-'+rows.at(-1)![0]+'.csv'
  a.click()
  setTimeout(()=>URL.revokeObjectURL(a.href),0)
}
</script>
<template>
  <Heading :sub="isAdmin?'全场车流和实收金额按自然日统计。':'车流为全场统计，金额仅显示本人实收。'">
    <button class="btn" :disabled="!data || loading" @click="download"><Download/>导出日报</button>
  </Heading>
  <div class="stack">
    <form class="panel toolbar" @submit.prevent="filter">
      <label>开始日期<input required type="date" v-model="start" :max="end || '9999-12-31'"/></label>
      <label>结束日期<input required type="date" v-model="end" :min="start" max="9999-12-31"/></label>
      <button class="btn primary" :disabled="loading"><Search/>查询</button>
      <button type="button" class="btn" @click="start=''; end=''; filter()">最近七天</button>
    </form>
    <Load :loading="loading" :error="error" @retry="refresh">
      <template v-if="data">
        <section class="metrics">
          <article class="panel" v-for="item in [['入场车辆',total.entries],['出场车辆',total.exits],['收款笔数',total.count],['实收合计',money(total.income/100)]]" :key="item[0]">
            <p class="muted">{{item[0]}}</p><p class="value">{{item[1]}}</p>
          </article>
        </section>
        <div class="grid">
          <section class="panel stack"><h2>按收款方式</h2>
            <div class="pair" v-for="(name,key) in channels" :key="key"><span>{{name}}</span><b>{{money(data.report.channels.find(c=>c.channel===key)?.amount ?? 0)}}</b></div>
          </section>
          <section class="panel stack"><h2>当前区域使用率</h2><AreaBars v-if="data.areas.length" :areas="data.areas"/><p v-else class="muted">暂无区域</p></section>
        </div>
        <section class="panel stack"><h2>每日明细</h2><div class="table-wrap">
          <table><thead><tr><th v-for="(h,i) in headings" :key="h" :class="{num:i>0}">{{h}}</th></tr></thead>
            <tbody><tr v-for="d in [...data.report.days].reverse()" :key="d.date">
              <td>{{d.date}}</td><td class="num">{{d.entries}}</td><td class="num">{{d.exits}}</td>
              <td class="num">{{money(d.parking_revenue)}}</td><td class="num">{{money(d.card_revenue)}}</td>
              <td class="num amount">{{money(d.total_revenue)}}</td><td class="num">{{d.payment_count}}</td>
            </tr></tbody>
          </table>
        </div></section>
      </template>
    </Load>
  </div>
</template>
