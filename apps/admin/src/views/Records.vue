<script setup lang="ts">
import {reactive,shallowRef} from 'vue'
import {useRoute} from 'vue-router'
import {RefreshCw,Search} from '@lucide/vue'
import {useList} from '../api'
import type {Stay} from '../api/types'
import {displayTime, duration, money, channels} from '../format'
import Heading from '../components/Heading.vue'
import Load from '../components/Load.vue'
import Modal from '../components/Modal.vue'
import Pager from '../components/Pager.vue'

const route=useRoute()
const active=route.path==='/active'
const date=String(route.query.date || '')
const filters=reactive({plate:String(route.query.plate || ''),status:active?'active':'',date_from:date,date_to:date})
const {data,loading,error,refresh,search,page,size}=useList<Stay>('/records',{...filters})
const selected=shallowRef<Stay>()
function reset() {
  Object.assign(filters,{plate:'',status:active?'active':'',date_from:'',date_to:''})
  search(filters)
}
</script>
<template>
  <Heading :sub="active?'查看尚未出场的车辆和当前停车时长。':'按车牌、入场日期和出场状态查询。'">
    <button type="button" class="btn icon" aria-label="刷新记录" title="刷新记录" @click="refresh"><RefreshCw/></button>
    <RouterLink v-if="active" class="btn primary" to="/entry">车辆入场</RouterLink>
  </Heading>
  <section class="panel stack">
    <form class="toolbar" @submit.prevent="search(filters)">
      <label class="search">车牌号码<input type="search" v-model.trim="filters.plate" placeholder="输入完整或部分车牌" maxlength="64" /></label>
      <template v-if="!active">
        <label>入场日期从<input type="date" v-model="filters.date_from" :max="filters.date_to || '9999-12-31'"/></label>
        <label>到<input type="date" v-model="filters.date_to" :min="filters.date_from" max="9999-12-31"/></label>
        <label>停车状态<select v-model="filters.status"><option value="">全部</option><option value="active">在场</option><option value="closed">已出场</option></select></label>
      </template>
      <button class="btn primary"><Search/>查询</button>
      <button type="button" class="btn" @click="reset">重置</button>
    </form>
    <Load :error="error" :loading="loading" :empty="!data?.items.length" hint="未找到符合条件的停车记录" @retry="refresh">
      <div class="table-wrap">
        <table>
          <thead><tr><th>车牌号码</th><th>区域 / 车位</th><th>入场时间</th><th v-if="!active">出场时间</th><th>停车时长</th><th>{{active?'入场身份':'应收金额'}}</th><th>操作</th></tr></thead>
          <tbody><tr v-for="r in data?.items" :key="r.record_id">
            <td class="plate">{{r.plate}}</td><td>{{r.area_name}} / {{r.code}}</td><td>{{displayTime(r.entered_at)}}</td>
            <td v-if="!active"><span v-if="!r.exited_at" class="tag good">在场</span><template v-else>{{displayTime(r.exited_at)}}</template></td>
            <td>{{duration(r.elapsed_seconds)}}</td>
            <td>{{active?(r.card_id?'月卡':'临停'):money(r.amount_due)}}</td>
            <td><div class="actions">
              <button class="link" @click="selected=r">详情</button>
              <RouterLink v-if="!r.exited_at" :to="{path:'/exit',query:{plate:r.plate}}">结算</RouterLink>
            </div></td>
          </tr></tbody>
        </table>
      </div>
    </Load>
    <Pager v-if="data" v-model="page" :total="data.total" :size="size"/>
  </section>
  <Modal v-if="selected" :title="selected.plate+' · 停车详情'" @close="selected=undefined">
    <div class="stack">
      <dl class="details">
        <dt>记录编号</dt><dd>{{selected.record_id}}</dd>
        <dt>车型</dt><dd>{{selected.type_name}}</dd>
        <dt>入场身份</dt><dd>{{selected.card_id?'月卡车辆':'临时车辆'}}</dd>
        <dt>车位</dt><dd>{{selected.area_name}} / {{selected.code}}</dd>
        <dt>入场时间</dt><dd>{{displayTime(selected.entered_at)}}</dd>
        <dt>入场经办人</dt><dd>{{selected.entered_by_name}}</dd>
        <dt>停车时长</dt><dd>{{duration(selected.elapsed_seconds)}}</dd>
        <template v-if="selected.exited_at">
          <dt>出场时间</dt><dd>{{displayTime(selected.exited_at)}}</dd>
          <dt>出场经办人</dt><dd>{{selected.exited_by_name}}</dd>
          <dt>原价</dt><dd>{{money(selected.gross_fee)}}</dd>
          <dt>应收金额</dt><dd>{{money(selected.amount_due)}}</dd>
          <dt>收款方式</dt><dd>{{selected.channel ? channels[selected.channel] : selected.amount_due!=null?'免费放行':'—'}}</dd>
          <dt v-if="selected.payment_id">流水编号</dt><dd v-if="selected.payment_id">{{selected.payment_id}}</dd>
        </template>
      </dl>
      <small v-if="selected.exited_at && selected.amount_due===null">其他收费员的收款信息仅管理员可见。</small>
      <RouterLink v-if="!selected.exited_at" class="btn primary" :to="{path:'/exit',query:{plate:selected.plate}}">查看费用并结算</RouterLink>
    </div>
  </Modal>
</template>
