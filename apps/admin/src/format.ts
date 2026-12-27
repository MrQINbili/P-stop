import type { Channel, Money, Space, Quote } from './api/types'
export const channels: Record<Channel, string> = { CASH: '现金', WECHAT: '微信', ALIPAY: '支付宝' }
export const roles = {ADMIN: '管理员', CASHIER: '收费员'}
export const cardStates = { ACTIVE:'有效', DISABLED:'已停用', EXPIRED:'已过期' }
export const serviceStates = { OPEN: '开放', REPAIR: '维修', DISABLED:'停用' }
export function spaceState(space: Space) {
  if (space.occupied) return '占用'
  if (!space.area_enabled) return '停用'
  return space.is_available ? '空闲' : serviceStates[space.service_state]
}
export const normalize = (v: string) => v.toUpperCase().replace(/[\s·]/g, '')
export const displayTime = (value?: string | null) => value?.replace('T',' ').slice(0,19) ?? '—'
export const money = (value?: Money | null) => value == null ? '—' :
  '¥' + Number(value).toLocaleString('zh-CN',{minimumFractionDigits:2, maximumFractionDigits:2})
export const periodText = (minutes: number) => minutes > 0 && minutes % 60 === 0
  ? (minutes/60) + ' 小时' : minutes + ' 分钟'
export function duration(seconds: number) {
  const whole = Math.max(0, Math.floor(seconds))
  const hours = Math.floor(whole / 3600), mins = Math.floor(whole % 3600 / 60)
  return [hours && hours+' 小时', mins && mins+' 分钟', (whole%60 || !whole) ? whole%60+' 秒' : ''].filter(Boolean).join(' ')
}
// 只展示单位数，结算金额始终读取数据库报价。
export function units(q: Quote) {
  const t = q.billable_seconds, period = q.cap_minutes * 60, step = q.step_minutes * 60
  const rest = Math.max(0, t - period)
  return Math.ceil(Math.max(0, Math.min(t,period) - q.first_minutes*60) / step)
    + Math.floor(rest/period)*Math.ceil(period/step) + Math.ceil(rest%period/step)
}
