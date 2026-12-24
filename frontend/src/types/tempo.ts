/**
 * Core domain types aligned 1:1 with ai-service/app/schemas.py and the Django backend.
 * Keep snake_case field names to match JSON payloads across all three services.
 */

export type Intent =
  | "schedule_change"
  | "reflection"
  | "feedback_on_plan"
  | "question"
  | "chitchat";

export type TaskPriority = "low" | "medium" | "high";
export type TaskStatus = "open" | "in_progress" | "done";
export type EventOutcome = "done" | "missed" | "partial" | "rescheduled";
export type EventRecurrence = "none" | "weekly";

export interface WorkHours {
  start: string; // HH:MM
  end: string; // HH:MM
}

export interface Profile {
  timezone: string; // IANA name, e.g. "Asia/Baku"
  language: string;
  work_hours: WorkHours;
  break_minutes: number;
  goals: string[];
}

export interface CalendarEvent {
  id: string;
  task_id: string | null;
  title: string;
  start: string; // ISO-8601 tz-aware datetime
  end: string; // ISO-8601 tz-aware datetime
  is_fixed: boolean;
  source?: "manual" | "ai";
  recurrence?: EventRecurrence;
  recurrence_until?: string | null; // YYYY-MM-DD inclusive
}

export interface Task {
  id: string;
  title: string;
  category: string;
  priority: TaskPriority;
  deadline: string | null;
  est_minutes: number;
  status: TaskStatus;
}

export interface CreateOp {
  op: "create";
  task_id: string | null;
  title: string;
  start: string;
  end: string;
  reason: string;
  recurrence?: "none" | "weekly";
}

export interface MoveOp {
  op: "move";
  event_id: string;
  start: string;
  end: string;
  reason: string;
}

export interface ResizeOp {
  op: "resize";
  event_id: string;
  start: string;
  end: string;
  reason: string;
}

export interface DeleteOp {
  op: "delete";
  event_id: string;
  reason: string;
}

export type PlanOperation = CreateOp | MoveOp | ResizeOp | DeleteOp;

export interface Plan {
  operations: PlanOperation[];
}

export interface DetectedEvent {
  task_id: string | null;
  task_ref: string;
  outcome: EventOutcome;
  date: string; // YYYY-MM-DD
  note: string | null;
}

export interface TimeSlot {
  weekday: string;
  hours: string;
  completion_rate: number;
}

export interface OftenMissed {
  category: string;
  miss_rate: number;
}

export interface AnalyzerSummary {
  period_end: string;
  sample_size: number;
  best_slots: TimeSlot[];
  worst_slots: TimeSlot[];
  duration_factor: Record<string, number>;
  often_missed: OftenMissed[];
}

export interface HealthResponse {
  status: "ok" | "degraded";
  service: string;
  database: string;
  ai_service: string;
}

export interface User {
  id: string;
  email: string;
  name: string;
  avatar_url: string | null;
  ui_language: string;
  theme: string;
  created_at: string;
}

export interface AccountUpdatePayload {
  name?: string;
  ui_language?: string;
  theme?: string;
}

export interface ChangePasswordPayload {
  current_password: string;
  new_password: string;
}

export interface TaskCreatePayload {
  title: string;
  category?: string;
  priority?: TaskPriority;
  deadline?: string | null;
  est_minutes: number;
  status?: TaskStatus;
}

export type TaskUpdatePayload = Partial<TaskCreatePayload>;

export interface CalendarEventCreatePayload {
  task_id?: string | null;
  title: string;
  start: string;
  end: string;
  is_fixed?: boolean;
  recurrence?: EventRecurrence;
  recurrence_until?: string | null;
}

export type CalendarEventUpdatePayload = Partial<CalendarEventCreatePayload>;

export type PlanProposalStatus = "pending" | "accepted" | "rejected";
export type PlanDecision = "pending" | "approved" | "edited" | "declined";

export interface PlanProposal {
  id: string;
  operations: PlanOperation[];
  final_operations?: PlanOperation[];
  status: PlanProposalStatus;
  decision?: PlanDecision;
  model_version?: string;
  request_id?: string;
  created_at: string;
  resolved_at: string | null;
}

export interface ResolvePlanResponse {
  proposal: PlanProposal;
  applied_count: number;
}

export interface Conversation {
  id: string;
  title: string;
  message_count: number;
  last_message_preview: string;
  created_at: string;
  updated_at: string;
}

export interface ChatMessageItem {
  id: string;
  conversation_id: string | null;
  role: "user" | "assistant";
  text: string;
  intents: Intent[];
  detected_events: DetectedEvent[];
  plan_proposal: PlanProposal | null;
  plan_error: string | null;
  model_version: string;
  created_at: string;
}

export interface SendMessageResponse {
  conversation: Conversation;
  user_message: ChatMessageItem;
  assistant_message: ChatMessageItem;
}

export interface MemoryItem {
  id: string;
  content?: string;
  text?: string;
  type?: string;
  kind?: string;
  importance?: string;
  created_at?: string;
}

export interface MemoriesResponse {
  available: boolean;
  memories: MemoryItem[];
  detail: string | null;
}

export type ActionLogType =
  | "event_created"
  | "event_updated"
  | "event_deleted"
  | "plan_applied";

export interface ActionLogItem {
  id: string;
  action_type: ActionLogType;
  summary: string;
  can_revert: boolean;
  reverted_at: string | null;
  created_at: string;
}

export type NotificationKind = "upcoming_event" | "deadline" | "missed_task";

export interface NotificationItem {
  id: string;
  kind: NotificationKind;
  title: string;
  body: string;
  is_read: boolean;
  created_at: string;
}

export interface NotificationsResponse {
  unread_count: number;
  notifications: NotificationItem[];
}

export interface SlotBreakdownItem extends TimeSlot {
  sample_size: number;
}

export interface CategoryBreakdownItem {
  category: string;
  total: number;
  done: number;
  missed: number;
  rescheduled: number;
  completion_rate: number;
  miss_rate: number;
  duration_factor: number | null;
}

export interface WeeklyHistoryItem {
  week_start: string;
  done: number;
  missed: number;
  partial: number;
  rescheduled: number;
  total: number;
  completion_rate: number;
  scheduled_events: number;
}

export interface OutcomeLogItem {
  id: string;
  task_id: string | null;
  task_ref: string;
  category: string;
  outcome: EventOutcome;
  date: string;
  estimated_minutes: number | null;
  actual_minutes: number | null;
  note: string | null;
  source: "chat" | "manual";
}

export interface InsightsResponse {
  period_end: string;
  sample_size: number;
  min_ai_samples: number;
  ai_ready: boolean;
  overall_completion_rate: number;
  current_streak: number;
  best_streak: number;
  avg_duration_factor: number | null;
  counts: {
    done: number;
    missed: number;
    partial: number;
    rescheduled: number;
  };
  best_slots: TimeSlot[];
  worst_slots: TimeSlot[];
  slot_breakdown: SlotBreakdownItem[];
  duration_factor: Record<string, number>;
  often_missed: OftenMissed[];
  category_breakdown: CategoryBreakdownItem[];
  weekly_history: WeeklyHistoryItem[];
  recent_outcomes: OutcomeLogItem[];
  analyzer_summary: AnalyzerSummary | null;
}

export interface LogOutcomePayload {
  task_id?: string | null;
  task_ref: string;
  category?: string;
  outcome: EventOutcome;
  date?: string;
  scheduled_start?: string | null;
  estimated_minutes?: number | null;
  actual_minutes?: number | null;
  note?: string | null;
}

export interface AuthTokens {
  access: string;
  refresh: string;
}

export interface AuthMeResponse {
  user: User;
  profile: Profile;
}

export interface RegisterResponse extends AuthMeResponse {
  tokens: AuthTokens;
}

export interface RegisterPayload {
  email: string;
  password: string;
  name?: string;
  timezone?: string;
}

export interface LoginPayload {
  email: string;
  password: string;
}

export type ProfileUpdatePayload = Partial<Profile>;
