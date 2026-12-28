<script setup lang="ts">
import {computed} from 'vue'
import {Users, GraduationCap, ClipboardCheck, Inbox, Plus, ArrowRight} from '@lucide/vue'
import {api,useLoad,isAdmin} from '../api'
import type {Report,Change,Page,Semester,Group} from '../api/types'
import {displayTime,changes} from '../format'
import Load from '../components/Load.vue'
import Heading from '../components/Heading.vue'
const {data,loading,error,refresh}=useLoad(async()=>{
 const [r,queue,terms,groups]=await Promise.all([api<Report>('/reports'),api<Page<Change>>('/changes?status=PENDING&page_size=5'),api<Semester[]>('/semesters'),api<Group[]>('/classes')])
 return {r,queue:queue.items,term:terms.find(t=>t.semester_id===r.semester_id),ready:groups.length&&terms.length}
},[],true)
const metrics=computed(()=>{
 const r=data.value?.r
 return r?[
  {title:'档案总数',value:r.student_count,icon:Users,to:'/students'},
  {title:'在读人数',value:r.active_count,icon:GraduationCap,to:'/students?status=ACTIVE'},
  {title:'学期已注册',value:r.registered_count,icon:ClipboardCheck,to:'/registrations?semester_id='+(r.semester_id||'')},
  {title:'待审核异动',value:r.pending_count,icon:Inbox,to:'/changes?status=PENDING'},
 ]:[]
})
</script>
<template>
 <Heading :sub="data ? data.r.today+'　'+(data.term?.semester_name||'尚未设置学期') : ''">
  <RouterLink to="/changes" class="btn">学籍异动</RouterLink><RouterLink to="/students" class="btn primary"><Plus/>学生建档</RouterLink>
 </Heading>
 <Load :loading="loading" :error="error" @retry="refresh">
  <div class="stack" v-if="data">
   <section class="panel hero panel-head" v-if="isAdmin && !data.ready">
    <div><h2>设置教学基础数据</h2><p>按顺序添加院系、专业、班级，再设置注册学期。</p></div>
    <RouterLink class="btn primary" to="/catalog">开始设置<ArrowRight/></RouterLink>
   </section>
   <div class="metrics">
    <RouterLink v-for="m in metrics" :key="m.title" :to="m.to" class="panel metric"><div class="pair">{{m.title}}<component :is="m.icon"/></div><div class="value">{{m.value}}</div></RouterLink>
   </div>
   <div class="split">
    <section class="panel stack">
     <div class="panel-head"><h2>待审核申请</h2><RouterLink to="/changes?status=PENDING">查看全部</RouterLink></div>
     <div class="placeholder" v-if="!data.queue.length"><Inbox/>暂无待审核申请</div>
     <div v-else class="sheet"><article v-for="c in data.queue" :key="c.request_id">
      <div class="pair"><b>{{c.student_name}} · {{changes[c.change_type]}}</b><RouterLink :to="{path:'/changes',query:{q:c.student_no,status:'PENDING'}}">查看</RouterLink></div>
      <small>{{c.student_no}}　{{c.from_class_name}}　{{displayTime(c.submitted_at)}}</small>
     </article></div>
    </section>
    <section class="panel stack">
     <div class="panel-head"><h2>学籍分布</h2><RouterLink to="/reports">院系统计</RouterLink></div>
     <div v-for="m in [{name:'在读',n:data.r.active_count},{name:'休学',n:data.r.suspended_count},{name:'退学',n:data.r.withdrawn_count},{name:'毕业',n:data.r.graduated_count}]" :key="m.name">
      <div class="pair">{{m.name}}<b>{{m.n}} 人</b></div>
      <progress :value="m.n" :max="data.r.student_count||1" :aria-label="m.name"></progress>
     </div>
    </section>
   </div>
   <section class="panel panel-head"><div><h2>学期注册</h2><p class="muted">办理注册前，请先核对学生的学号、所在班级与学期。</p></div><RouterLink class="btn" to="/registrations">办理注册</RouterLink></section>
  </div>
 </Load>
</template>
<style scoped>
progress {accent-color:var(--primary);width:100%;height:var(--m)}
</style>
