import type {
  AccountUpdatePayload,
  ActionLogItem,
  AuthMeResponse,
  AuthTokens,
  CalendarEvent,
  CalendarEventCreatePayload,
  CalendarEventUpdatePayload,
  ChangePasswordPayload,
  ChatMessageItem,
  Conversation,
  HealthResponse,
  InsightsResponse,
  LoginPayload,
  LogOutcomePayload,
  MemoriesResponse,
  NotificationItem,
  NotificationsResponse,
  PlanOperation,
  PlanProposal,
  Profile,
  ProfileUpdatePayload,
  RegisterPayload,
  RegisterResponse,
  ResolvePlanResponse,
  SendMessageResponse,
  Task,
  TaskCreatePayload,
  TaskUpdatePayload,
  User,
} from "@/types/tempo";

const API_BASE_URL = (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000").replace(
  /\/$/,
  ""
);

const ACCESS_TOKEN_KEY = "tempo_access_token";
const REFRESH_TOKEN_KEY = "tempo_refresh_token";

export class ApiError extends Error {
  status: number;
  body: unknown;

  constructor(status: number, message: string, body?: unknown) {
    super(message);
    this.status = status;
    this.body = body;
  }
}

export function getStoredTokens(): AuthTokens | null {
  if (typeof window === "undefined") return null;
  const access = window.localStorage.getItem(ACCESS_TOKEN_KEY);
  const refresh = window.localStorage.getItem(REFRESH_TOKEN_KEY);
  if (!access || !refresh) return null;
  return { access, refresh };
}

export function setStoredTokens(tokens: AuthTokens): void {
  if (typeof window === "undefined") return;
  window.localStorage.setItem(ACCESS_TOKEN_KEY, tokens.access);
  window.localStorage.setItem(REFRESH_TOKEN_KEY, tokens.refresh);
}

export function clearStoredTokens(): void {
  if (typeof window === "undefined") return;
  window.localStorage.removeItem(ACCESS_TOKEN_KEY);
  window.localStorage.removeItem(REFRESH_TOKEN_KEY);
}

async function tryRefreshAccessToken(): Promise<string | null> {
  const tokens = getStoredTokens();
  if (!tokens?.refresh) return null;

  const response = await fetch(`${API_BASE_URL}/api/auth/refresh/`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ refresh: tokens.refresh }),
  });

  if (!response.ok) {
    clearStoredTokens();
    return null;
  }

  const data = (await response.json()) as { access: string };
  setStoredTokens({ access: data.access, refresh: tokens.refresh });
  return data.access;
}

export async function apiFetch<T>(
  path: string,
  init: RequestInit = {},
  options: { auth?: boolean } = {}
): Promise<T> {
  const useAuth = options.auth ?? false;
  const headers = new Headers(init.headers);
  const isFormData = typeof FormData !== "undefined" && init.body instanceof FormData;
  if (!headers.has("Content-Type") && init.body && !isFormData) {
    headers.set("Content-Type", "application/json");
  }

  if (useAuth) {
    const tokens = getStoredTokens();
    if (tokens?.access) {
      headers.set("Authorization", `Bearer ${tokens.access}`);
    }
  }

  let response = await fetch(`${API_BASE_URL}${path}`, {
    ...init,
    headers,
  });

  if (useAuth && response.status === 401) {
    const newAccess = await tryRefreshAccessToken();
    if (newAccess) {
      headers.set("Authorization", `Bearer ${newAccess}`);
      response = await fetch(`${API_BASE_URL}${path}`, {
        ...init,
        headers,
      });
    }
  }

  if (!response.ok) {
    let body: unknown = null;
    try {
      body = await response.json();
    } catch {
      body = await response.text().catch(() => null);
    }
    throw new ApiError(response.status, `Request failed with status ${response.status}`, body);
  }

  if (response.status === 204) {
    return undefined as T;
  }
  return response.json() as Promise<T>;
}

export function extractErrorMessage(err: unknown, fallback: string): string {
  if (err instanceof ApiError && err.body && typeof err.body === "object") {
    const record = err.body as Record<string, unknown>;
    if (typeof record.detail === "string") return record.detail;
    for (const value of Object.values(record)) {
      if (Array.isArray(value) && typeof value[0] === "string") return value[0];
      if (typeof value === "string") return value;
      if (value && typeof value === "object") {
        const nested = Object.values(value as Record<string, unknown>)[0];
        if (Array.isArray(nested) && typeof nested[0] === "string") return nested[0];
      }
    }
  }
  return fallback;
}

export function getHealth(): Promise<HealthResponse> {
  return apiFetch<HealthResponse>("/api/health/");
}

export async function registerUser(payload: RegisterPayload): Promise<RegisterResponse> {
  const data = await apiFetch<RegisterResponse>("/api/auth/register/", {
    method: "POST",
    body: JSON.stringify(payload),
  });
  setStoredTokens(data.tokens);
  return data;
}

export async function loginUser(payload: LoginPayload): Promise<AuthMeResponse> {
  const tokens = await apiFetch<AuthTokens>("/api/auth/login/", {
    method: "POST",
    body: JSON.stringify(payload),
  });
  setStoredTokens(tokens);
  return getMe();
}

export async function loginDemo(reset = true): Promise<RegisterResponse> {
  const data = await apiFetch<RegisterResponse>("/api/auth/demo/", {
    method: "POST",
    body: JSON.stringify({ reset }),
  });
  setStoredTokens(data.tokens);
  return data;
}

export function getMe(): Promise<AuthMeResponse> {
  return apiFetch<AuthMeResponse>("/api/auth/me/", {}, { auth: true });
}

export function getProfile(): Promise<Profile> {
  return apiFetch<Profile>("/api/profile/", {}, { auth: true });
}

export function updateProfile(payload: ProfileUpdatePayload): Promise<Profile> {
  return apiFetch<Profile>(
    "/api/profile/",
    {
      method: "PATCH",
      body: JSON.stringify(payload),
    },
    { auth: true }
  );
}

export function updateAccount(payload: AccountUpdatePayload): Promise<User> {
  return apiFetch<User>(
    "/api/account/",
    {
      method: "PATCH",
      body: JSON.stringify(payload),
    },
    { auth: true }
  );
}

export function changePassword(payload: ChangePasswordPayload): Promise<{ detail: string }> {
  return apiFetch<{ detail: string }>(
    "/api/account/password/",
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
    { auth: true }
  );
}

export function uploadAvatar(file: File): Promise<User> {
  const formData = new FormData();
  formData.append("avatar", file);
  return apiFetch<User>(
    "/api/account/avatar/",
    {
      method: "POST",
      body: formData,
    },
    { auth: true }
  );
}

export function removeAvatar(): Promise<User> {
  return apiFetch<User>(
    "/api/account/avatar/",
    {
      method: "DELETE",
    },
    { auth: true }
  );
}

// ------------------------------------------------------------------ Tasks

export function listTasks(status?: string): Promise<Task[]> {
  const query = status ? `?status=${encodeURIComponent(status)}` : "";
  return apiFetch<Task[]>(`/api/tasks/${query}`, {}, { auth: true });
}

export function createTask(payload: TaskCreatePayload): Promise<Task> {
  return apiFetch<Task>(
    "/api/tasks/",
    { method: "POST", body: JSON.stringify(payload) },
    { auth: true }
  );
}

export function updateTask(id: string, payload: TaskUpdatePayload): Promise<Task> {
  return apiFetch<Task>(
    `/api/tasks/${id}/`,
    { method: "PATCH", body: JSON.stringify(payload) },
    { auth: true }
  );
}

export function deleteTask(id: string): Promise<void> {
  return apiFetch<void>(`/api/tasks/${id}/`, { method: "DELETE" }, { auth: true });
}

// ------------------------------------------------------------------ Calendar Events

export function listCalendarEvents(weekStart: string): Promise<CalendarEvent[]> {
  return apiFetch<CalendarEvent[]>(
    `/api/calendar/events/?week_start=${encodeURIComponent(weekStart)}`,
    {},
    { auth: true }
  );
}

export function createCalendarEvent(payload: CalendarEventCreatePayload): Promise<CalendarEvent> {
  return apiFetch<CalendarEvent>(
    "/api/calendar/events/",
    { method: "POST", body: JSON.stringify(payload) },
    { auth: true }
  );
}

export function updateCalendarEvent(
  id: string,
  payload: CalendarEventUpdatePayload
): Promise<CalendarEvent> {
  return apiFetch<CalendarEvent>(
    `/api/calendar/events/${id}/`,
    { method: "PATCH", body: JSON.stringify(payload) },
    { auth: true }
  );
}

export function deleteCalendarEvent(id: string): Promise<void> {
  return apiFetch<void>(`/api/calendar/events/${id}/`, { method: "DELETE" }, { auth: true });
}

// ------------------------------------------------------------------ Chat & Conversations

export function listConversations(): Promise<Conversation[]> {
  return apiFetch<Conversation[]>("/api/chat/conversations/", {}, { auth: true });
}

export function createConversation(title?: string): Promise<Conversation> {
  return apiFetch<Conversation>(
    "/api/chat/conversations/",
    { method: "POST", body: JSON.stringify(title ? { title } : {}) },
    { auth: true }
  );
}

export function renameConversation(id: string, title: string): Promise<Conversation> {
  return apiFetch<Conversation>(
    `/api/chat/conversations/${id}/`,
    { method: "PATCH", body: JSON.stringify({ title }) },
    { auth: true }
  );
}

export function deleteConversation(id: string): Promise<void> {
  return apiFetch<void>(`/api/chat/conversations/${id}/`, { method: "DELETE" }, { auth: true });
}

export function listChatMessages(conversationId?: string | null): Promise<ChatMessageItem[]> {
  const query = conversationId
    ? `?conversation_id=${encodeURIComponent(conversationId)}`
    : "";
  return apiFetch<ChatMessageItem[]>(`/api/chat/messages/${query}`, {}, { auth: true });
}

export function sendChatMessage(
  message: string,
  weekStart?: string,
  conversationId?: string | null
): Promise<SendMessageResponse> {
  return apiFetch<SendMessageResponse>(
    "/api/chat/messages/",
    {
      method: "POST",
      body: JSON.stringify({
        message,
        week_start: weekStart ?? null,
        conversation_id: conversationId ?? null,
      }),
    },
    { auth: true }
  );
}

export function clearChatMessages(conversationId?: string | null): Promise<void> {
  const query = conversationId
    ? `?conversation_id=${encodeURIComponent(conversationId)}`
    : "";
  return apiFetch<void>(`/api/chat/messages/${query}`, { method: "DELETE" }, { auth: true });
}

// ------------------------------------------------------------------ Memories

export function listMemories(): Promise<MemoriesResponse> {
  return apiFetch<MemoriesResponse>("/api/memories/", {}, { auth: true });
}

export function deleteMemory(memoryId: string): Promise<void> {
  return apiFetch<void>(
    `/api/memories/${encodeURIComponent(memoryId)}/`,
    { method: "DELETE" },
    { auth: true }
  );
}

// ------------------------------------------------------------------ Plan Review

export function listPlanProposals(status?: string): Promise<PlanProposal[]> {
  const query = status ? `?status=${encodeURIComponent(status)}` : "";
  return apiFetch<PlanProposal[]>(`/api/plans/${query}`, {}, { auth: true });
}

export function resolvePlanProposal(
  planId: string,
  action: "approve" | "decline",
  operations?: PlanOperation[]
): Promise<ResolvePlanResponse> {
  return apiFetch<ResolvePlanResponse>(
    `/api/plans/${encodeURIComponent(planId)}/resolve/`,
    {
      method: "POST",
      body: JSON.stringify(
        operations !== undefined ? { action, operations } : { action }
      ),
    },
    { auth: true }
  );
}

// ------------------------------------------------------------------ Action History & Undo

export function listActionHistory(): Promise<ActionLogItem[]> {
  return apiFetch<ActionLogItem[]>("/api/history/", {}, { auth: true });
}

export function revertAction(actionId: string): Promise<ActionLogItem> {
  return apiFetch<ActionLogItem>(
    `/api/history/${encodeURIComponent(actionId)}/revert/`,
    { method: "POST" },
    { auth: true }
  );
}

// ------------------------------------------------------------------ Notifications / Reminders

export function listNotifications(): Promise<NotificationsResponse> {
  return apiFetch<NotificationsResponse>("/api/notifications/", {}, { auth: true });
}

export function markNotificationRead(notificationId: string): Promise<NotificationItem> {
  return apiFetch<NotificationItem>(
    `/api/notifications/${encodeURIComponent(notificationId)}/read/`,
    { method: "POST" },
    { auth: true }
  );
}

export function markAllNotificationsRead(): Promise<NotificationsResponse> {
  return apiFetch<NotificationsResponse>(
    "/api/notifications/read-all/",
    { method: "POST" },
    { auth: true }
  );
}

// ------------------------------------------------------------------ Insights & Outcomes

export function getInsights(): Promise<InsightsResponse> {
  return apiFetch<InsightsResponse>("/api/insights/", {}, { auth: true });
}

export function logTaskOutcome(payload: LogOutcomePayload): Promise<{ id: string }> {
  return apiFetch<{ id: string }>(
    "/api/insights/outcomes/",
    { method: "POST", body: JSON.stringify(payload) },
    { auth: true }
  );
}

export function deleteTaskOutcome(outcomeId: string): Promise<void> {
  return apiFetch<void>(
    `/api/insights/outcomes/${encodeURIComponent(outcomeId)}/`,
    { method: "DELETE" },
    { auth: true }
  );
}
