import { computed, ref, shallowRef, watch, onScopeDispose, type WatchSource } from 'vue'
import type { Page, User } from './types'

export const user = shallowRef<User | null>(null)
export const isAdmin = computed(() => user.value?.role_code === 'ADMIN')
export const flash = ref('')
let toastTimer: ReturnType<typeof setTimeout>
export function notify(text: string) {
  clearTimeout(toastTimer)
  flash.value = text
  toastTimer = setTimeout(() => { flash.value = '' }, 3500)
}

export class RequestError extends Error {
  constructor(message: string, readonly status: number) { super(message) }
}
export const problem = (e: unknown) => e instanceof Error ? e.message : '操作未完成，请稍后重试。'
type Params = Record<string, string | number | null | undefined>
export function query(params: Params) {
  const values = new URLSearchParams()
  for (const [k,v] of Object.entries(params)) {
    if (v !== '' && v != null) values.set(k, String(v))
  }
  return values.toString() ? '?' + values : ''
}

export async function api<T>(path: string, method = 'GET', data?: unknown, key?: string): Promise<T> {
  const headers: Record<string,string> = {'X-Campus-Request':'1'}
  if (data !== undefined) headers['Content-Type'] = 'application/json'
  if (key) headers['X-Setup-Token'] = key
  try {
    const response = await fetch('/api' + path, {
      method, headers, body: JSON.stringify(data), cache: 'no-store',
      signal: AbortSignal.timeout(path === '/setup' ? 120000 : 45000),
    })
    const body = await response.json()
    if (!response.ok) {
      if (response.status === 401 && user.value) {
        user.value = null
        notify('登录已失效，请重新登录。')
      }
      throw new RequestError(typeof body.detail === 'string' ? body.detail : '请求失败，请核对输入。', response.status)
    }
    return body
  } catch (error) {
    if (error instanceof RequestError) throw error
    throw new RequestError(method === 'GET' ? '连接中断，请检查启动窗口后重试。' : '未收到确认，请先核对记录再决定是否重试。', 0)
  }
}
export const post = <T = {ok:boolean}>(path: string, data?: unknown) => api<T>(path, 'POST', data)
export const patch = (path: string, data: unknown) => api(path, 'PATCH', data)

export function useLoad<T>(load: () => Promise<T>, sources: WatchSource[] = [], poll = false) {
  const data = shallowRef<T>()
  const loading = ref(true)
  const error = ref('')
  let latest = 0
  async function refresh() {
    const id = ++latest
    loading.value = data.value === undefined
    error.value = ''
    try {
      const value = await load()
      if (latest === id) data.value = value
    } catch (e) {
      if (latest === id) { data.value = undefined; error.value = problem(e) }
    } finally {
      if (latest === id) loading.value = false
    }
  }
  watch(sources, () => { data.value = undefined; void refresh() }, {immediate:true})
  const timer = poll ? setInterval(() => {
    if (!document.hidden && !document.querySelector('dialog[open]')) void refresh()
  }, 30000) : undefined
  onScopeDispose(() => { latest++; clearInterval(timer) })
  return { data, loading, error, refresh }
}

export function useList<T>(path: string, initial: Params = {}) {
  const page = ref(1)
  const size = 12
  const filters = shallowRef(initial)
  const list = useLoad(() => api<Page<T>>(path + query({...filters.value, page:page.value, page_size:size})), [page,filters])
  function search(input: Params) { page.value = 1; filters.value = {...input} }
  return { ...list, page, size, search }
}

export function useAction() {
  const busy = ref(false)
  const issue = ref('')
  async function run(action: () => Promise<void>) {
    if (busy.value) return
    busy.value = true
    issue.value = ''
    try { await action() } catch (e) { issue.value = problem(e) } finally { busy.value = false }
  }
  return {busy, issue, run}
}
