export interface User {
  id: string;
  email: string;
  full_name: string;
  role: "admin" | "partnership_manager" | "coordinator" | "viewer";
  region_scope: string | null;
  is_active: boolean;
  last_login_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
}

export interface College {
  id: string;
  name: string;
  code: string;
  college_type: string;
  tier: string;
  status: string;
  city: string;
  state: string;
  country: string;
  website: string | null;
  accreditation_meta: Record<string, unknown>;
  relationship_score: number;
  account_owner_id: string;
  created_at: string;
  updated_at: string;
}

export interface Department {
  id: string;
  college_id: string;
  name: string;
  student_strength: number | null;
  metadata: Record<string, unknown>;
}

export interface InstitutionalContact {
  id: string;
  college_id: string;
  department_id: string | null;
  full_name: string;
  designation: string;
  role_category: string;
  email: string;
  phone: string | null;
  linkedin_url: string | null;
  is_primary: boolean;
  status: string;
  created_at: string;
  updated_at: string;
}

export interface MoUDeliverable {
  id: string;
  mou_id: string;
  title: string;
  deliverable_type: string;
  target_count: number;
  completed_count: number;
  due_date: string | null;
  status: string;
}

export interface MoU {
  id: string;
  college_id: string;
  parent_mou_id: string | null;
  mou_number: string;
  title: string;
  mou_type: string;
  status: string;
  signed_date: string | null;
  effective_date: string;
  expiry_date: string;
  auto_renew: boolean;
  notice_period_days: number;
  document_url: string | null;
  terms_metadata: Record<string, unknown>;
  owner_id: string;
  version: number;
  created_at: string;
  updated_at: string;
  deliverables?: MoUDeliverable[];
}

export interface Enquiry {
  id: string;
  college_id: string | null;
  contact_id: string | null;
  source: string;
  enquiry_type: string;
  subject: string;
  description: string;
  priority: string;
  status: string;
  assigned_to: string | null;
  converted_mou_id: string | null;
  converted_event_id: string | null;
  sla_due_at: string | null;
  custom_fields: Record<string, unknown>;
  version: number;
  created_at: string;
  updated_at: string;
}

export interface FollowUpActivity {
  id: string;
  college_id: string;
  contact_id: string | null;
  enquiry_id: string | null;
  mou_id: string | null;
  event_id: string | null;
  activity_type: string;
  subject: string;
  notes: string | null;
  outcome: string | null;
  scheduled_at: string | null;
  completed_at: string | null;
  next_follow_up_at: string | null;
  status: string;
  owner_id: string;
  created_at: string;
  updated_at: string;
}

export interface EventSession {
  id: string;
  event_id: string;
  title: string;
  speaker_name: string | null;
  speaker_affiliation: string | null;
  track_name: string | null;
  session_start: string;
  session_end: string;
}

export interface EventItem {
  id: string;
  college_id: string;
  mou_id: string | null;
  deliverable_id: string | null;
  title: string;
  event_type: string;
  mode: string;
  venue_or_link: string | null;
  start_at: string;
  end_at: string;
  capacity: number | null;
  status: string;
  organizer_id: string;
  form_schema: Array<{ name: string; required?: boolean; type?: string }>;
  feedback_summary: { avg_rating?: number; nps?: number; responses?: number };
  created_at: string;
  updated_at: string;
  sessions?: EventSession[];
}

export interface RosterImportJob {
  id: string;
  college_id: string;
  event_id: string | null;
  uploaded_by: string;
  celery_task_id: string;
  file_url: string;
  status: string;
  total_rows: number;
  success_rows: number;
  failed_rows: number;
  error_report: Array<{ row: number; reason: string }>;
  created_at: string;
  completed_at: string | null;
}

export interface CertificateVerification {
  certificate_code: string;
  student_name: string;
  college_name: string;
  event_title: string;
  event_date: string;
  registration_status: string;
}

export interface NotificationItem {
  id: string;
  user_id: string;
  category: string;
  title: string;
  message: string;
  entity_ref: Record<string, unknown>;
  is_read: boolean;
  created_at: string;
}

export interface DashboardSummary {
  total_colleges: number;
  active_colleges: number;
  avg_relationship_score: number;
  mou_radar: {
    expiring_7d: number;
    expiring_30d: number;
    expiring_90d: number;
    active_total: number;
  };
  open_enquiries: number;
  overdue_sla_enquiries: number;
  scheduled_follow_ups: number;
  overdue_follow_ups: number;
  upcoming_events: number;
  total_student_engagements: number;
  top_colleges: Array<{
    id: string;
    name: string;
    code: string;
    tier: string;
    relationship_score: number;
  }>;
  cached: boolean;
}

export interface PagedResponse<T> {
  items: T[];
  total: number;
  limit: number;
  offset: number;
}
