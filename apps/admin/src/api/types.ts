export type Money = number | string
export type Channel = 'CASH' | 'WECHAT' | 'ALIPAY'
export type Role = 'ADMIN' | 'CASHIER'
export type Page<T> = { items: T[]; total: number }
export interface User {
  user_id: number; username: string; display_name: string; role_code: Role; is_enabled: boolean
}
export interface Setup {
  required: boolean; locked?: boolean; server?: string; database?: string
  sql_user?: string; trust_certificate?: boolean; message?: string; needs_admin?: boolean
}
export interface VehicleType {type_id: number; type_name: string}
export interface Vehicle extends VehicleType {
  vehicle_id: number; plate: string; visit_count: number; active_record_id: number | null
}
export interface Area {
  area_id: number; area_code: string; area_name: string; floor_label: string | null; is_enabled: boolean
  total_count: number; open_count: number; occupied_count: number; available_count: number
  usage_percent: Money | null
}
export interface Space {
  space_id: number; code: string; area_id: number; area_name: string; area_code: string
  space_type: string; service_state: 'OPEN' | 'REPAIR' | 'DISABLED'; area_enabled: boolean
  elapsed_seconds: number | null; occupied: boolean; is_available: boolean; record_id: number | null; card_id: number | null
  plate: string | null; type_name: string | null; entered_at: string | null
}
export interface Rule extends VehicleType {
  rule_id: number; is_current: boolean; effective_at: string; free_minutes: number; first_minutes: number
  first_fee: Money; step_minutes: number; step_fee: Money; cap_minutes: number; cap_fee: Money
}
export interface Stay {
  record_id: number; elapsed_seconds: number; vehicle_id: number; plate: string; type_name: string; space_id: number
  area_name: string; area_code: string; code: string; entered_at: string; exited_at: string | null
  card_id: number | null; entered_by_name: string; exited_by_name: string | null
  gross_fee: Money | null; amount_due: Money | null; payment_id: number | null; channel: Channel | null
}
export interface Quote extends Omit<Rule,'is_current'|'type_name'> {
  record_id: number; quoted_at: string; total_seconds: number; covered_seconds: number
  billable_seconds: number; gross_fee: Money; amount_due: Money
}
export interface Receipt {
  record_id: number; exited_at: string; gross_fee: Money; amount_due: Money
  payment_id: number | null; channel: Channel | null
}
export interface Plan extends VehicleType {
  package_id: number; package_name: string; months: number; price: Money; is_enabled: boolean
}
export interface Card extends VehicleType {
  card_id: number; vehicle_id: number; plate: string; package_name: string; term_id: number
  status: 'ACTIVE' | 'EXPIRED' | 'DISABLED'; valid_from: string; valid_until: string; disabled_at: string | null
}
export interface Term {
  term_id: number; package_name: string; term_kind: 'ISSUE'|'RENEW'; amount: Money | null
  channel: Channel | null; paid_at: string | null; valid_from: string; valid_until: string
}
export interface Payment {
  payment_id: number; record_id: number | null; term_id: number | null; amount: Money
  paid_at: string; plate: string; operator_name: string; channel: Channel; kind: 'parking' | 'card'
  term_kind: 'ISSUE'|'RENEW'|null; package_name: string | null
}
export interface Log {
  log_id: number; operator_name: string; occurred_at: string; action_code: string
  target_type: string; target_id: number; detail: string
}
export interface Day {
  date: string; entries: number; exits: number; payment_count: number
  parking_revenue: Money; card_revenue: Money; total_revenue: Money
}
export interface Report {
  today: string; days: Day[]; channels: {channel: Channel; amount: Money}[]
}
