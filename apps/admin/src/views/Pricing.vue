<script setup lang="ts">
import { computed, reactive, ref, shallowRef } from 'vue'
import { useRoute } from 'vue-router'
import { Plus } from '@lucide/vue'
import { api, notify, patch, post, useAction, useLoad } from '../api'
import type { VehicleType, Rule, Plan } from '../api/types'
import { displayTime, money, periodText } from '../format'
import Heading from '../components/Heading.vue'
import Load from '../components/Load.vue'
import Modal from '../components/Modal.vue'

const route = useRoute()
const plans = computed(() => route.query.tab === 'plans')
const {data, loading, error, refresh} = useLoad(async () => {
  const [types, rules, packages] = await Promise.all([
    api<VehicleType[]>('/types'), api<Rule[]>('/rules'), api<Plan[]>('/packages'),
  ])
  return {types, rules, packages}
})
const {busy, issue, run} = useAction()
const mode = ref<'type'|'plan'|'rule'|'state'|''>('')
const selected = shallowRef<Plan>()
const toggle = computed(() => selected.value?.is_enabled ? '下架' : '上架')
const typeName = ref('')
const typeId = ref<number|''>('')
const plan = reactive({package_name:'', months:'', price:''})
const fields = [
  ['free_minutes','免费时长（分钟）',0], ['cap_minutes','封顶周期（分钟）',1],
  ['first_minutes','首段时长（分钟）',1], ['first_fee','首段价格（元）',0],
  ['step_minutes','续费时长（分钟）',1], ['step_fee','续费价格（元）',0],
  ['cap_fee','封顶价格（元）',0],
] as const
const rule = reactive<Partial<Record<typeof fields[number][0], number>>>({})
const effective = ref('')
const filter = ref<number|''>('')
const rules = computed(() => data.value?.rules.filter(r=>!filter.value || filter.value===r.type_id) ?? [])
const packages = computed(() => data.value?.packages.filter(p=>!filter.value || filter.value===p.type_id) ?? [])
const current = computed(() => new Map(data.value?.rules.filter(r=>r.is_current).map(r=>[r.type_id, r.effective_at])))

function open(action: typeof mode.value, source?:Rule, item?:Plan) {
  issue.value=''
  typeName.value=''
  typeId.value=source?.type_id ?? filter.value
  selected.value=item
  effective.value=''
  Object.assign(plan, {package_name:'',months:'',price:''})
  for (const [field] of fields) rule[field] = source ? Number(source[field]) : undefined
  mode.value=action
}

function save() {
  run(async () => {
    if (mode.value === 'type') {
      const result=await post<{type_id:number}>('/types',{type_name:typeName.value})
      filter.value=result.type_id
      notify('车型已新增，请为其设置临停费率。')
    } else if (mode.value === 'plan') {
      await post('/packages',{type_id:typeId.value,...plan})
      filter.value=typeId.value
      notify('套餐已上架')
    } else if (mode.value === 'state' && selected.value) {
      const pkg=selected.value
      await patch('/packages/'+pkg.package_id,{is_enabled:!pkg.is_enabled})
      notify('套餐已'+toggle.value)
    } else if (mode.value === 'rule') {
      await post('/rules',{type_id:typeId.value,...rule,effective_at:effective.value || null})
      filter.value=typeId.value
      notify('新费率已发布')
    }
    mode.value=''
    await refresh()
  })
}
</script>

<template>
  <Heading>
    <button class="btn" @click="open('type')"><Plus/>新增车型</button>
    <button class="btn primary" :disabled="!data?.types.length" @click="open(plans?'plan':'rule')">
      <Plus/>{{ plans ? '新增套餐' : '发布费率' }}
    </button>
  </Heading>
  <section class="panel stack">
    <div class="panel-head">
      <div class="segments">
        <RouterLink to="/pricing" :class="{selected:!plans}">临停费率</RouterLink>
        <RouterLink to="/pricing?tab=plans" :class="{selected:plans}">月卡套餐</RouterLink>
      </div>
      <div class="toolbar">
        <select v-model="filter" aria-label="筛选车型">
          <option value="">全部车型</option>
          <option v-for="type in data?.types" :key="type.type_id" :value="type.type_id">{{ type.type_name }}</option>
        </select>
      </div>
    </div>
    <Load :loading="loading" :error="error" @retry="refresh"
      :empty="plans ? !packages.length : !rules.length"
      :hint="!data?.types.length ? '请先新增车辆类型。' : plans ? '暂无套餐。点击新增套餐后，即可办理月卡。' : '暂无费率。请先发布费率，再为该车型登记入场。'">
      <template v-if="plans">
        <div class="table-wrap">
          <table>
            <thead><tr><th>套餐名称</th><th>适用车型</th><th>有效期</th><th>价格</th><th>状态</th><th>操作</th></tr></thead>
            <tbody><tr v-for="item in packages" :key="item.package_id">
              <td class="wrap"><strong>{{ item.package_name }}</strong></td><td>{{ item.type_name }}</td>
              <td>{{ item.months }} 个月</td><td class="amount">{{ money(item.price) }}</td>
              <td><span class="tag" :class="{good:item.is_enabled}">{{ item.is_enabled?'已上架':'已下架' }}</span></td>
              <td><button class="link" @click="open('state',undefined,item)">{{ item.is_enabled?'下架':'上架' }}</button></td>
            </tr></tbody>
          </table>
        </div>
        <small>如需更改价格或期限，请新增套餐并下架原套餐。已办理的月卡继续有效。</small>
      </template>
      <template v-else>
        <div class="table-wrap">
          <table>
            <thead><tr><th>车型</th><th>状态</th><th>免费时长</th><th>首段价格</th><th>续费标准</th><th>周期封顶</th><th>生效时间</th><th>操作</th></tr></thead>
            <tbody><tr v-for="item in rules" :key="item.rule_id">
              <td><strong>{{ item.type_name }}</strong></td>
              <td><span v-if="item.is_current" class="tag good">生效中</span>
                <span v-else-if="item.effective_at > (current.get(item.type_id) ?? '')" class="tag info">待生效</span>
                <span v-else class="tag">历史</span></td>
              <td>{{ item.free_minutes }} 分钟</td>
              <td>{{ money(item.first_fee) }} / {{ periodText(item.first_minutes) }}</td>
              <td>{{ money(item.step_fee) }} / {{ periodText(item.step_minutes) }}</td>
              <td>{{ money(item.cap_fee) }} / {{ periodText(item.cap_minutes) }}</td>
              <td>{{ displayTime(item.effective_at) }}</td>
              <td><button class="link" @click="open('rule',item)">引用发布</button></td>
            </tr></tbody>
          </table>
        </div>
        <small>在场车辆继续按入场费率结算。新费率只影响生效后入场的车辆。</small>
      </template>
    </Load>
  </section>

  <Modal v-if="mode" :busy="busy" :wide="mode==='rule'" @close="mode=''"
    :title="mode==='type'?'新增车型':mode==='plan'?'新增套餐':mode==='state'?toggle+'套餐':'发布费率'">
    <form class="stack" @submit.prevent="save">
      <label v-if="mode==='type'">车型名称<input v-model.trim="typeName" required maxlength="32" /></label>
      <p v-else-if="mode==='state'" class="notice">确认{{ toggle }}“{{ selected?.package_name }}”吗？已有月卡权益不变。</p>
      <template v-else>
        <label>适用车型
          <select required v-model="typeId">
            <option value="" disabled>请选择车型</option>
            <option v-for="t in data?.types" :key="t.type_id" :value="t.type_id">{{ t.type_name }}</option>
          </select>
        </label>
        <template v-if="mode==='plan'">
          <label>套餐名称<input required v-model.trim="plan.package_name" maxlength="64" /></label>
          <div class="grid">
            <label>有效月数<input required type="number" min="1" step="1" v-model="plan.months" /></label>
            <label>套餐价格（元）<input required type="number" min="0.01" step="0.01" v-model="plan.price" /></label>
          </div>
        </template>
        <template v-else>
          <div class="grid">
            <label v-for="[key,title,min] in fields" :key="key">{{ title }}
              <input required type="number" :min="min" :step="key.endsWith('_fee') ? '0.01' : '1'" v-model="rule[key]" />
            </label>
            <label>生效时间（留空立即生效）<input type="datetime-local" v-model="effective" /></label>
          </div>
          <p class="notice">免费时长包含在首段内。发布后保留历史版本，已入场车辆仍用原费率。</p>
        </template>
      </template>
      <p v-if="issue" role="alert" class="error">{{ issue }}</p>
      <footer class="dialog-foot">
        <button type="button" class="btn" :disabled="busy" @click="mode=''">取消</button>
        <button class="btn primary" :disabled="busy">
          {{ mode==='type'?'保存车型':mode==='plan'?'保存套餐':mode==='state'?'确认'+toggle:'确认发布' }}
        </button>
      </footer>
    </form>
  </Modal>
</template>
