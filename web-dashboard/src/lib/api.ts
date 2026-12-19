const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
const TOKEN_KEY = "tracker_access_token";

export interface UserProfile {
  id: string;
  email: string;
  full_name: string;
  role: "worker" | "manager" | "admin";
  timezone: string;
}

export interface ProjectItem {
  id: string;
  name: string;
  client_name: string | null;
  hourly_rate: string;
  is_active: boolean;
}

export interface MinuteBucket {
  m: number;
  keys: number;
  mouse: number;
}

export interface DiaryScreenshot {
  id: string;
  monitor_index: number;
  width: number;
  height: number;
  captured_at: string;
  upload_status: string;
  thumb_url: string | null;
  full_url: string | null;
}

export interface DiarySegment {
  id: string;
  project_id: string;
  project_name: string;
  segment_start: string;
  memo: string;
  active_app: string | null;
  window_title: string | null;
  active_minutes: number;
  minute_activity: MinuteBucket[];
  status: string;
  screenshots: DiaryScreenshot[];
}

export interface ReportSummaryRow {
  user_id: string;
  worker_name: string;
  worker_email: string;
  project_id: string;
  project_name: string;
  hourly_rate: string;
  blocks_count: number;
  logged_minutes: number;
  active_minutes: number;
  activity_percent: number;
  billable_amount: string;
}

export function getToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem(TOKEN_KEY);
}

export function setToken(token: string): void {
  localStorage.setItem(TOKEN_KEY, token);
}

export function clearToken(): void {
  localStorage.removeItem(TOKEN_KEY);
}

function authHeaders(json = false): HeadersInit {
  const token = getToken();
  return json
    ? { Authorization: `Bearer ${token}`, "Content-Type": "application/json" }
    : { Authorization: `Bearer ${token}` };
}

export async function login(email: string, password: string) {
  const res = await fetch(`${API_BASE}/api/v1/auth/login`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || "Invalid email or password");
  }
  return res.json();
}

export async function fetchMe(): Promise<UserProfile> {
  const res = await fetch(`${API_BASE}/api/v1/auth/me`, { headers: authHeaders() });
  if (!res.ok) throw new Error("Failed to load user profile");
  return res.json();
}

export async function fetchUsers(): Promise<UserProfile[]> {
  const res = await fetch(`${API_BASE}/api/v1/users`, { headers: authHeaders() });
  if (!res.ok) throw new Error("Failed to load team members");
  return res.json();
}

export async function createTeamUser(payload: {
  email: string;
  password: string;
  full_name: string;
  role: "worker" | "manager" | "admin";
  timezone?: string;
}): Promise<UserProfile> {
  const res = await fetch(`${API_BASE}/api/v1/users`, {
    method: "POST",
    headers: authHeaders(true),
    body: JSON.stringify({ timezone: "UTC", ...payload }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || "Failed to create team member");
  }
  return res.json();
}

export async function fetchProjects(includeInactive = false): Promise<ProjectItem[]> {
  const qs = includeInactive ? "?include_inactive=true" : "";
  const res = await fetch(`${API_BASE}/api/v1/projects${qs}`, { headers: authHeaders() });
  if (!res.ok) throw new Error("Failed to load projects");
  return res.json();
}

export async function createProject(payload: {
  name: string;
  client_name?: string | null;
  hourly_rate: number;
}): Promise<ProjectItem> {
  const res = await fetch(`${API_BASE}/api/v1/projects`, {
    method: "POST",
    headers: authHeaders(true),
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || "Failed to create project");
  }
  return res.json();
}

export async function updateProject(
  projectId: string,
  payload: Partial<{
    name: string;
    client_name: string | null;
    hourly_rate: number;
    is_active: boolean;
  }>
): Promise<ProjectItem> {
  const res = await fetch(`${API_BASE}/api/v1/projects/${projectId}`, {
    method: "PATCH",
    headers: authHeaders(true),
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || "Failed to update project");
  }
  return res.json();
}

export async function fetchDiary(
  dayIso: string,
  userId?: string,
  projectId?: string
): Promise<DiarySegment[]> {
  const params = new URLSearchParams({ day: dayIso });
  if (userId) params.set("user_id", userId);
  if (projectId) params.set("project_id", projectId);

  const res = await fetch(`${API_BASE}/api/v1/diary?${params.toString()}`, {
    headers: authHeaders(),
  });
  if (!res.ok) throw new Error("Failed to load Work Diary");
  return res.json();
}

export async function fetchReportSummary(
  startDate: string,
  endDate: string,
  userId?: string,
  projectId?: string
): Promise<ReportSummaryRow[]> {
  const params = new URLSearchParams({
    start_date: startDate,
    end_date: endDate,
  });
  if (userId) params.set("user_id", userId);
  if (projectId) params.set("project_id", projectId);

  const res = await fetch(`${API_BASE}/api/v1/diary/summary?${params.toString()}`, {
    headers: authHeaders(),
  });
  if (!res.ok) throw new Error("Failed to load report summary");
  return res.json();
}

export async function deleteSegment(segmentId: string): Promise<void> {
  const res = await fetch(`${API_BASE}/api/v1/segments/${segmentId}`, {
    method: "DELETE",
    headers: authHeaders(),
  });
  if (!res.ok) throw new Error("Failed to delete segment");
}

export async function downloadCsv(
  startDate: string,
  endDate: string,
  userId?: string,
  projectId?: string
): Promise<void> {
  const params = new URLSearchParams({
    start_date: startDate,
    end_date: endDate,
  });
  if (userId) params.set("user_id", userId);
  if (projectId) params.set("project_id", projectId);

  const res = await fetch(`${API_BASE}/api/v1/diary/export.csv?${params.toString()}`, {
    headers: authHeaders(),
  });
  if (!res.ok) throw new Error("Failed to export CSV");
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = `timesheet_${startDate}_to_${endDate}.csv`;
  a.click();
  URL.revokeObjectURL(url);
}

export interface DiarySegment {
  id: string;
  project_id: string;
  project_name: string;
  segment_start: string;
  memo: string;
  active_app: string | null;
  window_title: string | null;
  duration_minutes: number;
  active_minutes: number;
  minute_activity: MinuteBucket[];
  status: string;
  screenshots: DiaryScreenshot[];
}