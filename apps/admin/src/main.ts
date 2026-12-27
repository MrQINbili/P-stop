import { createApp } from 'vue'
import { createRouter, createWebHashHistory } from 'vue-router'
import App from './App.vue'
import { pages } from './navigation'
import './theme.css'

const fragment = location.hash.match(/^#setup=([\w-]+)$/)
if (fragment) {
  sessionStorage.setItem('setupToken', fragment[1])
  history.replaceState(null, '', location.pathname + location.search)
}
const router = createRouter({
  history: createWebHashHistory(),
  routes: [
    ...pages.map(({path, title, admin, component}) => ({path, component, meta: { title, admin }})),
    {path:'/:catchAll(.*)*', redirect:'/'},
  ],
  scrollBehavior: () => ({top:0}),
})
router.afterEach(route => { document.title = route.meta.title + ' · P-Stop 停车场' })
createApp(App).use(router).mount('#app')
