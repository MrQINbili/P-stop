import { LayoutDashboard, BookUser, CalendarCheck, FilePenLine, ChartColumn, Landmark, Users, ScrollText, UserRound } from '@lucide/vue'
export const pages = [
  {path:'/', group:'学籍业务', title:'工作台', icon:LayoutDashboard, component:()=>import('./views/Home.vue')},
  {path:'/students', group:'学籍业务', title:'学生档案', icon:BookUser, component:()=>import('./views/Students.vue')},
  {path:'/registrations', group:'学籍业务', title:'学期注册', icon:CalendarCheck, component:()=>import('./views/Registrations.vue')},
  {path:'/changes', group:'学籍业务', title:'学籍异动', icon:FilePenLine, component:()=>import('./views/Changes.vue')},
  {path:'/reports', group:'学籍业务', title:'学籍统计', icon:ChartColumn, component:()=>import('./views/Reports.vue')},
  {path:'/catalog', group:'教务设置', title:'教学基础数据', icon:Landmark, component:()=>import('./views/Catalog.vue'),admin:true},
  {path:'/users', group:'教务设置', title:'用户权限', icon:Users, component:()=>import('./views/Users.vue'),admin:true},
  {path:'/logs', group:'教务设置', title:'操作日志', icon:ScrollText, component:()=>import('./views/Logs.vue'),admin:true},
  {path:'/account', group:'', title:'个人设置', icon:UserRound, component:()=>import('./views/Account.vue')},
]
