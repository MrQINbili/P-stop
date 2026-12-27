// Browser tests only for the isolated Windows runner provisioned by test-windows-launch.py.
import assert from 'node:assert/strict'
import {chromium} from 'playwright-core'
const env = process.env
const base = env.PSTOP_E2E_URL
if (process.platform !== 'win32' || env.RUNNER_ENVIRONMENT !== 'github-hosted' ||
    !/^\(localdb\)\\PStop[\da-f]{32}$/i.test(env.PSTOP_TEST_SERVER) ||
    !/^http:\/\/127\.0\.0\.1:\d+$/.test(base)) {
  throw Error('Requires the isolated Windows LocalDB test session.')
}
const browser = await chromium.launch({channel:'chrome'})
let stage = 'start'
const page = await browser.newPage({viewport:{width:1440,height:900},acceptDownloads:true})
const errors = []
page.on('pageerror',e=>errors.push(e.name))
page.on('response',r=>{
  const path = new URL(r.url()).pathname
  if (r.status()>=400 && !(path==='/api/auth/me' && r.status()===401)) errors.push(r.status()+' '+path)
})
page.setDefaultTimeout(15000)
const button=(text,scope=page)=>scope.getByRole('button',{name:text,exact:true})
const dialog=page.getByRole('dialog')
const row=text=>page.getByRole('row').filter({hasText:text})
const plate='豫A6EC08'
function step(title) {
  stage=title
  console.log('UI:',title)
}
async function view(path,title) {
  step(title)
  await page.goto(base+'/#/'+path)
  await page.getByRole('heading',{name:title,level:1,exact:true}).waitFor()
  await page.waitForLoadState('networkidle')
  assert.equal(await page.getByRole('alert').count(),0)
  assert(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth+1))
}
async function setup() {
  step('first-run browser configuration')
  await page.goto(base+'/'+env.PSTOP_SETUP_FRAGMENT)
  await page.getByLabel('服务器实例').fill(env.PSTOP_SETUP_INSTANCE)
  await page.getByLabel('数据库名').fill(env.PSTOP_SETUP_NAME)
  await button('连接数据库').click()
  await page.getByLabel('管理员账号').fill(env.PSTOP_E2E_ADMIN)
  await page.locator('input[type=password]').first().fill(env.PSTOP_E2E_PASSWORD)
  await page.getByLabel('确认密码').fill(env.PSTOP_E2E_PASSWORD)
  await button('初始化并登录').click()
  await page.getByRole('link',{name:'创建区域与车位'}).waitFor({timeout:60000})
  assert(!page.url().includes('setup='))
  assert.equal(await page.evaluate(()=>sessionStorage.getItem('setupToken')),null)
  assert.deepEqual(errors,[])
  console.log('PASS - first administrator, fee seed and empty parking area prompt')
}

async function operate() {
  step('login')
  await page.goto(base)
  await page.getByLabel('登录账号').fill(env.PSTOP_E2E_ADMIN)
  await page.locator('input[type=password]').fill(env.PSTOP_E2E_PASSWORD)
  await button('登录').click()
  await page.getByRole('heading',{name:'工作台'}).waitFor()
  await view('areas','区域与车位')
  await button('新增区域').click()
  await dialog.getByLabel('区域编号').fill('UI')
  await dialog.getByLabel('区域名称').fill('页面测试区')
  await button('保存区域',dialog).click()
  await button('批量建位',page.locator('article').filter({hasText:'页面测试区'})).click()
  await dialog.getByLabel('编号前缀').fill('U')
  await dialog.getByLabel('起始编号').fill('001')
  await dialog.getByLabel('车位数量').fill('3')
  await dialog.getByLabel('车位类型').fill('普通车位')
  await button('确认创建',dialog).click()
  await dialog.waitFor({state:'hidden'})
  await view('spaces','车位总览')
  await page.locator('.slot').filter({hasText:'U001'}).click()
  await dialog.getByRole('link',{name:'分配此车位'}).click()
  step('entry')
  await page.getByLabel('车牌号码').fill(plate)
  await page.getByText(/首次登记/).waitFor()
  await page.getByLabel('计费车型').selectOption({label:'小型汽车'})
  await button('确认入场').click()
  await row(plate).getByRole('link',{name:'结算'}).click()
  step('exit')
  await button('免费放行').click()
  await button('确认出场',dialog).click()
  await page.getByText(/已出场，车位已释放/).waitFor()
  await view('history','停车记录')
  await button('详情',row(plate)).click()
  await dialog.getByText('免费放行').waitFor()
  await button('关闭',dialog).click()
  await view('pricing','费率与套餐')
  await page.getByRole('link',{name:'月卡套餐'}).click()
  await button('新增套餐').click()
  await dialog.getByLabel('适用车型').selectOption({label:'小型汽车'})
  await dialog.getByLabel('套餐名称').fill('页面测试月卡')
  await dialog.getByLabel('有效月数').fill('1')
  await dialog.getByLabel('套餐价格').fill('20')
  await button('保存套餐',dialog).click()
  await row('页面测试月卡').waitFor()
  await view('vehicles','车辆档案')
  await row(plate).getByRole('link',{name:'月卡管理'}).click()
  step('issue card')
  await button('新办月卡').click()
  await dialog.getByLabel('月卡套餐').selectOption({index:1})
  await dialog.getByLabel('收款方式').selectOption('CASH')
  await dialog.getByRole('checkbox').check()
  await button('确认开卡',dialog).click()
  await button('权益明细',row(plate)).click()
  await dialog.getByText('页面测试月卡').waitFor()
  await button('关闭',dialog).click()
  for(const [path,title] of [['payments','收款流水'],['reports','统计报表']]){
    await view(path,title)
    const [file] = await Promise.all([page.waitForEvent('download'), button(path==='payments'?'导出查询结果':'导出日报').click()])
    assert.equal(await file.failure(),null)
  }
  for(const [path,title] of [['users','用户权限'],['logs','操作日志'],['account','个人设置'],['active','在场车辆']]) await view(path,title)
  step('recover from lost space query')
  await page.route('**/api/spaces', route=>route.abort(), {times:1})
  await page.goto(base + '/#/spaces')
  await button('重试').click()
  await page.locator('.slot').filter({hasText:'U001'}).waitFor()
  await page.setViewportSize({width:390,height:844})
  await view('','工作台')
  await button('打开菜单').click()
  await button('退出登录').click()
  await button('登录').waitFor()
  assert.deepEqual(errors,[])
  console.log('PASS - Vue pages, parking, card, downloads and narrow-screen navigation')
}
try {
  if(process.argv.includes('--setup')) await setup()
  else await operate()
} catch(error) {
  // Avoid logging user input, credential strings or response bodies.
  console.error('Failed at',stage,'with',error.name, 'responses', errors)
  console.error('Browser errors:',await page.getByRole('alert').count())
  const frame=String(error.stack).split('\n').find(s=>s.includes('live.mjs:'))
  if(frame)console.error(frame)
  process.exitCode=1
} finally {
  await browser.close()
}
