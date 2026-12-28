<script setup lang="ts">
import {ref,computed,reactive} from 'vue'
import {Plus} from '@lucide/vue'
import {api,post,patch,useAction,useLoad,notify} from '../api'
import type {Department,Major,Group,Semester} from '../api/types'
import Heading from '../components/Heading.vue'
import Modal from '../components/Modal.vue'
import Load from '../components/Load.vue'
const tabs={departments:'院系',majors:'专业',classes:'班级',semesters:'学期'}
type Key=keyof typeof tabs
const tab=ref<Key>('departments')
const {data,loading,error,refresh}=useLoad(async()=>{
 const [d,m,c,s]=await Promise.all([api<Department[]>('/departments'),api<Major[]>('/majors'),api<Group[]>('/classes'),api<Semester[]>('/semesters')])
 return {
  departments:d.map(a=>({id:a.department_id,name:a.department_name,code:a.department_code,info:''})),
  majors:m.map(a=>({id:a.major_id,name:a.major_name,code:a.major_code,info:a.department_name})),
  classes:c.map(a=>({id:a.class_id,name:a.class_name,code:a.class_code,info:a.department_name+' / '+a.major_name+' · '+a.entry_year+' 级'})),
  semesters:s.map(a=>({id:a.semester_id,name:a.semester_name,code:'',info:a.start_date+' 至 '+a.end_date+(a.is_current?'（当前学期）':'')})),
  m,d,
 }
})
const prefix=computed(()=>({departments:'department',majors:'major',classes:'class',semesters:'semester'})[tab.value])
const form=reactive({name:'',code:'',parent:0,year:'',start:'',end:''})
const id=ref(0),visible=ref(false)
const {busy,issue,run}=useAction()
function open(key=0,name=''){
 id.value=key
 Object.assign(form,{name,code:'',parent:0,year:'',start:'',end:''})
 issue.value='';visible.value=true
}
function save(){
 run(async()=>{
  const url='/'+tab.value
  const fields:Record<string,string|number>={[prefix.value+'_name']:form.name}
  if(id.value) await patch(url+'/'+id.value,fields)
  else {
   if(tab.value==='semesters') Object.assign(fields,{start_date:form.start,end_date:form.end})
   else fields[prefix.value+'_code']=form.code
   if(tab.value==='majors') fields.department_id=form.parent
   if(tab.value==='classes') Object.assign(fields,{major_id:form.parent,entry_year:Number(form.year)})
   await post(url,fields)
  }
  visible.value=false;notify(tabs[tab.value]+'已保存');await refresh()
 })
}
</script>
<template>
 <Heading sub="先建院系，再建专业和班级。学期可单独设置。"/>
 <section class="panel stack">
  <div class="panel-head">
   <div class="segments"><button v-for="(name,k) in tabs" :key="k" :class="{selected:tab===k}" @click="tab=k">{{name}}</button></div>
   <button class="btn primary" v-if="data" @click="open()"><Plus/>新增{{tabs[tab]}}</button>
  </div>
  <Load :loading="loading" :error="error" @retry="refresh" :empty="!data?.[tab].length" :hint="'暂无'+tabs[tab]+'，请先新增。'">
   <div class="table-wrap"><table>
    <thead><tr><th v-if="tab!=='semesters'">编号</th><th>{{tabs[tab]}}名称</th><th v-if="tab!=='departments'">{{tab==='semesters'?'起止日期':'所属单位'}}</th><th>操作</th></tr></thead>
    <tbody><tr v-for="a in data?.[tab]" :key="a.id">
     <td v-if="a.code">{{a.code}}</td><td>{{a.name}}</td><td v-if="a.info">{{a.info}}</td>
     <td><button class="link" @click="open(a.id,a.name)">修改名称</button></td>
    </tr></tbody>
   </table></div>
  </Load>
 </section>
 <Modal v-if="visible && data" :title="(id?'修改':'新增')+tabs[tab]" :busy="busy" @close="visible=false">
  <form class="stack" @submit.prevent="save">
   <template v-if="!id">
    <label v-if="tab==='majors'">所属院系<select v-model="form.parent"><option disabled :value="0">选择院系</option><option v-for="a in data.d" :key="a.department_id" :value="a.department_id">{{a.department_name}}</option></select></label>
    <label v-if="tab==='classes'">所属专业<select v-model="form.parent"><option disabled :value="0">选择专业</option><option v-for="a in data.m" :key="a.major_id" :value="a.major_id">{{a.department_name}} / {{a.major_name}}</option></select></label>
    <label v-if="tab!=='semesters'">{{tabs[tab]}}编号<input v-model.trim="form.code" required maxlength="32"></label>
    <label v-if="tab==='classes'">入学年份<input v-model="form.year" required type="number" min="1000" max="9999"></label>
    <div v-if="tab==='semesters'" class="grid"><label>开始日期<input v-model="form.start" required type="date" :max="form.end||'9999-12-31'"></label><label>结束日期<input type="date" required :min="form.start" max="9999-12-31" v-model="form.end"></label></div>
   </template>
   <label>{{tabs[tab]}}名称<input v-model.trim="form.name" required maxlength="64"></label>
   <p v-if="issue" role="alert" class="error">{{issue}}</p>
   <footer class="dialog-foot"><button type="button" class="btn" :disabled="busy" @click="visible=false">取消</button>
    <button class="btn primary" :disabled="busy || (!id && (tab==='classes'||tab==='majors')&&!form.parent)">保存</button>
   </footer>
  </form>
 </Modal>
</template>
