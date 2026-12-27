<script setup lang="ts">
import { reactive } from 'vue'
import { useRouter } from 'vue-router'
import { post, user, useAction, notify } from '../api'
import { roles } from '../format'
import Heading from '../components/Heading.vue'

const router = useRouter()
const { busy, issue, run } = useAction()
const fields = reactive({current_password:'',new_password:'',confirm:''})

function save() {
  run(async()=>{
    const {current_password, new_password, confirm} = fields
    if (new_password !== confirm) throw new Error('两次输入的新密码不一致。')
    await post('/auth/password',{current_password,new_password})
    fields.current_password=fields.new_password=fields.confirm=''
    user.value=null
    notify('密码已修改，请使用新密码登录。')
    await router.replace('/')
  })
}
</script>
<template>
  <Heading />
  <div v-if="user" class="grid">
    <section class="panel stack">
      <h2>账号资料</h2>
      <dl class="details">
        <dt>登录账号</dt><dd>{{ user.username }}</dd>
        <dt>显示名称</dt><dd>{{ user.display_name }}</dd>
        <dt>角色</dt><dd>{{ roles[user.role_code] }}</dd>
      </dl>
      <RouterLink v-if="user.role_code==='ADMIN'" to="/users">管理用户权限</RouterLink>
    </section>
    <form class="panel stack" @submit.prevent="save">
      <h2>修改密码</h2>
      <label>当前密码<input type="password" required maxlength="128" autocomplete="current-password" v-model="fields.current_password" /></label>
      <label>新密码<input type="password" required minlength="8" maxlength="128" autocomplete="new-password" v-model="fields.new_password" placeholder="至少 8 个字符" /></label>
      <label>确认新密码<input type="password" required minlength="8" maxlength="128" autocomplete="new-password" v-model="fields.confirm" /></label>
      <small>修改成功后，所有登录此账号的设备都需要重新登录。</small>
      <p v-if="issue" class="error" role="alert">{{ issue }}</p>
      <div class="actions"><button class="btn primary" :disabled="busy">确认修改密码</button></div>
    </form>
  </div>
</template>
<style scoped>
.grid {align-items:start}
</style>
