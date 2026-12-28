export const roles = {ADMIN:'管理员',REGISTRAR:'学籍员'}
export const statusNames = {ACTIVE:'在读', SUSPENDED:'休学', WITHDRAWN:'退学', GRADUATED:'毕业'}
export const decisionNames = {PENDING:'待审核',APPROVED:'已通过',REJECTED:'已驳回'}
export const changes = {TRANSFER_MAJOR:'转专业',TRANSFER_CLASS:'转班',SUSPEND:'休学',RESUME:'复学',WITHDRAW:'退学',GRADUATE:'毕业'}
export const displayTime = (value?: string | null) => value?.replace('T',' ').slice(0,19) ?? '—'
export const isTransfer = (type:string) => type==='TRANSFER_MAJOR' || type==='TRANSFER_CLASS'
export function allowedTypes(status:keyof typeof statusNames): (keyof typeof changes)[] {
  if(status==='ACTIVE')return ['TRANSFER_MAJOR','TRANSFER_CLASS','SUSPEND','WITHDRAW','GRADUATE']
  return status==='SUSPENDED'?['RESUME','WITHDRAW']:[]
}
export function csvCell(value:string|number) {
  const text=String(value).replace(/^[\s\uFEFF]*[=+@\-＝＋＠－]/u, s=>"'"+s)
  return '"'+text.replaceAll('"','""')+'"'
}
