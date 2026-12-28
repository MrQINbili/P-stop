import test from 'node:test'
import assert from 'node:assert/strict'
import {allowedTypes, isTransfer, csvCell, displayTime} from '../src/format.ts'
test('在读与休学的可申请类型',()=>{
 assert.deepEqual(allowedTypes('SUSPENDED'),['RESUME','WITHDRAW'])
 assert.equal(allowedTypes('ACTIVE').includes('RESUME'),false)
 assert.equal(allowedTypes('ACTIVE').filter(isTransfer).length,2)
})
test('终态学生不能再次申请',()=>{
 for(const status of ['WITHDRAWN','GRADUATED'])assert.deepEqual(allowedTypes(status),[])
})
test('导出转义及时间展示',()=>{
 assert.equal(csvCell('=1+2'),'"\'=1+2"')
 assert.equal(csvCell('A"B'),'"A""B"')
 assert.equal(displayTime(null),'—')
})
