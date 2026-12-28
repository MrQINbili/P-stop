<script setup lang="ts">
import {ref,computed,reactive,onMounted,watch} from 'vue'
import {useRoute} from 'vue-router'
import {Plus} from '@lucide/vue'
import {api,user,isAdmin,useAction,useLoad,useList,post,notify} from '../api'
import type {Student,Detail,Change,Group,ChangeType} from '../api/types'
import {displayTime,decisionNames,changes,statusNames,isTransfer,allowedTypes} from '../format'
import Heading from '../components/Heading.vue'
import Load from '../components/Load.vue'
import Modal from '../components/Modal.vue'
import StudentLookup from '../components/StudentLookup.vue'
import Pager from '../components/Pager.vue'
const route=useRoute()
const filter=reactive({q:String(route.query.q||''),status:String(route.query.status||''),change_type:''})
const {data,error,loading,page,size,search,refresh}=useList<Change>('/changes',{...filter})
const groups=useLoad(()=>api<Group[]>('/classes'))
const {run,busy,issue}=useAction()
const student=ref<Student>()
const current=ref<Change>()
const modal=ref(false)
const type=ref<ChangeType|''>('')
const target=ref(0)
const reason=ref('')
const note=ref('')
const decision=ref('')
const available=computed(()=>student.value?allowedTypes(student.value.status):[])
const destinations=computed(()=>groups.data.value?.filter(g=>{
 const s=student.value
 return s && g.class_id!==s.class_id && g.entry_year===s.entry_year &&
 (type.value==='TRANSFER_MAJOR'?s.major_id!==g.major_id:s.major_id===g.major_id)
}) || [])
const canReview=computed(()=>isAdmin.value && current.value?.status==='PENDING' && current.value.submitted_by!==user.value?.user_id)
watch(student,()=>{type.value='';reason.value=''})
watch(type,()=>{target.value=0})
function show(c:Change){current.value=c;decision.value='';note.value='';issue.value='';modal.value=true}
function start(id?:number){
 run(async()=>{
  student.value=id?(await api<Detail>('/students/'+id)).student:undefined
  type.value='';reason.value='';current.value=undefined;modal.value=true
 })
}
onMounted(()=>{if(route.query.id)start(Number(route.query.id))})
function submit(){
 run(async()=>{
  if(current.value) {
   await post('/changes/'+current.value.request_id+'/review',{decision:decision.value,review_note:note.value})
   notify('审核结果已保存')
  } else {
   await post('/changes',{student_id:student.value!.student_id,change_type:type.value,target_class_id:isTransfer(type.value)?target.value:null,reason:reason.value})
   notify('申请已提交，请由另一位管理员审核。')
  }
  modal.value=false
  Object.assign(filter,{q:current.value?.student_no||student.value!.student_no,status:'',change_type:''});search(filter)
 })
}
</script>
<template>
 <Heading sub="提交后保留原学籍，审批通过时才更新。申请人不能审核自己的申请。">
  <button class="btn primary" @click="start()"><Plus/>发起申请</button>
 </Heading>
 <p v-if="issue&&!modal" role="alert" class="error">{{issue}}</p>
 <section class="panel stack">
  <form class="toolbar" @submit.prevent="search(filter)">
   <label class="search">学号或姓名<input type="search" maxlength="64" v-model.trim="filter.q"></label>
   <label>异动类型<select v-model="filter.change_type"><option value="">全部类型</option><option v-for="(v,k) in changes" :key="k" :value="k">{{v}}</option></select></label>
   <label>办理状态<select v-model="filter.status"><option value="">全部状态</option><option v-for="(v,k) in decisionNames" :key="k" :value="k">{{v}}</option></select></label>
   <button class="btn primary">查询</button><button type="button" class="btn" @click="Object.assign(filter,{q:'',status:'',change_type:''});search(filter)">重置</button>
  </form>
  <Load :error="error" :loading="loading" @retry="refresh" :empty="!data?.items.length" hint="暂无匹配的异动申请">
   <div class="table-wrap"><table><thead><tr><th>学号</th><th>姓名</th><th>异动类型</th><th>提交时间</th><th>经办人</th><th>状态</th><th>操作</th></tr></thead>
    <tbody><tr v-for="c in data?.items" :key="c.request_id">
     <td>{{c.student_no}}</td><td>{{c.student_name}}</td><td>{{changes[c.change_type]}}</td><td>{{displayTime(c.submitted_at)}}</td><td>{{c.submitter_name}}</td>
     <td><span class="tag" :class="{good:c.status==='APPROVED',warn:c.status==='PENDING'}">{{decisionNames[c.status]}}</span></td>
     <td><button class="link" @click="show(c)">{{isAdmin && c.submitted_by!==user?.user_id && c.status==='PENDING'?'审核':'详情'}}</button></td>
    </tr></tbody>
   </table></div>
  </Load>
  <Pager v-if="data" :total="data.total" v-model="page" :size="size"/>
 </section>
 <Modal v-if="modal" :title="current ? (canReview?'审核申请':'异动详情'):'发起异动申请'" :busy="busy" @close="modal=false">
  <form class="stack" @submit.prevent="submit">
   <template v-if="current">
    <dl class="details">
     <dt>学生</dt><dd>{{current.student_no}}　{{current.student_name}}</dd>
     <dt>异动类型</dt><dd>{{changes[current.change_type]}} · {{decisionNames[current.status]}}</dd>
     <dt>原学籍</dt><dd>{{current.from_major_name}} / {{current.from_class_name}} · {{statusNames[current.from_status]}}</dd>
     <template v-if="current.target_class_name"><dt>拟转入</dt><dd>{{current.target_major_name}} / {{current.target_class_name}}</dd></template>
     <dt>提交人</dt><dd>{{current.submitter_name}}　{{displayTime(current.submitted_at)}}</dd>
     <dt>申请原因</dt><dd class="break">{{current.reason}}</dd>
     <template v-if="current.reviewed_at"><dt>审核人</dt><dd>{{current.reviewer_name}}　{{displayTime(current.reviewed_at)}}</dd><dt>审核意见</dt><dd class="break">{{current.review_note}}</dd></template>
    </dl>
    <template v-if="canReview">
     <label>审核结果<select required v-model="decision"><option value="" disabled>请选择</option><option value="APPROVED">通过</option><option value="REJECTED">驳回</option></select></label>
     <label>审核意见<textarea required v-model.trim="note" maxlength="500"></textarea></label>
     <p v-if="decision==='APPROVED'" class="notice">确认后立即生效，请核对学生与异动类型。</p>
    </template>
    <p v-else-if="current.status==='PENDING'" class="notice">需要由未提交本申请的管理员复核。</p>
   </template>
   <template v-else>
    <StudentLookup v-model="student"/>
    <p v-if="student?.pending_request_id" class="notice">已有待审核申请，请先完成审核。</p>
    <p v-else-if="student && !available.length" class="notice">当前学籍状态不能发起异动。</p>
    <template v-else-if="student">
     <label>异动类型<select required v-model="type"><option value="" disabled>请选择</option><option v-for="k in available" :value="k" :key="k">{{changes[k]}}</option></select></label>
     <Load v-if="isTransfer(type)" :loading="groups.loading.value" :error="groups.error.value" @retry="groups.refresh">
      <label>目标班级<select v-model="target"><option :value="0" disabled>请选择同年级班级</option><option v-for="g in destinations" :key="g.class_id" :value="g.class_id">{{g.department_name}} / {{g.major_name}} / {{g.class_name}}</option></select></label>
      <small v-if="!destinations.length">没有符合条件的同年级班级，请先核对教学基础数据。</small>
     </Load>
     <label>申请原因<textarea v-model.trim="reason" required maxlength="500" placeholder="简述申请事由，请勿填写身份证号等敏感信息"></textarea></label>
    </template>
   </template>
   <p v-if="issue" role="alert" class="error">{{issue}}</p>
   <footer v-if="canReview || !current" class="dialog-foot">
    <button class="btn primary" :disabled="busy || (!current && (!student || !type || !!student.pending_request_id || (isTransfer(type)&&!target)))">{{current?'确认审核':'提交申请'}}</button>
   </footer>
  </form>
 </Modal>
</template>
