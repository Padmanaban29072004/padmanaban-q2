const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export type User = {
  id: number;
  email: string;
  full_name: string;
  is_active: boolean;
  created_at: string;
};

export type Agent = {
  id: number;
  owner_id: number;
  name: string;
  description: string;
  personality: string;
  system_prompt: string;
  llm_provider: string;
  llm_model: string;
  temperature: number;
  tts_voice: string;
  tts_model: string;
  stt_model: string;
  is_published: boolean;
  public_slug: string | null;
  is_available: boolean;
  created_at: string;
  updated_at: string;
};

export type DocumentItem = {
  id: number;
  agent_id: number;
  filename: string;
  content_type: string;
  status: string;
  error_message: string | null;
  created_at: string;
};

export type ToolItem = {
  id: number;
  name: string;
  display_name: string;
  description: string;
  parameters_schema: string;
  requires_confirmation: boolean;
  is_builtin: boolean;
  endpoint_url: string | null;
  http_method: string;
  created_at: string;
};

export type AgentTool = {
  id: number;
  agent_id: number;
  tool_id: number;
  enabled: boolean;
  config_json: string;
  tool?: ToolItem;
};

export type Conversation = {
  id: number;
  agent_id: number;
  user_id: number | null;
  session_id: string;
  source: string;
  status: string;
  created_at: string;
  ended_at: string | null;
  messages: Message[];
};

export type Message = {
  id: number;
  conversation_id: number;
  role: string;
  content: string;
  latency_ms: number | null;
  meta_json: string;
  created_at: string;
};

export type AnalyticsSummary = {
  total_sessions: number;
  total_messages: number;
  avg_latency_ms: number;
  error_count: number;
  sessions_by_day: { date: string; count: number }[];
  top_agents: { agent_id: number; name: string; sessions: number }[];
};

export type TurnResult = {
  type?: string;
  transcript_user: string;
  reply_text: string;
  audio_base64: string;
  audio_format: string;
  latency_ms: number;
  needs_confirmation: boolean;
  confirmation: {
    confirmation_id: string;
    tool_name: string;
    arguments: Record<string, unknown>;
    message: string;
  } | null;
  rag_chunks_used: number;
  tool_results: unknown[];
};

function authHeaders(token?: string | null): HeadersInit {
  const headers: HeadersInit = {};
  if (token) headers.Authorization = `Bearer ${token}`;
  return headers;
}

async function request<T>(
  path: string,
  options: RequestInit = {},
  token?: string | null
): Promise<T> {
  const headers = new Headers(options.headers || {});
  if (token) headers.set("Authorization", `Bearer ${token}`);
  if (!(options.body instanceof FormData) && !headers.has("Content-Type") && options.body) {
    headers.set("Content-Type", "application/json");
  }
  const res = await fetch(`${API_URL}${path}`, { ...options, headers });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const data = await res.json();
      detail = data.detail || JSON.stringify(data);
    } catch {
      /* ignore */
    }
    throw new Error(typeof detail === "string" ? detail : JSON.stringify(detail));
  }
  if (res.status === 204) return undefined as T;
  return res.json();
}

export const api = {
  register: (body: { email: string; password: string; full_name: string }) =>
    request<{ access_token: string; user: User }>("/api/auth/register", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  login: (body: { email: string; password: string }) =>
    request<{ access_token: string; user: User }>("/api/auth/login", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  me: (token: string) => request<User>("/api/auth/me", {}, token),
  listAgents: (token: string) => request<Agent[]>("/api/agents", {}, token),
  createAgent: (token: string, body: Partial<Agent>) =>
    request<Agent>("/api/agents", { method: "POST", body: JSON.stringify(body) }, token),
  getAgent: (token: string, id: number) => request<Agent>(`/api/agents/${id}`, {}, token),
  updateAgent: (token: string, id: number, body: Partial<Agent>) =>
    request<Agent>(`/api/agents/${id}`, { method: "PATCH", body: JSON.stringify(body) }, token),
  deleteAgent: (token: string, id: number) =>
    request<void>(`/api/agents/${id}`, { method: "DELETE" }, token),
  publishAgent: (token: string, id: number) =>
    request<Agent>(`/api/agents/${id}/publish`, { method: "POST" }, token),
  unpublishAgent: (token: string, id: number) =>
    request<Agent>(`/api/agents/${id}/unpublish`, { method: "POST" }, token),
  getPublicAgent: (slug: string) =>
    request<Pick<Agent, "id" | "name" | "description" | "personality" | "tts_voice" | "public_slug" | "is_available">>(
      `/api/agents/public/${slug}`
    ),
  listDocuments: (token: string, agentId: number) =>
    request<DocumentItem[]>(`/api/agents/${agentId}/documents`, {}, token),
  uploadDocument: async (token: string, agentId: number, file: File) => {
    const form = new FormData();
    form.append("file", file);
    return request<DocumentItem>(
      `/api/agents/${agentId}/documents`,
      { method: "POST", body: form },
      token
    );
  },
  deleteDocument: (token: string, agentId: number, docId: number) =>
    request<void>(`/api/agents/${agentId}/documents/${docId}`, { method: "DELETE" }, token),
  listTools: (token: string) => request<ToolItem[]>("/api/tools", {}, token),
  listAgentTools: (token: string, agentId: number) =>
    request<AgentTool[]>(`/api/agents/${agentId}/tools`, {}, token),
  attachTool: (token: string, agentId: number, toolId: number) =>
    request<AgentTool>(
      `/api/agents/${agentId}/tools`,
      { method: "POST", body: JSON.stringify({ tool_id: toolId, enabled: true }) },
      token
    ),
  detachTool: (token: string, agentId: number, agentToolId: number) =>
    request<void>(`/api/agents/${agentId}/tools/${agentToolId}`, { method: "DELETE" }, token),
  createVoiceSession: (token: string) =>
    request<{ session_id: string }>("/api/voice/session", { method: "POST" }, token),
  voiceTurn: async (
    token: string,
    agentId: number,
    sessionId: string,
    payload: { text?: string; audio?: Blob; source?: string }
  ) => {
    const form = new FormData();
    form.append("session_id", sessionId);
    form.append("source", payload.source || "playground");
    if (payload.text) form.append("text", payload.text);
    if (payload.audio) form.append("audio", payload.audio, "audio.webm");
    return request<TurnResult>(`/api/voice/agents/${agentId}/turn`, { method: "POST", body: form }, token);
  },
  voiceConfirm: async (
    token: string,
    agentId: number,
    sessionId: string,
    confirmationId: string,
    approved: boolean
  ) => {
    const form = new FormData();
    form.append("session_id", sessionId);
    form.append("confirmation_id", confirmationId);
    form.append("approved", String(approved));
    return request<TurnResult>(
      `/api/voice/agents/${agentId}/confirm`,
      { method: "POST", body: form },
      token
    );
  },
  publicVoiceTurn: async (
    slug: string,
    sessionId: string,
    payload: { text?: string; audio?: Blob }
  ) => {
    const form = new FormData();
    form.append("session_id", sessionId);
    if (payload.text) form.append("text", payload.text);
    if (payload.audio) form.append("audio", payload.audio, "audio.webm");
    return request<TurnResult>(`/api/voice/public/${slug}/turn`, { method: "POST", body: form });
  },
  listConversations: (token: string, agentId?: number) =>
    request<Conversation[]>(
      `/api/conversations${agentId ? `?agent_id=${agentId}` : ""}`,
      {},
      token
    ),
  analytics: (token: string) => request<AnalyticsSummary>("/api/analytics/summary", {}, token),
  listCredentials: (token: string) =>
    request<{ id: number; provider: string; label: string; created_at: string; masked_key: string }[]>(
      "/api/credentials",
      {},
      token
    ),
  createCredential: (token: string, body: { provider: string; label: string; api_key: string }) =>
    request("/api/credentials", { method: "POST", body: JSON.stringify(body) }, token),
  health: () => request<{ status: string }>("/api/health"),
};

export { API_URL, authHeaders };
