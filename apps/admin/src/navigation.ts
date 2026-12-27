import { LayoutDashboard, Grid2x2, LogIn, LogOut, CarFront, History, Car, CreditCard, ReceiptText,
  ChartColumn, MapPinned, Coins, Users, ScrollText, UserRound } from '@lucide/vue'

export const pages = [
  {path:'/', group:'停车业务', title:'工作台', icon:LayoutDashboard, component:()=>import('./views/Home.vue')},
  {path:'/spaces', group:'停车业务', title:'车位总览', icon:Grid2x2, component:()=>import('./views/Spaces.vue')},
  {path:'/entry', group:'停车业务', title:'车辆入场', icon:LogIn, component:()=>import('./views/Entry.vue')},
  {path:'/exit', group:'停车业务', title:'出场结算', icon:LogOut, component:()=>import('./views/Exit.vue')},
  {path:'/active', group:'停车业务', title:'在场车辆', icon:CarFront, component:()=>import('./views/Records.vue')},
  {path:'/history', group:'停车业务', title:'停车记录', icon:History, component:()=>import('./views/Records.vue')},
  {path:'/vehicles', group:'经营管理', title:'车辆档案', icon:Car, component:()=>import('./views/Vehicles.vue')},
  {path:'/cards', group:'经营管理', title:'月卡管理', icon:CreditCard, component:()=>import('./views/Cards.vue')},
  {path:'/payments', group:'经营管理', title:'收款流水', icon:ReceiptText, component:()=>import('./views/Payments.vue')},
  {path:'/reports', group:'经营管理', title:'统计报表', icon:ChartColumn, component:()=>import('./views/Reports.vue')},
  {path:'/areas', group:'系统设置', title:'区域与车位', icon:MapPinned, component:()=>import('./views/Areas.vue'),admin:true},
  {path:'/pricing', group:'系统设置', title:'费率与套餐', icon:Coins, component:()=>import('./views/Pricing.vue'),admin:true},
  {path:'/users', group:'系统设置', title:'用户权限', icon:Users, component:()=>import('./views/Users.vue'),admin:true},
  {path:'/logs', group:'系统设置', title:'操作日志', icon:ScrollText, component:()=>import('./views/Logs.vue'),admin:true},
  {path:'/account', group:'', title:'个人设置', icon:UserRound, component:()=>import('./views/Account.vue')},
]
