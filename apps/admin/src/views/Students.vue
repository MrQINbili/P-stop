<script setup lang="ts">
import {reactive,ref,shallowRef,computed,watch,onMounted} from 'vue'
import {useRoute} from 'vue-router'
import {Plus,Search} from '@lucide/vue'
import {api,isAdmin,useAction,useList,useLoad,post,patch,notify,problem} from '../api'
import type {Student,Group,Detail,Semester} from '../api/types'
import {statusNames,changes,decisionNames,displayTime} from '../format'
import Heading from '../components/Heading.vue'
import Load from '../components/Load.vue'
import Modal from '../components/Modal.vue'
import Pager from '../components/Pager.vue'

const route=useRoute()
const filters=reactive({q:String(route.query.q||''),status:String(route.query.status||''),class_id:''})
const {data,error,loading,refresh,search,page,size}=useList<Student>('/students',{...filters})
const groups=useLoad(()=>api<Group[]>('/classes'))
const mode=ref<'new'|'edit'|'detail'|''>('')
const selected=shallowRef<Student>()
const details=useLoad(()=>mode.value==='detail' ? api<Detail>('/students/'+selected.value!.student_id):Promise.resolve(undefined),[mode])
const form=reactive({student_no:'',student_name:'',gender:'',admission_date:'',class_id:0})
const {busy,issue,run}=useAction()
const semesters=useLoad(()=>mode.value==='edit' ? api<Semester[]>('/semesters'):Promise.resolve([]),[mode])
const editHistory=useLoad(()=>mode.value==='edit' ? api<Detail>('/students/'+selected.value!.student_id):Promise.resolve(undefined),[mode])
const registrationId=ref(0), semesterId=ref(0)
const registration=computed(()=>editHistory.data.value?.registrations.find(r=>r.registration_id===registrationId.value))
watch(()=>editHistory.data.value,d=>{
 registrationId.value=d?.registrations.find(r=>r.registration_id===Number(route.query.registration))?.registration_id
  || d?.registrations.find(r=>r.semester_id===selected.value?.semester_id)?.registration_id || 0
})
watch(registration,r=>{semesterId.value=r?.semester_id||0})
onMounted(async()=>{
 if (!route.query.edit)return
 try { open('edit',(await api<Detail>('/students/'+Number(route.query.edit))).student) }
 catch(e){issue.value=problem(e)}
})
function open(action:typeof mode.value,s?:Student){
 selected.value=s
 Object.assign(form,{student_no:s?.student_no||'',student_name:s?.student_name||'',gender:s?.gender||'',admission_date:s?.admission_date||'',class_id:s?.class_id||0})
 issue.value='';mode.value=action
}
function save(){
 run(async()=>{
  if(mode.value==='new')await post('/students',form)
  else await patch('/students/'+selected.value!.student_id,{
   student_name:form.student_name,gender:form.gender,
   ...(registration.value && semesterId.value!==registration.value.semester_id
     ? {registration_id:registrationId.value,semester_id:semesterId.value}:{})
  })
  notify('档案已保存');mode.value=''
  Object.assign(filters,{q:form.student_no,status:'',class_id:''});search(filters)
 })
}
</script>
<template>
 <Heading sub="按学号或姓名查询学生，查看历次注册和异动记录。">
  <button class="btn primary" @click="open('new')"><Plus/>新增学生</button>
 </Heading>
 <p v-if="issue && !mode" role="alert" class="error">{{issue}}</p>
 <section class="panel stack">
  <form class="toolbar" @submit.prevent="search(filters)">
   <label class="search">学号或姓名<input type="search" v-model.trim="filters.q" maxlength="64"></label>
   <label>班级<select v-model="filters.class_id"><option value="">全部班级</option><option v-for="g in groups.data.value" :value="g.class_id" :key="g.class_id">{{g.entry_year}} 级 · {{g.class_name}}（{{g.class_code}}）</option></select></label>
   <label>学籍状态<select v-model="filters.status"><option value="">全部状态</option><option v-for="(name,k) in statusNames" :value="k" :key="k">{{name}}</option></select></label>
   <button class="btn primary"><Search/>查询</button>
   <button class="btn" type="button" @click="Object.assign(filters,{q:'',status:'',class_id:''});search(filters)">重置</button>
  </form>
  <Load :loading="loading" :error="error" @retry="refresh" :empty="!data?.items.length" hint="暂无匹配的学生档案">
   <div class="table-wrap"><table>
    <thead><tr><th>学号</th><th>姓名</th><th>院系 / 专业</th><th>班级</th><th>学籍状态</th><th>最近注册学期</th><th>操作</th></tr></thead>
    <tbody><tr v-for="s in data?.items" :key="s.student_id">
     <td>{{s.student_no}}</td><td>{{s.student_name}}</td>
     <td>{{s.department_name}}<br><small>{{s.major_name}}</small></td><td>{{s.entry_year}} 级 · {{s.class_name}}</td>
     <td><span class="tag" :class="{good:s.status==='ACTIVE',warn:s.status==='SUSPENDED'}">{{statusNames[s.status]}}</span></td>
     <td>{{s.semester_name || '学期未分配'}}</td>
     <td><div class="actions">
      <button class="link" @click="open('detail',s)">详情</button>
      <button class="link" @click="open('edit',s)">编辑</button>
      <RouterLink v-if="s.status==='ACTIVE' && !s.semester_id" :to="{path:'/registrations',query:{id:s.student_id}}">注册</RouterLink>
      <RouterLink v-if="s.pending_request_id" :to="{path:'/changes',query:{q:s.student_no}}">待审核</RouterLink>
      <RouterLink v-else-if="['ACTIVE','SUSPENDED'].includes(s.status)" :to="{path:'/changes',query:{id:s.student_id}}">申请异动</RouterLink>
     </div></td>
    </tr></tbody>
   </table></div>
  </Load>
  <Pager v-if="data" :total="data.total" :size="size" v-model="page"/>
 </section>
 <Modal v-if="mode==='detail'" title="学生档案详情" wide @close="mode=''">
  <Load :loading="details.loading.value" :error="details.error.value" @retry="details.refresh">
   <div v-if="details.data.value" class="stack">
    <div class="notice break">{{details.data.value.student.student_name}}　{{details.data.value.student.student_no}}　{{details.data.value.student.gender==='M'?'男':'女'}}　{{statusNames[details.data.value.student.status]}}</div>
    <p>{{details.data.value.student.admission_date}} 入学　{{details.data.value.student.department_name}} / {{details.data.value.student.major_name}} / {{details.data.value.student.class_name}}</p>
    <p>最近注册学期：{{details.data.value.student.semester_name || '学期未分配'}}</p>
    <section class="sheet"><h3>学期注册履历</h3>
     <p v-if="!details.data.value.registrations.length" class="muted">暂无注册记录</p>
     <article v-for="r in details.data.value.registrations" :key="r.registration_id">{{r.semester_name}}　{{r.major_name}} / {{r.class_name}}<br><small>{{displayTime(r.registered_at)}}　{{r.operator_name}}</small></article>
    </section>
    <section class="sheet"><h3>异动履历</h3>
     <p v-if="!details.data.value.changes.length" class="muted">暂无异动记录</p>
     <article v-for="c in details.data.value.changes" :key="c.request_id">
      {{displayTime(c.submitted_at)}}　{{changes[c.change_type]}}　{{decisionNames[c.status]}}
      <p v-if="c.target_class_name">{{c.from_major_name}} / {{c.from_class_name}} → {{c.target_major_name}} / {{c.target_class_name}}</p>
      <small>申请原因：{{c.reason}}　{{c.review_note?'审核意见：'+c.review_note:''}}</small>
     </article>
    </section>
   </div>
  </Load>
 </Modal>
 <Modal v-else-if="mode" :title="mode==='new'?'新增学生':'编辑档案'" :busy="busy" @close="mode=''">
  <form class="stack" @submit.prevent="save">
   <label>学号<input required maxlength="32" v-model.trim="form.student_no" :disabled="mode==='edit'"></label>
   <label>姓名<input required maxlength="64" v-model.trim="form.student_name"></label>
   <label>性别<select v-model="form.gender" required><option value="" disabled>请选择</option><option value="M">男</option><option value="F">女</option></select></label>
   <template v-if="mode==='new'">
    <label>入学日期<input v-model="form.admission_date" type="date" required></label>
    <label>所在班级<select v-model="form.class_id"><option :value="0" disabled>请选择班级</option>
     <option v-for="g in groups.data.value" :key="g.class_id" :value="g.class_id">{{g.department_name}} / {{g.major_name}} / {{g.entry_year}} 级 {{g.class_name}}</option>
    </select></label>
    <p v-if="groups.error.value" role="alert">{{groups.error.value}} <button class="link" type="button" @click="groups.refresh">重试</button></p>
    <p v-else-if="!groups.loading.value && !groups.data.value?.length" class="notice"><RouterLink v-if="isAdmin" to="/catalog">先设置院系、专业和班级</RouterLink><span v-else>请联系管理员创建班级。</span></p>
   </template>
   <template v-if="mode==='edit'">
    <Load :loading="editHistory.loading.value || semesters.loading.value" :error="editHistory.error.value || semesters.error.value" @retry="editHistory.refresh(); semesters.refresh()">
     <template v-if="editHistory.data.value?.registrations.length">
      <label>要更正的注册记录<select v-model="registrationId"><option v-for="r in editHistory.data.value.registrations" :key="r.registration_id" :value="r.registration_id">{{r.semester_name}}</option></select></label>
      <label>更改学期<select v-model="semesterId"><option v-for="term in semesters.data.value" :key="term.semester_id" :value="term.semester_id">{{term.semester_name}}</option></select></label>
     </template>
     <p v-else>学期未分配</p>
    </Load>
   </template>
   <p class="error" v-if="issue" role="alert">{{issue}}</p>
   <footer class="dialog-foot"><button class="btn primary" :disabled="busy || !form.class_id">保存档案</button></footer>
  </form>
 </Modal>
</template>
