import test from 'node:test'
import assert from 'node:assert/strict'
import { units, duration, normalize, spaceState, money } from '../src/format.ts'

test('报价明细的续费单位不重收起步价', () => {
  const rule = { first_minutes:60, step_minutes:60, cap_minutes:1440 }
  for (const [billable_seconds, count] of [[0,0],[1200,0],[1201,0],[3600,0],[3601,1],[86400,23],[86401,24],[172800,47],[259200,71]]) {
    assert.equal(units({ ...rule,billable_seconds }),count)
  }
})
test('录入与显示边界', () => {
  assert.equal(duration(0),'0 秒')
  assert.equal(duration(86401),'24 小时 1 秒')
  assert.equal(duration(3661),'1 小时 1 分钟 1 秒')
  assert.equal(normalize(' 豫a·01a20 '),'豫A01A20')
  assert.equal(money('0.00'),'¥0.00')
  assert.equal(money(null),'—')
})
test('区分停用、维修与占用',()=>{
  assert.equal(spaceState({area_enabled:true,occupied:true}),'占用')
  assert.equal(spaceState({area_enabled:true,is_available:true}),'空闲')
  assert.equal(spaceState({area_enabled:false}),'停用')
  assert.equal(spaceState({area_enabled:true,service_state:'REPAIR'}),'维修')
})
