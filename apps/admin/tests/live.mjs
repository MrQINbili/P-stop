// Browser tests only for the isolated Windows runner provisioned by test-windows-launch.py.
import assert from 'node:assert/strict'
import {chromium} from 'playwright-core'
const env = process.env
const base = env.CAMPUS_E2E_URL
if (process.platform !== 'win32' || env.RUNNER_ENVIRONMENT !== 'github-hosted' ||
    !/^\(localdb\)\\Campus[\da-f]{32}$/i.test(env.CAMPUS_TEST_SERVER) ||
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
const student='UI2026001'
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
  await page.goto(base+'/'+env.CAMPUS_SETUP_FRAGMENT)
  await page.getByLabel('服务器实例').fill(env.CAMPUS_SETUP_INSTANCE)
  await page.getByLabel('数据库名').fill(env.CAMPUS_SETUP_NAME)
  await button('连接数据库').click()
  await page.getByLabel('管理员账号').fill(env.CAMPUS_E2E_ADMIN)
  await page.locator('input[type=password]').first().fill(env.CAMPUS_E2E_PASSWORD)
  await page.getByLabel('确认密码').fill(env.CAMPUS_E2E_PASSWORD)
  await button('初始化并登录').click()
  await page.getByRole('link',{name:'开始设置'}).waitFor({timeout:60000})
  assert(!page.url().includes('setup='))
  assert.equal(await page.evaluate(()=>sessionStorage.getItem('setupToken')),null)
  assert.deepEqual(errors,[])
  console.log('PASS - first administrator, empty student roster and initial setup')
}

async function operate() {
  step('login')
  await page.goto(base)
  await page.getByLabel('登录账号').fill(env.CAMPUS_E2E_ADMIN)
  await page.locator('input[type=password]').fill(env.CAMPUS_E2E_PASSWORD)
  await button('登录').click()
  await page.getByRole('heading',{name:'工作台'}).waitFor()
  await view('catalog','教学基础数据')
  await button('新增院系').click()
  await dialog.getByLabel('院系编号').fill('UI')
  await dialog.getByLabel('院系名称').fill('界面测试学院')
  await button('保存',dialog).click()
  await row('界面测试学院').waitFor()
  await view('students','学生档案')
  await button('新增学生').click()
  await dialog.getByLabel('学号').fill(student)
  await dialog.getByLabel('姓名').fill('测试学生甲')
  await dialog.getByLabel('性别').selectOption('F')
  const today=(await (await page.request.get(base+'/api/reports')).json()).today
  await dialog.getByLabel('入学日期').fill(today)
  await dialog.getByLabel('所在班级').selectOption({index:1})
  await button('保存档案',dialog).click()
  await row(student).getByText('学期未分配').waitFor()
  await button('编辑',row(student)).click()
  await dialog.getByText('学期未分配').waitFor()
  await page.keyboard.press('Escape')
  await row(student).getByRole('link',{name:'注册',exact:true}).click()
  step('semester registration')
  await dialog.getByLabel('注册学期').selectOption({index:1})
  await button('确认注册',dialog).click()
  await row(student).waitFor()
  await view('students','学生档案')
  assert.equal(await row(student).getByRole('link',{name:'注册',exact:true}).count(),0)
  const term = await page.request.post(base+'/api/semesters', {
    headers:{'X-Campus-Request':'1'},
    data:{semester_name:'更正测试学期',start_date:today,end_date:today}
  })
  assert(term.ok())
  await button('编辑',row(student)).click()
  await dialog.getByLabel('更改学期').selectOption(String((await term.json()).semester_id))
  await button('保存档案',dialog).click()
  await row(student).getByText('更正测试学期').waitFor()
  await row(student).getByRole('link',{name:'申请异动'}).click()
  step('administrator submits and reviews own request')
  await dialog.getByLabel('异动类型').selectOption('SUSPEND')
  await dialog.getByLabel('申请原因').fill('测试申请')
  await button('提交申请',dialog).click()
  await button('审核',row(student)).click()
  await dialog.getByLabel('审核结果').selectOption('APPROVED')
  await dialog.getByLabel('审核意见').fill('管理员审核本人申请测试')
  await button('确认审核',dialog).click()
  await row(student).getByText('已通过').waitFor()
  await view('reports','学籍统计')
  const [file] = await Promise.all([page.waitForEvent('download'), button('导出院系统计').click()])
  assert.equal(await file.failure(),null)
  for(const [path,title] of [['users','用户权限'],['logs','操作日志'],['account','个人设置']]) await view(path,title)
  step('retry failed query')
  await page.route('**/api/students?*', route=>route.abort(), {times:1})
  await page.goto(base + '/#/students')
  await button('重试').click()
  await row(student).waitFor()
  await page.setViewportSize({width:390,height:844})
  await view('','工作台')
  await button('打开菜单').click()
  await button('退出登录').click()
  await button('登录').waitFor()
  assert.deepEqual(errors,[])
  console.log('PASS - Vue pages, student files, registrations, requests, downloads and narrow-screen navigation')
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
