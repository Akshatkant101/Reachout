export interface FactSheet {
  name: string;
  college: string;
  degree: string;
  role?: string;
  city: string;
  skills: string[];
  past_companies: string[];
  projects: string[];
  interests: string[];
  summary: string;
  links?: {
    portfolio?: string;
    github?: string;
    linkedin?: string;
    resume?: string;
  };
  resume_url?: string;
  github_url?: string;
  portfolio_url?: string;
  linkedin_url?: string;
  inferred_fields?: string[];
}

export interface ProfileResponse {
  id: number;
  name: string;
  fact_sheet: FactSheet;
}

export interface StartupSummary {
  id: number;
  name: string;
  domain: string;
  sector: string;
  stage: string;
  city: string;
  description: string;
  why_work_here: string;
}

export interface FounderSummary {
  id: number;
  startup_id: number;
  name: string;
  role: string;
  college: string;
  past_companies: string;
  skills: string;
  bio: string;
  email: string;
  email_status: string;
  startup: StartupSummary;
}

export interface MatchItem {
  id: number;
  user_id: number;
  founder_id: number;
  score: number;
  label?: "Strong" | "Good" | "Weak" | string;
  reasons: string;
  founder: FounderSummary;
}

export interface ClaimCheck {
  claim: string;
  supported: boolean;
}

export interface EmailResponse {
  id: number;
  match_id: number;
  subject: string;
  subject_options?: string[];
  body: string;
  grounding_passed: boolean;
  status: string;
  startup_claims?: ClaimCheck[];
  candidate_claims?: ClaimCheck[];
  claims?: ClaimCheck[];
  unsupported_claims: string[];
  attempts: number;
  draft_mode?: string;
  draft_path?: string;
  fallback_reason?: string;
  founder_name: string;
  startup_name: string;
}

export interface SendEmailResponse {
  id: number;
  status: string;
  sent_to: string;
  outreach_stage: string;
}

export type OutreachStage = "Drafted" | "Sent" | "Replied" | "Follow-up";

export interface OutreachItem {
  id: number;
  email_id: number;
  match_id: number;
  stage: OutreachStage;
  notes: string;
  updated_at: string;
  subject: string;
  email_status: string;
  founder_id: number;
  founder_name: string;
  startup_name: string;
  startup_sector: string;
}

export const API_BASE =
  process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "") || "http://localhost:8000";

const USER_ID_KEY = "reachout_user_id";

export function getStoredUserId(): number | null {
  if (typeof window === "undefined") return null;
  const raw = window.localStorage.getItem(USER_ID_KEY);
  if (!raw) return null;
  const parsed = Number(raw);
  return Number.isFinite(parsed) && parsed > 0 ? parsed : null;
}

export function setStoredUserId(id: number): void {
  if (typeof window === "undefined") return;
  window.localStorage.setItem(USER_ID_KEY, String(id));
}

export function clearStoredUserId(): void {
  if (typeof window === "undefined") return;
  window.localStorage.removeItem(USER_ID_KEY);
  invalidateApiCache();
}

const CACHE_TTL_MS = 20_000;
const apiCache = new Map<string, { data: unknown; expiresAt: number }>();
const inflightRequests = new Map<string, Promise<unknown>>();

export function invalidateApiCache(prefix?: string): void {
  if (!prefix) {
    apiCache.clear();
    return;
  }
  for (const key of Array.from(apiCache.keys())) {
    if (key.startsWith(prefix)) {
      apiCache.delete(key);
    }
  }
}

async function cachedGet<T>(path: string, ttlMs = CACHE_TTL_MS): Promise<T> {
  const now = Date.now();
  const cached = apiCache.get(path);
  if (cached && cached.expiresAt > now) {
    return cached.data as T;
  }
  const existing = inflightRequests.get(path);
  if (existing) {
    return existing as Promise<T>;
  }
  const p = request<T>(path)
    .then((data) => {
      apiCache.set(path, { data, expiresAt: Date.now() + ttlMs });
      return data;
    })
    .finally(() => {
      inflightRequests.delete(path);
    });
  inflightRequests.set(path, p);
  return p;
}

export async function checkHealth(): Promise<boolean> {
  try {
    const res = await fetch(`${API_BASE}/health`);
    return res.ok;
  } catch {
    return false;
  }
}

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, init);
  if (!res.ok) {
    let message = `Request failed (${res.status})`;
    try {
      const err = await res.json();
      if (err?.detail) {
        message = typeof err.detail === "string" ? err.detail : JSON.stringify(err.detail);
      }
    } catch {
      // ignore JSON parse errors
    }
    throw new ApiError(message, res.status);
  }
  return (await res.json()) as T;
}

export async function uploadCv(file: File): Promise<ProfileResponse> {
  const form = new FormData();
  form.append("file", file);
  const res = await request<ProfileResponse>("/profile/upload", {
    method: "POST",
    body: form,
  });
  invalidateApiCache();
  return res;
}

export async function createProfile(
  name: string,
  factSheet: FactSheet
): Promise<ProfileResponse> {
  const res = await request<ProfileResponse>("/profile", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ name, fact_sheet: factSheet }),
  });
  invalidateApiCache();
  return res;
}

export async function getProfile(userId: number): Promise<ProfileResponse> {
  return cachedGet<ProfileResponse>(`/profile/${userId}`);
}

export async function updateProfile(
  userId: number,
  name: string,
  factSheet: FactSheet
): Promise<ProfileResponse> {
  const res = await request<ProfileResponse>(`/profile/${userId}`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ name, fact_sheet: factSheet }),
  });
  invalidateApiCache(`/profile/${userId}`);
  invalidateApiCache(`/matches/${userId}`);
  return res;
}

export async function getMatches(userId: number): Promise<MatchItem[]> {
  return cachedGet<MatchItem[]>(`/matches/${userId}`);
}

export async function getFounder(founderId: number): Promise<FounderSummary> {
  return cachedGet<FounderSummary>(`/founders/${founderId}`, 60_000);
}

export async function draftEmail(params: {
  match_id?: number;
  user_id?: number;
  founder_id?: number;
  scenario?: string;
}): Promise<EmailResponse> {
  const res = await request<EmailResponse>("/emails/draft", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(params),
  });
  invalidateApiCache("/outreach");
  apiCache.set(`/emails/${res.id}`, { data: res, expiresAt: Date.now() + CACHE_TTL_MS });
  return res;
}

export async function getEmail(emailId: number): Promise<EmailResponse> {
  return cachedGet<EmailResponse>(`/emails/${emailId}`);
}

export async function updateEmail(
  emailId: number,
  subject: string,
  body: string
): Promise<EmailResponse> {
  const res = await request<EmailResponse>(`/emails/${emailId}`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ subject, body }),
  });
  apiCache.set(`/emails/${emailId}`, { data: res, expiresAt: Date.now() + CACHE_TTL_MS });
  invalidateApiCache("/outreach");
  return res;
}

export async function sendTestEmail(
  emailId: number,
  files?: File[]
): Promise<SendEmailResponse> {
  let res: SendEmailResponse;
  if (files && files.length > 0) {
    const form = new FormData();
    for (const file of files) {
      form.append("files", file);
    }
    res = await request<SendEmailResponse>(`/emails/${emailId}/send`, {
      method: "POST",
      body: form,
    });
  } else {
    res = await request<SendEmailResponse>(`/emails/${emailId}/send`, {
      method: "POST",
    });
  }
  invalidateApiCache(`/emails/${emailId}`);
  invalidateApiCache("/outreach");
  return res;
}

export async function listOutreach(userId?: number | null): Promise<OutreachItem[]> {
  const qs = userId ? `?user_id=${userId}` : "";
  return cachedGet<OutreachItem[]>(`/outreach${qs}`);
}

export async function updateOutreach(
  id: number,
  stage: OutreachStage,
  notes?: string
): Promise<OutreachItem> {
  const res = await request<OutreachItem>("/outreach", {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ id, stage, notes }),
  });
  invalidateApiCache("/outreach");
  return res;
}

