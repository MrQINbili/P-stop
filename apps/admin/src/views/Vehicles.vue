<script setup lang="ts">
import { ref } from 'vue'
import { useRoute } from 'vue-router'
import { Plus, Search } from '@lucide/vue'
import { api, notify, post, useAction, useList, useLoad } from '../api'
import type { Vehicle, VehicleType } from '../api/types'
import { normalize } from '../format'
import Heading from '../components/Heading.vue'
import Load from '../components/Load.vue'
import Modal from '../components/Modal.vue'
import Pager from '../components/Pager.vue'

const route = useRoute()
const plate = ref(normalize(String(route.query.plate ?? '')))
const {data, loading, error, page, size, search, refresh} = useList<Vehicle>('/vehicles', {plate:plate.value})
const {busy, issue, run} = useAction()
const {data:types, loading:typesLoading, error:typesError, refresh:reloadTypes} = useLoad(()=>api<VehicleType[]>('/types'))
const adding = ref(false)
const newPlate = ref('')
const typeId = ref<number|''>('')

function find(value: string) {
  plate.value = normalize(value)
  search({plate:plate.value})
}
function open() {
  issue.value = ''
  newPlate.value = normalize(plate.value)
  typeId.value = types.value?.length === 1 ? types.value[0].type_id : ''
  adding.value = true
}
function create() {
  run(async () => {
    const value = normalize(newPlate.value)
    await post('/vehicles',{plate:value,type_id:typeId.value})
    adding.value = false
    notify('车辆档案已创建')
    find(value)
  })
}
</script>

<template>
  <Heading sub="首次入场的车辆会自动建档。也可以先建档，再办理月卡。">
    <button class="btn primary" @click="open"><Plus/>新增车辆</button>
  </Heading>
  <section class="panel stack">
    <form class="toolbar" @submit.prevent="find(plate)">
      <label class="search">车牌号码<input v-model="plate" type="search" maxlength="20" placeholder="输入全部或部分车牌" /></label>
      <button class="btn primary"><Search/>查询</button>
      <button class="btn" type="button" @click="find('')">重置</button>
    </form>
    <Load :loading="loading" :error="error" :empty="!data?.items.length" hint="暂无匹配的车辆档案" @retry="refresh">
      <div class="table-wrap">
        <table>
          <thead><tr><th>车牌号码</th><th>计费车型</th><th>累计停车</th><th>当前状态</th><th>操作</th></tr></thead>
          <tbody><tr v-for="vehicle in data?.items" :key="vehicle.vehicle_id">
            <td class="plate">{{ vehicle.plate }}</td><td>{{ vehicle.type_name }}</td><td>{{ vehicle.visit_count }} 次</td>
            <td><span class="tag" :class="{info:vehicle.active_record_id}">{{ vehicle.active_record_id?'在场':'未在场' }}</span></td>
            <td><div class="actions">
              <RouterLink v-if="!vehicle.active_record_id" :to="{path:'/entry',query:{plate:vehicle.plate}}">登记入场</RouterLink>
              <RouterLink v-else :to="{path:'/active',query:{plate:vehicle.plate}}">查看在场记录</RouterLink>
              <RouterLink :to="{path:'/history',query:{plate:vehicle.plate}}">停车记录</RouterLink>
              <RouterLink :to="{path:'/cards',query:{plate:vehicle.plate}}">月卡管理</RouterLink>
            </div></td>
          </tr></tbody>
        </table>
      </div>
    </Load>
    <Pager v-if="data && !loading" v-model="page" :size="size" :total="data.total" />
  </section>
  <Modal v-if="adding" title="新增车辆" :busy="busy" @close="adding=false">
    <Load :loading="typesLoading" :error="typesError" :empty="!types?.length" hint="请先联系管理员添加计费车型。" @retry="reloadTypes">
      <form class="stack" @submit.prevent="create">
        <label>车牌号码<input v-model="newPlate" required maxlength="20" placeholder="普通或新能源车牌" autocomplete="off" :disabled="busy" /></label>
        <label>计费车型
          <select v-model="typeId" required :disabled="busy">
            <option disabled value="">请选择车型</option>
            <option v-for="type in types" :key="type.type_id" :value="type.type_id">{{ type.type_name }}</option>
          </select>
        </label>
        <p class="error" role="alert" v-if="issue">{{ issue }}</p>
        <footer class="dialog-foot">
          <button class="btn" type="button" :disabled="busy" @click="adding=false">取消</button>
          <button class="btn primary" :disabled="busy">确认建档</button>
        </footer>
      </form>
    </Load>
  </Modal>
</template>
