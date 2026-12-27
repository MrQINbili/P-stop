<script setup lang="ts">
import { ref, watch, computed, shallowRef, onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Menu, PanelLeftClose, LogOut, X, PanelLeftOpen, CircleCheck, ChevronRight } from '@lucide/vue'
import { api, post, user, isAdmin, flash, notify, problem, RequestError } from './api'
import { roles } from './format'
import type { Setup, User } from './api/types'
import { pages } from './navigation'
import Gate from './views/Gate.vue'

const route = useRoute()
const router = useRouter()
const busy = ref(true)
const fatal = ref('')
const opening = ref(false)
const compact = ref(false)
const status = shallowRef<Setup>({required:false})
const menus = computed(()=>pages.filter(p=>p.group && (!p.admin || isAdmin.value)))
const groups = computed(()=>new Set(menus.value.map(p=>p.group)))
const group = computed(()=>pages.find(p=>p.path===route.path)?.group || '我的账号')

async function init() {
  busy.value = true
  fatal.value = ''
  try {
    status.value = await api<Setup>('/setup','GET',undefined,sessionStorage.getItem('setupToken') || undefined)
    if (!status.value.required) {
      sessionStorage.removeItem('setupToken')
      user.value = await api<User>('/auth/me')
    }
  } catch (e) {
    if (!(e instanceof RequestError && e.status===401)) fatal.value = problem(e)
  } finally { busy.value=false }
}
onMounted(init)
watch([()=>route.fullPath, user], ()=>{
  opening.value=false
  if (user.value && route.meta.admin && !isAdmin.value) void router.replace('/')
})
async function logout() {
  try {
    await post('/auth/logout')
    user.value = null
    await router.replace('/')
  } catch (e) { notify(problem(e)) }
}
</script>

<template>
  <main v-if="busy || fatal" class="boot">
    <img src="/mark.svg" alt="" />
    <p v-if="busy">正在打开停车场管理系统…</p>
    <template v-else><p role="alert">{{ fatal }}</p><button class="btn" @click="init">重新连接</button></template>
  </main>
  <Gate v-else-if="!user" :setup="status" @ready="status={required:false}" />
  <div v-else class="shell" :class="{ compact, opening }" @keydown.esc="opening=false">
    <button v-if="opening" class="scrim" aria-label="收起导航" @click="opening=false"></button>
    <aside>
      <div class="brand"><img src="/mark.svg" alt="" /><span>P-Stop</span>
        <button class="icon mobile" aria-label="关闭菜单" @click="opening=false"><X /></button>
      </div>
      <nav aria-label="功能导航">
        <section v-for="key in groups" :key="key">
          <h2>{{ key }}</h2>
          <RouterLink v-for="p in menus.filter(item=>item.group===key)" :key="p.path" :to="p.path" :title="p.title">
            <component :is="p.icon" /><span>{{ p.title }}</span>
          </RouterLink>
        </section>
      </nav>
      <div class="identity">
        <RouterLink to="/account" title="个人设置">
          <b class="avatar">{{ user.display_name[0] }}</b>
          <span>{{ user.display_name }}<small>{{ roles[user.role_code] }}</small></span>
        </RouterLink>
        <button class="icon" title="退出登录" aria-label="退出登录" @click="logout"><LogOut /></button>
      </div>
    </aside>
    <div class="desk">
      <header class="top">
        <button class="icon mobile" aria-label="打开菜单" @click="opening=true"><Menu /></button>
        <button class="icon desktop" :aria-label="compact ? '展开侧栏' : '收起侧栏'" @click="compact=!compact">
          <PanelLeftOpen v-if="compact"/><PanelLeftClose v-else/>
        </button>
        <div class="crumb"><span>{{ group }}</span><ChevronRight />{{ route.meta.title }}</div>
        <RouterLink class="top-user" to="/account"><b class="avatar">{{ user.display_name[0] }}</b><span>{{ user.display_name }}</span></RouterLink>
      </header>
      <main v-if="!route.meta.admin || isAdmin">
        <RouterView v-slot="{ Component }">
          <Transition name="page" mode="out-in"><div :key="route.fullPath"><component :is="Component" /></div></Transition>
        </RouterView>
      </main>
    </div>
  </div>
  <Transition name="page"><div class="toast" v-if="flash" role="status"><CircleCheck />{{ flash }}</div></Transition>
</template>
