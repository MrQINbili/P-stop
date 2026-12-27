<script setup lang="ts">
import { RefreshCw } from '@lucide/vue'
import { useList } from '../api'
import type { Log } from '../api/types'
import { displayTime } from '../format'
import Heading from '../components/Heading.vue'
import Load from '../components/Load.vue'
import Pager from '../components/Pager.vue'

const {data, loading, error, refresh, page, size} = useList<Log>('/logs')
const actions:Record<string,string> = {
  ENTRY:'车辆入场', EXIT:'车辆出场', VEHICLE_CREATE:'车辆建档',
  AREA_CREATE:'新增区域', AREA_UPDATE:'编辑区域', SPACE_CREATE:'新建车位', SPACE_UPDATE:'调整车位',
  TYPE_CREATE:'新增车型', RULE_PUBLISH:'发布费率', PACKAGE_CREATE:'新增套餐', PACKAGE_UPDATE:'调整套餐',
  CARD_ISSUE:'办理月卡', CARD_RENEW:'续费月卡', CARD_DISABLE:'停用月卡',
  PASSWORD_CHANGE:'修改密码', USER_CREATE:'新增用户', USER_UPDATE:'编辑用户',
}
const targets:Record<string,string> = {
  ParkingArea:'区域', Space:'车位', CardPackage:'套餐', MonthlyCard:'月卡', CardTerm:'月卡权益',
  ChargingRule:'费率', SysUser:'用户', Vehicle:'车辆', VehicleType:'车型', ParkingRecord:'停车记录',
}
</script>
<template>
  <Heading sub="按时间倒序查看重要操作。">
    <button class="btn" :disabled="loading" @click="refresh"><RefreshCw/>刷新</button>
  </Heading>
  <section class="panel stack">
    <Load :loading="loading" :error="error" :empty="!data?.items.length" hint="暂无操作日志" @retry="refresh">
      <div class="table-wrap">
        <table>
          <thead><tr><th>时间</th><th>操作人</th><th>操作</th><th>对象</th><th>详情</th></tr></thead>
          <tbody><tr v-for="log in data?.items" :key="log.log_id">
            <td>{{ displayTime(log.occurred_at) }}</td><td>{{ log.operator_name }}</td>
            <td>{{ actions[log.action_code] ?? log.action_code }}</td>
            <td>{{ targets[log.target_type] ?? log.target_type }} #{{ log.target_id }}</td>
            <td class="wrap">{{ log.detail }}</td>
          </tr></tbody>
        </table>
      </div>
    </Load>
    <Pager v-if="data && !loading" v-model="page" :size="size" :total="data.total" />
  </section>
</template>
