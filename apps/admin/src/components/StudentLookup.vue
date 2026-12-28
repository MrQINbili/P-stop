<script setup lang="ts">
import {ref,watch} from 'vue'
import {api,query,useLoad} from '../api'
import type {Page, Student} from '../api/types'
import {statusNames} from '../format'
import Load from './Load.vue'
const student=defineModel<Student>()
const input=ref(student.value?.student_no || '')
const q=ref('')
const {data,loading,error,refresh}=useLoad(()=>q.value ? api<Page<Student>>('/students'+query({q:q.value})) : Promise.resolve(undefined),[q])
watch(input,()=>{student.value=undefined;q.value=''})
function find(){q.value=input.value.trim()}
</script>
<template>
 <div class="toolbar">
  <label class="search">学号或姓名<input v-model="input" maxlength="64" @keydown.enter.prevent="find" /></label>
  <button type="button" class="btn" :disabled="!input.trim()" @click="find">查找学生</button>
 </div>
 <p class="notice" v-if="student">{{student.student_no}}　{{student.student_name}}　{{student.class_name}}　{{statusNames[student.status]}}</p>
 <Load v-else-if="q" :loading="loading" :error="error" @retry="refresh" :empty="!data?.items.length" hint="未查到学生，请核对学号或先建档。">
  <div class="stack"><button type="button" class="btn" v-for="s in data?.items" :key="s.student_id" @click="student=s">{{s.student_no}}　{{s.student_name}} · {{statusNames[s.status]}}</button>
   <small v-if="data && data.total>data.items.length">匹配较多，请输入完整学号。</small></div>
 </Load>
</template>
