<script setup lang="ts">
import {ref,reactive,onMounted} from 'vue'
import {useRoute} from 'vue-router'
import {Plus} from '@lucide/vue'
import {api,isAdmin,useAction,useList,useLoad,notify,post} from '../api'
import type {Registration,Student,Semester,Detail} from '../api/types'
import {displayTime} from '../format'
import Heading from '../components/Heading.vue'
import Load from '../components/Load.vue'
import Modal from '../components/Modal.vue'
import Pager from '../components/Pager.vue'
import StudentLookup from '../components/StudentLookup.vue'

const route=useRoute()
const filters=reactive({q:'',semester_id:Number(route.query.semester_id)||0})
const list=useList<Registration>('/registrations',{semester_id:filters.semester_id||null})
const {data,loading,error,page,size,search,refresh}=list
const semesters=useLoad(()=>api<Semester[]>('/semesters'))
const {run,busy,issue}=useAction()
const student=ref<Student>()
const semester=ref(0)
const visible=ref(false)
function find(){search({q:filters.q,semester_id:filters.semester_id||null})}
function open(id?:number) {
 run(async()=>{
  student.value=id?(await api<Detail>('/students/'+id)).student:undefined
  semester.value=semesters.data.value?.find(s=>s.is_current)?.semester_id||0
  visible.value=true
 })
}
onMounted(()=>{if(route.query.id)open(Number(route.query.id))})
function submit(){
 run(async()=>{
  if(!student.value)return
  await post('/registrations',{student_id:student.value.student_id,semester_id:semester.value})
  filters.q=student.value.student_no;filters.semester_id=semester.value
  visible.value=false;notify('学期注册成功');find()
 })
}
</script>
<template>
 <Heading sub="每名在读学生每学期只能注册一次，注册时的班级随记录保留。"><button class="btn primary" @click="open()"><Plus/>办理注册</button></Heading>
 <p v-if="issue&&!visible" class="error" role="alert">{{issue}}</p>
 <section class="panel stack">
  <form class="toolbar" @submit.prevent="find">
   <label class="search">学号或姓名<input v-model.trim="filters.q" type="search" maxlength="64"></label>
   <label>学期<select v-model="filters.semester_id"><option :value="0">所有学期</option><option v-for="s in semesters.data.value" :key="s.semester_id" :value="s.semester_id">{{s.semester_name}}</option></select></label>
   <button class="btn primary">查询</button>
  </form>
  <Load :loading="loading" :error="error" :empty="!data?.items.length" hint="暂无注册记录" @retry="refresh">
   <div class="table-wrap"><table><thead><tr><th>学号</th><th>姓名</th><th>学期</th><th>注册时专业 / 班级</th><th>办理时间</th><th>经办人</th><th>操作</th></tr></thead>
    <tbody><tr v-for="r in data?.items" :key="r.registration_id"><td>{{r.student_no}}</td><td>{{r.student_name}}</td><td>{{r.semester_name}}</td><td>{{r.major_name}} / {{r.class_name}}</td><td>{{displayTime(r.registered_at)}}</td><td>{{r.operator_name}}</td><td><RouterLink :to="{path:'/students',query:{edit:r.student_id,registration:r.registration_id}}">编辑</RouterLink></td></tr></tbody>
   </table></div>
  </Load>
  <Pager v-if="data" v-model="page" :size="size" :total="data.total"/>
 </section>
 <Modal v-if="visible" title="办理学期注册" :busy="busy" @close="visible=false">
  <form class="stack" @submit.prevent="submit">
   <StudentLookup v-model="student"/>
   <Load :loading="semesters.loading.value" :error="semesters.error.value" @retry="semesters.refresh">
    <label>注册学期<select v-model="semester"><option disabled :value="0">选择学期</option><option v-for="s in semesters.data.value" :key="s.semester_id" :value="s.semester_id">{{s.semester_name}}（{{s.start_date}} 至 {{s.end_date}}）</option></select></label>
    <p v-if="!semesters.data.value?.length">请先由管理员设置学期。<RouterLink v-if="isAdmin" to="/catalog">教学基础数据</RouterLink></p>
   </Load>
   <p v-if="issue" class="error" role="alert">{{issue}}</p>
   <footer class="dialog-foot"><button class="btn primary" :disabled="busy || student?.status!=='ACTIVE'||!semester">确认注册</button></footer>
  </form>
 </Modal>
</template>
