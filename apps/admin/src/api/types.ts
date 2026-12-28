export type Role = 'ADMIN' | 'REGISTRAR'
export type Page<T> = { items: T[]; total: number }
export interface User {
  user_id: number; username: string; display_name: string; role_code: Role; is_enabled: boolean
}
export interface Setup {
  required: boolean; locked?: boolean; server?: string; database?: string
  sql_user?: string; trust_certificate?: boolean; message?: string; needs_admin?: boolean
}
import type {changes,decisionNames,statusNames} from '../format'
export type ChangeType=keyof typeof changes
export type Decision=keyof typeof decisionNames
export type Status=keyof typeof statusNames
export interface Department {department_id:number;department_code:string;department_name:string}
export interface Major {major_id:number;major_name:string;major_code:string;department_id:number;department_name:string}
export interface Group {class_id:number;class_name:string;class_code:string;major_id:number;major_name:string;department_id:number;department_name:string;entry_year:number}
export interface Semester {semester_id:number;semester_name:string;start_date:string;end_date:string;is_current:boolean}
export interface Student extends Group {student_id:number;student_no:string;student_name:string;gender:'M'|'F';admission_date:string;status:Status;pending_request_id:number|null;semester_id:number|null;semester_name:string|null}
interface Person {student_id:number;student_no:string;student_name:string}
export interface Registration extends Person {registration_id:number;semester_id:number;semester_name:string;class_name:string;major_name:string;department_name:string;operator_name:string;registered_at:string}
export interface Change extends Person {
  request_id:number; change_type:ChangeType; from_status:Status; reason:string; status:Decision
  from_class_name:string;target_class_name:string|null;from_major_name:string;target_major_name:string|null
  submitted_at:string;submitted_by:number;submitter_name:string;reviewed_at:string|null;reviewer_name:string|null;review_note:string|null
}
export interface Detail {student:Student;registrations:Registration[];changes:Change[]}
export interface Log {log_id:number;operator_name:string;occurred_at:string;action_code:string;target_type:string;target_id:number;detail:string}
export interface Counts {student_count:number;active_count:number;suspended_count:number;withdrawn_count:number;graduated_count:number;registered_count:number}
export interface Report extends Counts {
  today:string;semester_id:number|null;pending_count:number
  departments:(Counts & {department_id:number;department_name:string})[]
  changes:{change_type:ChangeType;total:number;pending:number;approved:number;rejected:number}[]
}
