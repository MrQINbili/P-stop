<script setup lang="ts">
import { computed, reactive, ref, shallowRef } from 'vue'
import { UserPlus } from '@lucide/vue'
import { api, notify, patch, post, useAction, useLoad, user } from '../api'
import type { User } from '../api/types'
import { roles } from '../format'
import Heading from '../components/Heading.vue'
import Load from '../components/Load.vue'
import Modal from '../components/Modal.vue'

const {data, loading, error, refresh} = useLoad(() => api<User[]>('/users'))
const {busy, issue, run} = useAction()
const mode = ref<'add'|'edit'|'password'|'state'|''>('')
const current = shallowRef<User>()
const self = computed(()=>!!current.value && current.value.user_id===user.value?.user_id)
const toggle = computed(()=>current.value?.is_enabled ? '停用' : '启用')
const title = computed(()=>mode.value==='add' ? '新增用户' : mode.value==='edit' ? '编辑用户' :
  mode.value==='password' ? '重置密码' : toggle.value+'账号')
const draft = reactive({username:'',display_name:'',role_code:'',password:'',confirm:''})

function open(action:typeof mode.value, item?: User) {
  current.value=item
  issue.value=''
  Object.assign(draft,{username:item?.username ?? '', display_name:item?.display_name ?? '',
    role_code:item?.role_code ?? '',password:'',confirm:''})
  mode.value=action
}

function close() {
  mode.value=''
  draft.password=draft.confirm=''
}

function save() {
  run(async()=>{
    const account=current.value
    const {username, display_name, role_code, password, confirm} = draft
    if (password!==confirm) throw new Error('两次输入的密码不一致。')
    if (!account) {
      await post('/users',{username,display_name,role_code,password})
      notify('用户已创建')
    } else {
      const path='/users/'+account.user_id
      if (mode.value==='state') {
        await patch(path,{is_enabled:!account.is_enabled})
        notify('账号已'+toggle.value)
      } else if (mode.value==='password') {
        await patch(path,{password})
        notify('密码已重置')
      } else {
        await patch(path,self.value ? {display_name} : {display_name,role_code})
        if (self.value && user.value) user.value={...user.value,display_name}
        notify('用户信息已更新')
      }
    }
    close()
    await refresh()
  })
}
</script>

<template>
  <Heading sub="管理员可调整权限，学籍员可建档、注册和提交异动申请。">
    <button class="btn primary" @click="open('add')"><UserPlus/>新增用户</button>
  </Heading>
  <section class="panel">
    <Load :loading="loading" :error="error" :empty="!data?.length" @retry="refresh">
      <div class="table-wrap">
        <table>
          <thead><tr><th>显示名称</th><th>登录账号</th><th>角色</th><th>状态</th><th>操作</th></tr></thead>
          <tbody><tr v-for="item in data" :key="item.user_id">
            <td class="wrap"><strong>{{ item.display_name }}</strong> <span v-if="item.user_id===user?.user_id" class="tag info">本人</span></td>
            <td class="wrap">{{ item.username }}</td>
            <td>{{ roles[item.role_code] }}</td>
            <td><span class="tag" :class="{good:item.is_enabled}">{{ item.is_enabled?'已启用':'已停用' }}</span></td>
            <td><div class="actions">
              <button class="link" @click="open('edit',item)">编辑</button>
              <RouterLink v-if="item.user_id===user?.user_id" to="/account">修改密码</RouterLink>
              <template v-else>
                <button class="link" @click="open('password',item)">重置密码</button>
                <button class="link" :class="{danger:item.is_enabled}" @click="open('state',item)">{{ item.is_enabled?'停用':'启用' }}</button>
              </template>
            </div></td>
          </tr></tbody>
        </table>
      </div>
    </Load>
  </section>
  <Modal v-if="mode" :busy="busy" :title="title" @close="close">
    <form class="stack" @submit.prevent="save">
      <template v-if="mode==='edit' || mode==='add'">
        <label>登录账号<input v-model.trim="draft.username" maxlength="64" required :disabled="!!current" autocomplete="off" /></label>
        <label>显示名称<input v-model.trim="draft.display_name" maxlength="64" required /></label>
        <label>角色
          <select required v-model="draft.role_code" :disabled="self">
            <option value="" disabled>请选择角色</option>
            <option v-for="(label,key) in roles" :key="key" :value="key">{{ label }}</option>
          </select>
        </label>
        <p class="notice" v-if="draft.role_code==='ADMIN' && current?.role_code!=='ADMIN'">管理员可审核学籍异动、维护教学基础数据和用户权限。</p>
      </template>
      <p v-else class="notice">{{ current?.display_name }}（{{ current?.username }}）</p>
      <template v-if="mode==='password' || mode==='add'">
        <label>{{ mode==='add'?'初始密码':'新密码' }}
          <input required minlength="8" maxlength="128" v-model="draft.password" type="password" autocomplete="new-password" placeholder="至少 8 个字符" />
        </label>
        <label>确认密码<input required minlength="8" maxlength="128" v-model="draft.confirm" type="password" autocomplete="new-password" /></label>
      </template>
      <p v-if="mode==='state'">{{ current?.is_enabled?'停用后，该用户将退出系统且无法登录。':'启用后，该用户可重新登录。' }}</p>
      <small v-if="mode==='password' || (mode==='edit' && draft.role_code!==current?.role_code)">保存后，该用户需要重新登录。</small>
      <p class="error" role="alert" v-if="issue">{{ issue }}</p>
      <footer class="dialog-foot">
        <button type="button" class="btn" :disabled="busy" @click="close">取消</button>
        <button class="btn" :disabled="busy" :class="mode==='state' && current?.is_enabled?'danger':'primary'">
          {{ mode==='state'?'确认'+toggle:mode==='password'?'确认重置':'保存用户' }}
        </button>
      </footer>
    </form>
  </Modal>
</template>
