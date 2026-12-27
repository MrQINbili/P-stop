<script setup lang="ts">
import { computed, reactive, ref, shallowRef } from 'vue'
import { Plus, Grid2x2 } from '@lucide/vue'
import { api, notify, patch, post, useAction, useLoad } from '../api'
import type { Area } from '../api/types'
import Heading from '../components/Heading.vue'
import Load from '../components/Load.vue'
import Modal from '../components/Modal.vue'

const { data, loading, error, refresh } = useLoad(() => api<Area[]>('/areas'))
const { busy, issue, run } = useAction()
const mode = ref<'area' | 'spaces' | 'state' | ''>('')
const current = shallowRef<Area>()
const area = reactive({area_code:'', area_name:'', floor_label:''})
const batch = reactive({prefix:'', first:'', count:1, space_type:''})
const toggle = computed(() => current.value?.is_enabled ? '停用' : '启用')
const title = computed(() => mode.value === 'state' ? toggle.value + '区域' :
  mode.value === 'spaces' ? '批量建位' : current.value ? '编辑区域' : '新增区域')

function open(action: typeof mode.value, item?: Area) {
  issue.value = ''
  current.value = item
  Object.assign(area, {area_code:item?.area_code ?? '', area_name:item?.area_name ?? '', floor_label:item?.floor_label ?? ''})
  Object.assign(batch, {prefix:'', first:'', count:1, space_type:''})
  mode.value = action
}

const codes = computed(() => {
  const {prefix, first, count} = batch
  if (!first || !Number.isInteger(count) || count < 1 || count > 500) return []
  if (count === 1) return [prefix + first]
  if (!/^\d+$/.test(first)) return []
  const start = BigInt(first)
  return Array.from({length:count}, (_,i) => prefix + String(start + BigInt(i)).padStart(first.length, '0'))
})

function save() {
  run(async () => {
    const item = current.value
    if (mode.value === 'spaces' && item) {
      if (!codes.value.length) throw new Error('批量创建时，请把字母填入前缀，起始编号只填数字。')
      if (codes.value.some(code => code.length > 32)) throw new Error('完整车位编号不得超过 32 个字符。')
      await post('/spaces/batch', {area_id:item.area_id, codes:codes.value, space_type:batch.space_type})
      notify('车位已创建')
    } else if (mode.value === 'state' && item) {
      await patch('/areas/' + item.area_id, {is_enabled:!item.is_enabled})
      notify('区域已' + toggle.value)
    } else {
      const details = {area_name:area.area_name, floor_label:area.floor_label || null}
      if (item) await patch('/areas/' + item.area_id, details)
      else await post('/areas', {...details, area_code:area.area_code})
      notify(item ? '区域已更新' : '区域已创建，可以批量建位。')
    }
    mode.value = ''
    await refresh()
  })
}
</script>

<template>
  <Heading sub="按停车区域维护车位数量和开放状态。">
    <RouterLink to="/spaces" class="btn"><Grid2x2/>车位总览</RouterLink>
    <button class="btn primary" @click="open('area')"><Plus/>新增区域</button>
  </Heading>
  <Load :loading="loading" :error="error" :empty="!data?.length" hint="先新增区域，再为区域创建车位。" @retry="refresh">
    <div class="grid">
      <article v-for="item in data" :key="item.area_id" class="panel stack">
        <header class="panel-head">
          <div><h2>{{ item.area_name }}</h2><small>{{ item.area_code }}{{ item.floor_label ? ' · '+item.floor_label : '' }}</small></div>
          <span class="tag" :class="{good:item.is_enabled}">{{ item.is_enabled ? '已启用' : '已停用' }}</span>
        </header>
        <dl class="counts">
          <div><dt>全部</dt><dd>{{ item.total_count }}</dd></div>
          <div><dt>可分配</dt><dd>{{ item.available_count }}</dd></div>
          <div><dt>占用</dt><dd>{{ item.occupied_count }}</dd></div>
          <div><dt>使用率</dt><dd>{{ item.usage_percent == null ? '—' : Number(item.usage_percent) + '%' }}</dd></div>
        </dl>
        <footer class="actions">
          <button class="btn" @click="open('spaces',item)"><Plus/>批量建位</button>
          <button class="btn" @click="open('area',item)">编辑</button>
          <button class="link" :class="{danger:item.is_enabled}" :disabled="item.is_enabled && item.occupied_count > 0"
            :title="item.occupied_count ? '仍有车辆在场，不能停用' : undefined" @click="open('state',item)">
            {{ item.is_enabled ? '停用' : '启用' }}
          </button>
        </footer>
      </article>
    </div>
  </Load>

  <Modal v-if="mode" :title="title" :busy="busy" @close="mode=''">
    <form class="stack" @submit.prevent="save">
      <template v-if="mode==='area'">
        <label>区域编号<input v-model.trim="area.area_code" :disabled="!!current" required maxlength="32" /></label>
        <label>区域名称<input v-model.trim="area.area_name" required maxlength="64" /></label>
        <label>楼层（可选）<input v-model.trim="area.floor_label" maxlength="32" /></label>
      </template>
      <template v-else-if="mode==='spaces'">
        <p>所属区域　<strong>{{ current?.area_name }}</strong></p>
        <div class="grid">
          <label>编号前缀（可选）<input v-model.trim="batch.prefix" maxlength="31" placeholder="如 A" /></label>
          <label>起始编号<input v-model.trim="batch.first" required maxlength="32" placeholder="如 001" /></label>
          <label>车位数量<input type="number" min="1" max="500" step="1" required v-model.number="batch.count" /></label>
          <label>车位类型<input v-model.trim="batch.space_type" maxlength="32" required placeholder="如普通车位" /></label>
        </div>
        <p v-if="codes.length" class="notice" aria-live="polite">
          {{ codes[0] }}<template v-if="codes.length>1"> 至 {{ codes.at(-1) }}</template>，共 {{ codes.length }} 个车位
        </p>
        <small v-else>可创建 1 至 500 个车位。批量创建时，起始编号须为数字。</small>
      </template>
      <template v-else>
        <p>确定{{ toggle }}“{{ current?.area_name }}”吗？</p>
        <p class="muted">{{ current?.is_enabled ? '停用后，该区域不再分配车位。' : '启用后，该区域已开放的空位将恢复分配。' }}</p>
      </template>
      <p v-if="issue" role="alert" class="error">{{ issue }}</p>
      <footer class="dialog-foot">
        <button type="button" class="btn" :disabled="busy" @click="mode=''">取消</button>
        <button class="btn" :class="mode==='state' && current?.is_enabled ? 'danger' : 'primary'" :disabled="busy">
          {{ mode==='area' ? '保存区域' : mode==='spaces' ? '确认创建' : '确认'+toggle }}
        </button>
      </footer>
    </form>
  </Modal>
</template>

<style scoped>
article,.panel-head>div,form {min-width:0;overflow-wrap:anywhere}
.counts {display:flex;flex-wrap:wrap;gap:var(--m);padding:var(--l) 0;border-block:var(--border)}
.counts>div {flex:1}
dt {white-space:nowrap;color:var(--muted)}
dd {font-size:var(--sm);font-weight:650}
.link {margin-left:auto}
</style>
