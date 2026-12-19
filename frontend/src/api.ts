import type {
  ChatResponse,
  Conversation,
  Message,
  ModelProvider,
  Page,
  ProviderOption,
  User,
} from "./types";

type ApiErrorBody = { error?: { message?: string; code?: string } };
let csrfToken: string | null = null;

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const method = (init.method ?? "GET").toUpperCase();
  const headers = new Headers(init.headers);
  if (init.body) headers.set("Content-Type", "application/json");
  if (!["GET", "HEAD", "OPTIONS"].includes(method)) {
    csrfToken ??= await fetchCsrfToken();
    headers.set("X-CSRF-Token", csrfToken);
  }

  const response = await fetch(path, {
    ...init,
    method,
    headers,
    credentials: "same-origin",
  });
  if (!response.ok) {
    if (response.status === 401) csrfToken = null;
    const body = (await response.json().catch(() => ({}))) as ApiErrorBody;
    throw new Error(body.error?.message ?? `Request failed (${response.status})`);
  }
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

async function fetchCsrfToken(): Promise<string> {
  const response = await fetch("/api/v1/auth/csrf", { credentials: "same-origin" });
  if (!response.ok) throw new Error("Your session expired. Sign in again.");
  const data = (await response.json()) as { csrf_token: string };
  return data.csrf_token;
}

export const api = {
  currentUser: () => request<User>("/api/v1/auth/me"),
  providers: () => request<ProviderOption[]>("/api/v1/providers"),
  conversations: () =>
    request<Page<Conversation>>("/api/v1/conversations?limit=100&offset=0"),
  createConversation: (title?: string) =>
    request<Conversation>("/api/v1/conversations", {
      method: "POST",
      body: JSON.stringify(title ? { title } : {}),
    }),
  messages: (id: string) =>
    request<{ conversation_id: string; items: Message[]; limit: number; offset: number; total: number }>(
      `/api/v1/conversations/${encodeURIComponent(id)}/messages?limit=100&offset=0`,
    ),
  sendMessage: (conversationId: string, content: string, provider: ModelProvider) =>
    request<ChatResponse>(
      `/api/v1/conversations/${encodeURIComponent(conversationId)}/messages`,
      { method: "POST", body: JSON.stringify({ content, provider }) },
    ),
  deleteConversation: (id: string) =>
    request<void>(`/api/v1/conversations/${encodeURIComponent(id)}`, { method: "DELETE" }),
  logout: async () => {
    await request<void>("/api/v1/auth/logout", { method: "POST" });
    csrfToken = null;
  },
};
