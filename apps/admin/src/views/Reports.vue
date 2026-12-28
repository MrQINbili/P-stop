<script setup lang="ts">
import {ref,computed} from 'vue'
import {Download} from '@lucide/vue'
import {api,query,useLoad} from '../api'
import type {Report,Semester} from '../api/types'
import {changes,csvCell} from '../format'
import Heading from '../components/Heading.vue'
import Load from '../components/Load.vue'
const semester=ref(0)
const terms=useLoad(()=>api<Semester[]>('/semesters'))
const {data,loading,error,refresh}=useLoad(()=>api<Report>('/reports'+query({semester_id:semester.value||null})),[semester])
const headers=['院系','总人数','在读','休学','退学','毕业','学期已注册']
const rows=computed(()=>data.value?.departments.map(d=>[d.department_name,d.student_count,d.active_count,d.suspended_count,d.withdrawn_count,d.graduated_count,d.registered_count])||[])
function download(){
 const lines=[headers,...rows.value].map(row=>row.map(csvCell).join(',')).join('\r\n')
 const a=document.createElement('a')
 a.href=URL.createObjectURL(new Blob(['\uFEFF',lines],{type:'text/csv;charset=utf-8'}))
 a.download='院系统计-'+(data.value?.semester_id||'未设学期')+'.csv'
 a.click();setTimeout(()=>URL.revokeObjectURL(a.href),0)
}
</script>
<template>
 <Heading sub="学籍按现所在院系统计，学期注册按办理时所在院系统计。">
  <button class="btn" :disabled="!rows.length" @click="download"><Download/>导出院系统计</button>
 </Heading>
 <div class="stack">
  <section class="panel stack">
   <div class="panel-head"><h2>院系分布</h2><label>注册学期<select :value="semester || data?.semester_id || 0" @change="semester=Number(($event.target as HTMLSelectElement).value)">
    <option v-if="!terms.data.value?.length" disabled value="0">未设学期</option>
    <option v-for="s in terms.data.value" :key="s.semester_id" :value="s.semester_id">{{s.semester_name}}</option>
   </select></label></div>
   <p v-if="terms.error.value" class="error">{{terms.error.value}} <button class="link" @click="terms.refresh">重试</button></p>
   <Load :loading="loading" :error="error" :empty="!rows.length" hint="暂无院系" @retry="refresh">
    <div class="table-wrap"><table><thead><tr><th v-for="h in headers" :key="h">{{h}}</th></tr></thead>
     <tbody><tr v-for="row in rows" :key="row[0]"><td v-for="(v,i) in row" :key="i">{{v}}</td></tr></tbody>
     <tfoot v-if="data"><tr><th>全校</th><th>{{data.student_count}}</th><th>{{data.active_count}}</th><th>{{data.suspended_count}}</th><th>{{data.withdrawn_count}}</th><th>{{data.graduated_count}}</th><th>{{data.registered_count}}</th></tr></tfoot>
    </table></div>
   </Load>
  </section>
  <section v-if="data" class="panel stack">
   <h2>历年异动办理情况</h2>
   <div class="table-wrap"><table><thead><tr><th>异动类型</th><th>总件数</th><th>待审核</th><th>已通过</th><th>已驳回</th></tr></thead>
    <tbody><tr v-for="(name,key) in changes" :key="key"><td>{{name}}</td>
     <td v-for="field in (['total','pending','approved','rejected'] as const)" :key="field">{{data.changes.find(c=>c.change_type===key)?.[field]??0}}</td>
    </tr></tbody>
   </table></div>
  </section>
 </div>
</template>
