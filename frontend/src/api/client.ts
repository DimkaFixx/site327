import type { AccessGroup, AccessGroupPayload, AccessRules, AuditEventItem, Audience, CompetenciesResponse, DevBlogPayload, DevBlogPost, DocItem, DocsSection, EquipmentResponse, FormItem, FormTab, HomePage, MarkdownSettings, RegulationsStore, Session, Soldier, UserAccount, VerificationCodeAdminItem, WhatsNewFeed } from "../types";
import type { NewYearSettings } from "../types";

const API_URL = import.meta.env.VITE_API_URL ?? "http://localhost:8000";
const OFFLINE_API_CACHE = "star327-api-v2";
// Only share outstanding reads. Never reuse a completed response across sessions.
const pendingReads = new Map<string, Promise<unknown>>();
let refreshInFlight: Promise<Session> | null = null;

function readCookie(name: string) {
  const prefix = `${name}=`;
  return document.cookie
    .split(";")
    .map((item) => item.trim())
    .find((item) => item.startsWith(prefix))
    ?.slice(prefix.length) ?? "";
}

function withCsrf(headers: Headers, method?: string) {
  const normalizedMethod = (method || "GET").toUpperCase();
  if (!["POST", "PUT", "PATCH", "DELETE"].includes(normalizedMethod)) return;
  const token = readCookie("star327_csrf");
  if (token) headers.set("X-CSRF-Token", decodeURIComponent(token));
}

function readStoredSessionNickname() {
  const raw = localStorage.getItem("star327_session");
  if (!raw) return "";
  try {
    return (JSON.parse(raw) as Session).profile?.nickname ?? "";
  } catch {
    return "";
  }
}

function clearOfflineApiCache() {
  if ("caches" in window) void caches.delete(OFFLINE_API_CACHE).catch(() => undefined);
  navigator.serviceWorker?.controller?.postMessage({ type: "CLEAR_API_CACHE" });
}

function saveSession(session: Session) {
  if (readStoredSessionNickname() !== session.profile.nickname) {
    pendingReads.clear();
    clearOfflineApiCache();
  }
  const safeSession = { ...session, token: "", refresh_token: "" };
  localStorage.removeItem("star327_token");
  localStorage.removeItem("star327_refresh_token");
  localStorage.setItem("star327_session", JSON.stringify(safeSession));
  window.dispatchEvent(new CustomEvent("star327-session", { detail: safeSession }));
}

function clearSession() {
  pendingReads.clear();
  clearOfflineApiCache();
  localStorage.removeItem("star327_token");
  localStorage.removeItem("star327_refresh_token");
  localStorage.removeItem("star327_session");
  window.dispatchEvent(new CustomEvent("star327-session", { detail: null }));
}

async function readErrorMessage(response: Response) {
  const fallback = `HTTP ${response.status}`;
  const text = await response.text();
  if (!text) return fallback;
  try {
    const payload = JSON.parse(text) as { detail?: unknown };
    if (typeof payload.detail === "string") return payload.detail;
    if (Array.isArray(payload.detail)) {
      return payload.detail
        .map((item) => {
          if (typeof item === "string") return item;
          if (item && typeof item === "object" && "msg" in item) return String(item.msg);
          return "";
        })
        .filter(Boolean)
        .join("; ") || fallback;
    }
  } catch {
    return text;
  }
  return text;
}

async function performRefreshSession(): Promise<Session> {
  const headers = new Headers({ "Content-Type": "application/json" });
  withCsrf(headers, "POST");
  const response = await fetch(`${API_URL}/api/auth/refresh`, {
    method: "POST",
    headers,
    credentials: "include",
  });
  if (!response.ok) {
    if (response.status === 401) {
      clearSession();
      throw new Error("Сессия истекла, войдите заново");
    }
    throw new Error("Не удалось проверить сессию");
  }
  const session = (await response.json()) as Session;
  saveSession(session);
  return session;
}

function refreshSession(): Promise<Session> {
  // Several requests can receive 401 at once when the access token expires.
  // Refresh tokens are rotated by the backend, therefore those requests must
  // share one refresh operation instead of invalidating each other's token.
  if (!refreshInFlight) {
    refreshInFlight = performRefreshSession().finally(() => {
      refreshInFlight = null;
    });
  }
  return refreshInFlight;
}

function request<T>(path: string, options: RequestInit = {}, retry = true): Promise<T> {
  // Requests with a caller-owned abort signal have independent lifetimes.
  if ((options.method ?? "GET") !== "GET" || options.signal) {
    return performRequest<T>(path, options, retry);
  }
  const current = pendingReads.get(path);
  if (current) return current as Promise<T>;
  const read = performRequest<T>(path, options, retry).finally(() => {
    if (pendingReads.get(path) === read) pendingReads.delete(path);
  });
  pendingReads.set(path, read);
  return read;
}

async function performRequest<T>(path: string, options: RequestInit = {}, retry = true): Promise<T> {
  const headers = new Headers(options.headers);
  headers.set("Content-Type", "application/json");
  withCsrf(headers, options.method);

  const response = await fetch(`${API_URL}${path}`, { ...options, credentials: "include", headers });
  if (!response.ok) {
    const message = await readErrorMessage(response);
    if (response.status === 401 && retry && !path.startsWith("/api/auth/")) {
      await refreshSession();
      return performRequest<T>(path, options, false);
    }
    throw new Error(message || `HTTP ${response.status}`);
  }
  if (options.method && options.method !== "GET") pendingReads.clear();
  return response.json() as Promise<T>;
}

async function uploadRequest<T>(path: string, body: FormData, retry = true): Promise<T> {
  const headers = new Headers();
  withCsrf(headers, "POST");

  const response = await fetch(`${API_URL}${path}`, { method: "POST", credentials: "include", headers, body });
  if (!response.ok) {
    const message = await readErrorMessage(response);
    if (response.status === 401 && retry) {
      await refreshSession();
      return uploadRequest<T>(path, body, false);
    }
    throw new Error(message || `HTTP ${response.status}`);
  }
  return response.json() as Promise<T>;
}

export const api = {
  login: (nickname: string, password?: string) =>
    request<Session>("/api/auth/login", {
      method: "POST",
      body: JSON.stringify({ nickname, password: password || undefined }),
    }),
  refreshSession,
  saveSession,
  clearSession,
  logout: async () => {
    const headers = new Headers();
    withCsrf(headers, "POST");
    const response = await fetch(`${API_URL}/api/auth/logout`, { method: "POST", credentials: "include", headers });
    if (!response.ok) throw new Error(await readErrorMessage(response));
    clearSession();
  },
  setPassword: (password: string) =>
    request<Session>("/api/auth/password", {
      method: "POST",
      body: JSON.stringify({ password }),
    }),
  resendVerificationCode: () =>
    request<Session>("/api/auth/verification/resend", {
      method: "POST",
    }),
  confirmVerificationCode: (code: string) =>
    request<Session>("/api/auth/verification/confirm", {
      method: "POST",
      body: JSON.stringify({ code }),
    }),
  me: () => request<Session>("/api/me", { cache: "no-store" }),
  home: () => request<HomePage>("/api/home"),
  newYearSettings: (signal: AbortSignal) =>
    request<NewYearSettings>("/api/new-year", { cache: "no-store", signal }, false),
  soldiers: () => request<Soldier[]>("/api/soldiers"),
  equipment: () => request<EquipmentResponse>("/api/equipment"),
  soldierCompetencies: (nickname: string) => request<CompetenciesResponse>(`/api/soldiers/competencies?nickname=${encodeURIComponent(nickname)}`),
  forms: () => request<FormTab[]>("/api/forms"),
  docs: () => request<DocsSection[]>("/api/docs"),
  docsSettings: () => request<MarkdownSettings>("/api/docs-settings"),
  doc: (id: string) => request<DocItem>(`/api/docs/${encodeURIComponent(id)}`),
  whatsNew: (signal: AbortSignal) => request<WhatsNewFeed>("/api/whats-new", { signal }, false),
  markWhatsNewRead: (through: string) => request<{ read: boolean }>("/api/whats-new/read", {
    method: "POST",
    body: JSON.stringify({ through }),
  }, false),
  devBlogPosts: () => request<DevBlogPost[]>("/api/admin/dev-blog"),
  publishDevBlogPost: (payload: DevBlogPayload) => request<DevBlogPost>("/api/admin/dev-blog", {
    method: "POST",
    body: JSON.stringify(payload),
  }),
  updateDevBlogPost: (id: number, payload: DevBlogPayload) => request<DevBlogPost>(`/api/admin/dev-blog/${id}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  }),
  deleteDevBlogPost: (id: number) => request<{ deleted: boolean }>(`/api/admin/dev-blog/${id}`, { method: "DELETE" }),
  adminStore: () => request<{ tabs: FormTab[] }>("/api/admin/forms-store"),
  adminDocsStore: () => request<{ sections: DocsSection[]; markdown_settings: MarkdownSettings }>("/api/admin/docs-store"),
  updateDocsSettings: (payload: MarkdownSettings) =>
    request<MarkdownSettings>("/api/admin/docs-settings", { method: "PUT", body: JSON.stringify(payload) }),
  accessRules: () => request<AccessRules>("/api/admin/access-rules"),
  docAccessRules: () => request<AccessRules>("/api/admin/doc-access-rules"),
  createAccessGroup: (payload: AccessGroupPayload) =>
    request<AccessGroup>("/api/admin/access-groups", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  updateAccessGroup: (id: string, payload: AccessGroupPayload) =>
    request<AccessGroup>(`/api/admin/access-groups/${encodeURIComponent(id)}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  deleteAccessGroup: (id: string) =>
    request<{ deleted: boolean }>(`/api/admin/access-groups/${encodeURIComponent(id)}`, { method: "DELETE" }),
  createDocAccessGroup: (payload: AccessGroupPayload) =>
    request<AccessGroup>("/api/admin/doc-access-groups", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  updateDocAccessGroup: (id: string, payload: AccessGroupPayload) =>
    request<AccessGroup>(`/api/admin/doc-access-groups/${encodeURIComponent(id)}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  deleteDocAccessGroup: (id: string) =>
    request<{ deleted: boolean }>(`/api/admin/doc-access-groups/${encodeURIComponent(id)}`, { method: "DELETE" }),
  adminUsers: () => request<UserAccount[]>("/api/admin/users"),
  adminVerificationCodes: () => request<VerificationCodeAdminItem[]>("/api/admin/verification-codes"),
  deleteVerificationCodes: (nickname: string) =>
    request<{ deleted: number }>(`/api/admin/verification-codes/${encodeURIComponent(nickname)}`, { method: "DELETE" }),
  adminAudit: () => request<AuditEventItem[]>("/api/admin/audit"),
  syncSoldiersAndEquipment: () => request<{ soldiers: number; online_rows: number }>("/api/admin/soldiers-sync", { method: "POST" }),
  syncCompetencies: () => request<{ rows: number; medals_rows: number }>("/api/admin/competencies-sync", { method: "POST" }),
  regulations: () => request<RegulationsStore>("/api/admin/regulations"),
  updateRegulations: (payload: RegulationsStore) => request<RegulationsStore>("/api/admin/regulations", { method: "PUT", body: JSON.stringify(payload) }),
  updateHome: (payload: HomePage) =>
    request<HomePage>("/api/admin/home", {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  updateNewYearSettings: (payload: NewYearSettings) =>
    request<NewYearSettings>("/api/admin/new-year", {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
  resetUserPassword: (nickname: string) =>
    request<{ reset: boolean }>(`/api/admin/users/${encodeURIComponent(nickname)}/password`, { method: "DELETE" }),
  updateUserRoles: (nickname: string, role: UserAccount["role"]) =>
    request<UserAccount>(`/api/admin/users/${encodeURIComponent(nickname)}/roles`, {
      method: "PATCH",
      body: JSON.stringify({ role }),
    }),
  createTab: (title: string, audience: Audience) =>
    request<FormTab>("/api/admin/tabs", {
      method: "POST",
      body: JSON.stringify({ title, audience }),
    }),
  deleteTab: (id: string) =>
    request<{ deleted: boolean }>(`/api/admin/tabs/${id}`, { method: "DELETE" }),
  moveTab: (id: string, direction: "up" | "down") =>
    request<{ moved: boolean }>(`/api/admin/tabs/${id}/move`, { method: "POST", body: JSON.stringify({ direction }) }),
  createForm: (payload: Omit<FormItem, "id">) =>
    request<FormItem>("/api/admin/forms", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  updateForm: (id: string, payload: Omit<FormItem, "id">) =>
    request<FormItem>(`/api/admin/forms/${encodeURIComponent(id)}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  deleteForm: (id: string) =>
    request<{ deleted: boolean }>(`/api/admin/forms/${id}`, { method: "DELETE" }),
  moveForm: (id: string, direction: "up" | "down") =>
    request<{ moved: boolean }>(`/api/admin/forms/${id}/move`, { method: "POST", body: JSON.stringify({ direction }) }),
  createDocsSection: (title: string, audience: Audience) =>
    request<DocsSection>("/api/admin/docs-sections", {
      method: "POST",
      body: JSON.stringify({ title, audience }),
    }),
  deleteDocsSection: (id: string) =>
    request<{ deleted: boolean }>(`/api/admin/docs-sections/${id}`, { method: "DELETE" }),
  moveDocsSection: (id: string, direction: "up" | "down") =>
    request<{ moved: boolean }>(`/api/admin/docs-sections/${id}/move`, { method: "POST", body: JSON.stringify({ direction }) }),
  createDoc: (payload: Omit<DocItem, "id">) =>
    request<DocItem>("/api/admin/docs", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  updateDoc: (id: string, payload: Omit<DocItem, "id">) =>
    request<DocItem>(`/api/admin/docs/${id}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  deleteDoc: (id: string) =>
    request<{ deleted: boolean }>(`/api/admin/docs/${id}`, { method: "DELETE" }),
  moveDoc: (id: string, direction: "up" | "down") =>
    request<{ moved: boolean }>(`/api/admin/docs/${id}/move`, { method: "POST", body: JSON.stringify({ direction }) }),
  uploadImage: (file: File) => {
    const body = new FormData();
    body.append("file", file);
    return uploadRequest<{ url: string }>("/api/admin/uploads/image", body);
  },
};
