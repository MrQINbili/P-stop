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
      <div class="brand"><img src="/mark.svg" alt="" /><span>P-Stop</span></div>
      <div class="gate-copy">
        <p>停车场管理系统</p>
        <h1>每次进出，<br>清晰可查。</h1>
      </div>
      <svg class="lot-art" viewBox="0 0 540 320" aria-hidden="true">
        <defs>
          <g id="vehicle">
            <rect x="4" y="6" width="54" height="99" rx="14" fill="currentColor"/>
            <path d="M12 29Q31 24 50 29L47 44H15ZM15 76H47L50 90Q31 94 12 90Z" fill="var(--gate-bg)"/>
            <path d="M9 38V81M53 38V81M11 18H20M42 18H51" stroke="var(--gate-bg)" stroke-width="3"/>
          </g>
        </defs>
        <g transform="rotate(-22,270,170)">
          <path d="M-40 96V-40H700V96M50 96V-40M140 96V-40M230 96V-40M320 96V-40M410 96V-40M500 96V-40M590 96V-40M-40 214V350H700V214M50 214V350M140 214V350M230 214V350M320 214V350M410 214V350M500 214V350M590 214V350" class="baylines" />
          <path d="M-70 156H600" class="dashline"/>
          <use href="#vehicle" x="64" y="-27"/><use href="#vehicle" x="154" y="229"/>
          <use href="#vehicle" x="244" y="-27" class="arriving"/>
          <use href="#vehicle" x="334" y="229"/><use href="#vehicle" x="424" y="-27"/>
          <path d="M212 156H306M279 129L306 156L279 183" class="direction"/>
        </g>
      </svg>
    </div>
    <main>
      <form class="gate-form stack" @submit.prevent="submit">
        <div class="gate-label"><Database v-if="setup.required"/><LockKeyhole v-else/>{{ setup.required ? '首次设置' : '账号登录' }}</div>
        <h1>{{ setup.required ? (create ? '创建管理员' : '连接停车场数据库') : '欢迎回来' }}</h1>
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
            <p v-if="create" class="muted">将在 {{ config.database }} 中初始化系统并写入小型车费率。管理账号用于登录停车场系统。</p>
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
