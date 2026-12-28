<script setup lang="ts">
import { RefreshCw } from '@lucide/vue'
import { useList } from '../api'
import type { Log } from '../api/types'
import { displayTime } from '../format'
import Heading from '../components/Heading.vue'
import Load from '../components/Load.vue'
import Pager from '../components/Pager.vue'

const {data, loading, error, refresh, page, size} = useList<Log>('/logs')
const actions:Record<string,string> = {
  STUDENT_CREATE:'学生建档',STUDENT_UPDATE:'档案更正',REGISTER:'学期注册',REGISTRATION_UPDATE:'更改注册学期',
  CHANGE_SUBMIT:'异动申请',CHANGE_APPROVE:'审批通过',CHANGE_REJECT:'审批驳回',
  DEPARTMENT_CREATE:'新增院系',DEPARTMENT_UPDATE:'更正院系',MAJOR_CREATE:'新增专业',MAJOR_UPDATE:'更正专业',
  CLASS_CREATE:'新增班级',CLASS_UPDATE:'更正班级',SEMESTER_CREATE:'新增学期',SEMESTER_UPDATE:'更正学期',
  DEMO_IMPORT:'导入模拟数据', PASSWORD_CHANGE:'修改密码', USER_CREATE:'新增用户', USER_UPDATE:'编辑用户',
}
const targets:Record<string,string> = {
  CampusDemo:'教学演示',Department:'院系',Major:'专业',ClassGroup:'班级',Semester:'学期',
  Student:'学生',Registration:'学期注册',ChangeRequest:'学籍异动',SysUser:'用户',
}
</script>
<template>
  <Heading sub="按时间倒序查看重要操作。">
    <button class="btn" :disabled="loading" @click="refresh"><RefreshCw/>刷新</button>
  </Heading>
  <section class="panel stack">
    <Load :loading="loading" :error="error" :empty="!data?.items.length" hint="暂无操作日志" @retry="refresh">
      <div class="table-wrap">
        <table>
          <thead><tr><th>时间</th><th>操作人</th><th>操作</th><th>对象</th><th>详情</th></tr></thead>
          <tbody><tr v-for="log in data?.items" :key="log.log_id">
            <td>{{ displayTime(log.occurred_at) }}</td><td>{{ log.operator_name }}</td>
            <td>{{ actions[log.action_code] ?? log.action_code }}</td>
            <td>{{ targets[log.target_type] ?? log.target_type }} #{{ log.target_id }}</td>
            <td class="wrap">{{ log.detail }}</td>
          </tr></tbody>
        </table>
      </div>
    </Load>
    <Pager v-if="data && !loading" v-model="page" :size="size" :total="data.total" />
  </section>
</template>
