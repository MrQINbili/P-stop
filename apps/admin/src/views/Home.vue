<script setup lang="ts">
import {computed} from 'vue'
import {CarFront, CircleParking, ArrowDownLeft, ArrowUpRight, ArrowRight, Wallet, RefreshCw, Plus, CreditCard} from '@lucide/vue'
import {api,isAdmin,useLoad} from '../api'
import type {Area,Report,Page,Stay,Plan} from '../api/types'
import {displayTime, money} from '../format'
import Heading from '../components/Heading.vue'
import Load from '../components/Load.vue'
import Traffic from '../components/Traffic.vue'
import AreaBars from '../components/AreaBars.vue'

const {data, loading, error, refresh} = useLoad(async()=>{
  const [areas,report,recent,packages] = await Promise.all([
    api<Area[]>('/areas'),api<Report>('/reports'),api<Page<Stay>>('/records?page_size=5'),
    isAdmin.value ? api<Plan[]>('/packages') : Promise.resolve([]),
  ])
  return {
    areas, report, recent:recent.items, today:report.days.at(-1)!,
    available:areas.reduce((n,a)=>n+a.available_count,0),
    total:areas.reduce((n,a)=>n+a.total_count,0),
    used:areas.reduce((n,a)=>n+a.occupied_count,0),
    noPlan:!packages.some(p=>p.is_enabled),
  }
},[],true)
const metrics=computed(()=>{
  const x=data.value
  if(!x) return []
  return [
    {label:'可用车位', value:x.available, hint:'车位总数 '+x.total, icon:CircleParking, to:'/spaces', tone:'green'},
    {label:'在场车辆', value:x.used, hint:'查看在场车辆', icon:CarFront, to:'/active', tone:'blue'},
    {label:'今日入场', value:x.today.entries, hint:'出场 '+x.today.exits+' 辆', icon:ArrowDownLeft, to:'/history?date='+x.today.date, tone:'purple'},
    {label:isAdmin.value?'今日实收':'今日我的实收', value:money(x.today.total_revenue), hint:'收款 '+x.today.payment_count+' 笔', icon:Wallet, to:'/payments?date='+x.today.date, tone:'gold'},
  ]
})
</script>

<template>
  <Heading :sub="data ? data.report.today+' · 今日运营概览' : undefined">
    <button class="btn icon" title="刷新数据" aria-label="刷新数据" @click="refresh"><RefreshCw /></button>
    <RouterLink class="btn" to="/exit"><ArrowUpRight />出场结算</RouterLink>
    <RouterLink class="btn primary" to="/entry"><ArrowDownLeft />车辆入场</RouterLink>
  </Heading>
  <Load :loading="loading" :error="error" @retry="refresh">
    <div class="stack" v-if="data">
      <section v-if="isAdmin && (!data.total || data.noPlan)" class="intro panel panel-head">
        <div>
          <h2>{{ !data.total ? '先为停车场添加车位' : '设置月卡套餐' }}</h2>
          <p>{{ !data.total ? '按区域批量生成编号，建好后即可登记车辆。' : '临停业务已可使用。办理月卡前，请先设置有效期和价格。' }}</p>
        </div>
        <RouterLink v-if="!data.total" class="btn primary" to="/areas"><Plus />{{ data.areas.length ? '批量建位' : '创建区域与车位' }}</RouterLink>
        <RouterLink v-else class="btn" to="/pricing?tab=plans"><CreditCard />设置套餐</RouterLink>
      </section>
      <section class="metrics">
        <RouterLink v-for="m in metrics" :key="m.label" :to="m.to" class="panel kpi">
          <div class="pair"><span>{{ m.label }}</span><i :class="m.tone"><component :is="m.icon" /></i></div>
          <p class="value">{{ m.value }}</p>
          <small>{{ m.hint }} <ArrowRight /></small>
        </RouterLink>
      </section>
      <div class="grid summary">
        <section class="panel stack"><Traffic :days="data.report.days"/></section>
        <section class="panel stack">
          <div class="panel-head"><h2>区域使用率</h2><RouterLink to="/spaces">查看车位</RouterLink></div>
          <AreaBars v-if="data.areas.length" :areas="data.areas"/>
          <div class="placeholder" v-else><CircleParking />暂无停车区域</div>
        </section>
      </div>
      <section class="panel stack">
        <div class="panel-head"><h2>最近停车记录</h2><RouterLink to="/history">全部记录</RouterLink></div>
        <div class="table-wrap" v-if="data.recent.length">
          <table>
            <thead><tr><th>车牌号码</th><th>所在区域</th><th>车位</th><th>入场时间</th><th>状态</th><th>操作</th></tr></thead>
            <tbody>
              <tr v-for="r in data.recent" :key="r.record_id">
                <td class="plate">{{ r.plate }}</td><td>{{ r.area_name }}</td><td>{{ r.code }}</td><td>{{ displayTime(r.entered_at) }}</td>
                <td><span class="tag" :class="{good:!r.exited_at}">{{ r.exited_at?'已出场':'在场' }}</span></td>
                <td><RouterLink :to="r.exited_at?'/history?plate='+r.plate:'/exit?plate='+r.plate">{{ r.exited_at ? '查记录':'去结算' }}</RouterLink></td>
              </tr>
            </tbody>
          </table>
        </div>
        <div v-else class="placeholder"><CarFront />暂无停车记录</div>
      </section>
    </div>
  </Load>
</template>
<style scoped>
.intro {background:var(--ice);border-color:var(--blue-border)}
.intro h2 {color:var(--active)}
.intro p {margin-top:var(--xs);color:var(--muted)}
.kpi {display:flex;flex-direction:column;gap:var(--s);color:var(--ink);transition:border-color var(--fast)}
.kpi:hover {text-decoration:none!important;border-color:var(--nav-accent)}
.kpi .pair {color:var(--muted);font-weight:550}
.kpi small {display:flex;align-items:center;gap:var(--xs)}
.kpi small svg {width:var(--text)}
.kpi i {display:grid;place-items:center;width:var(--pad);height:var(--pad);border-radius:var(--r)}
.green {color:var(--teal);background:var(--mint)}
.blue {color:var(--primary);background:var(--ice)}
.purple {color:var(--active);background:var(--subtle)}
.gold {color:var(--amber);background:var(--peach)}
@media(min-width:76.01rem) {.summary {grid-template-columns:minmax(0,1.5fr) minmax(0,1fr)}}
</style>
