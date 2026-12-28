<script setup lang="ts">
import { ref, reactive } from 'vue'
import { ArrowRight, Eye, EyeOff, Database, LockKeyhole } from '@lucide/vue'
import { useRouter } from 'vue-router'
import type { Setup, User } from '../api/types'
import { api, post, user, useAction, notify } from '../api'

const props = defineProps<{setup:Setup}>()
const emit = defineEmits<{ready:[]}>()
const router = useRouter()
const {busy,issue,run}=useAction()
const credentials = reactive({username:'',password:''})
const config = reactive({
  server:props.setup.server || '', database:props.setup.database || '',
  sql_user:props.setup.sql_user || '', sql_password:'',trust_certificate:props.setup.trust_certificate || false,
})
const useSql = ref(!!config.sql_user)
const create = ref(false)
const confirmPassword = ref('')
const showPassword = ref(false)

function submit() {
  run(async()=>{
    if (props.setup.required) {
      if (create.value && credentials.password !== confirmPassword.value) throw new Error('两次输入的管理员密码不一致。')
      const result = await api<Setup>('/setup', 'POST', {
        ...config, sql_user:useSql.value ? config.sql_user : '', sql_password:useSql.value ? config.sql_password : '',
        ...(create.value ? {admin_name:credentials.username,admin_password:credentials.password} : {}),
      },sessionStorage.getItem('setupToken') || undefined)
      if (result.needs_admin) { create.value=true; return }
      sessionStorage.removeItem('setupToken')
      config.sql_password=''
      const initialized = create.value
      create.value = false
      confirmPassword.value = ''
      emit('ready')
      if (!initialized) { notify('数据库已连接，请登录。'); return }
    }
    user.value=await post<User>('/auth/login',credentials)
    await router.replace('/')
  })
}
</script>
<template>
  <div class="gate">
    <div class="gate-info">
      <div class="brand"><img src="/mark.svg" alt="" /><span>学籍管理</span></div>
      <div class="gate-copy">
        <p>教务管理　／　学籍业务</p>
        <h1>高校学籍管理系统</h1>
      </div>
      <svg class="campus-art" viewBox="0 0 560 230" aria-hidden="true">
        <path d="M0 208H560M40 196H520M70 196V98H490V196M148 196V85L280 26L412 85V196M148 100H412M148 112H412M136 182H424M124 190H436M280 26V2M280 3H316L308 12L316 21H280"/>
        <circle cx="280" cy="69" r="16"/><path d="M280 59V69L289 74"/>
        <path v-for="x in [169,209,249,298,338,378]" :key="x" :d="'M'+x+' 112v70h12v-70'"/>
        <path v-for="x in [80,103,126,420,443,466]" :key="x" :d="'M'+x+' 115h12v24h-12z m0 38h12v24h-12z'"/>
      </svg>
    </div>
    <main>
      <form class="gate-form stack" @submit.prevent="submit">
        <div class="gate-label"><Database v-if="setup.required"/><LockKeyhole v-else/>{{ setup.required ? '首次设置' : '账号登录' }}</div>
        <h1>{{ setup.required ? (create ? '创建管理员' : '连接学籍数据库') : '欢迎回来' }}</h1>
        <template v-if="setup.locked"><p>请重新双击“一键启动”，从自动打开的页面继续配置。</p></template>
        <template v-else>
          <template v-if="setup.required && !create">
            <p class="muted">{{ setup.message || '填写 SQL Server 实例和专用库名。此电脑将记住连接设置。' }}</p>
            <label>服务器实例<input v-model.trim="config.server" placeholder="主机名、IP 或 主机名\实例名" maxlength="256" required /></label>
            <label>数据库名<input v-model.trim="config.database" maxlength="128" required /></label>
            <fieldset class="segments">
              <label><input type="radio" v-model="useSql" :value="false" />Windows 身份验证</label>
              <label><input type="radio" v-model="useSql" :value="true" />SQL Server 登录</label>
            </fieldset>
            <template v-if="useSql">
              <label>数据库用户名<input v-model.trim="config.sql_user" required maxlength="128" autocomplete="off" /></label>
              <label>数据库密码<input type="password" v-model="config.sql_password" required autocomplete="off" /></label>
            </template>
            <label class="inline"><input v-model="config.trust_certificate" type="checkbox" />信任服务器自签证书</label>
            <small v-if="config.trust_certificate">仅限已核实身份的实训服务器。此选项会跳过证书验证。</small>
          </template>
          <template v-else>
            <p v-if="create" class="muted">将在 {{ config.database }} 中建立学籍档案库。此账号用于管理院系、人员与审批。</p>
            <label>{{ create ? '管理员账号' : '登录账号' }}<input v-model.trim="credentials.username" required maxlength="64" autocomplete="username" /></label>
            <label>{{ create ? '设置密码' : '登录密码' }}
              <span class="password-box">
                <input v-model="credentials.password" :type="showPassword ? 'text' : 'password'" required :minlength="create ? 8 : 1" maxlength="128" :placeholder="create ? '至少 8 个字符' : '请输入密码'" :autocomplete="create?'new-password':'current-password'" />
                <button class="icon" type="button" @click="showPassword=!showPassword" :aria-label="showPassword ? '隐藏密码':'显示密码'"><EyeOff v-if="showPassword"/><Eye v-else/></button>
              </span>
            </label>
            <label v-if="create">确认密码<input type="password" v-model="confirmPassword" required autocomplete="new-password" /></label>
          </template>
          <p class="error" v-if="issue" role="alert">{{ issue }}</p>
          <button type="submit" class="btn primary large" :disabled="busy">{{ busy ? '请稍候…' : setup.required ? (create?'初始化并登录':'连接数据库') : '登录' }}<ArrowRight /></button>
          <button v-if="create && setup.required" type="button" class="link" :disabled="busy" @click="create=false; issue=''">返回修改连接</button>
        </template>
      </form>
    </main>
  </div>
</template>
