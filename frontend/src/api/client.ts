import type { Account, Campaign, Chat, ChatFolder, Post, SendLog } from "../types";

function getInitData(): string {
  const tg = (window as unknown as { Telegram?: { WebApp?: { initData?: string } } }).Telegram?.WebApp;
  return tg?.initData || "";
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const headers: Record<string, string> = {
    ...(options.headers as Record<string, string> | undefined),
  };
  const initData = getInitData();
  if (initData) {
    headers["X-Telegram-Init-Data"] = initData;
  }
  if (!(options.body instanceof FormData) && !headers["Content-Type"]) {
    headers["Content-Type"] = "application/json";
  }

  const res = await fetch(path, { ...options, headers });
  if (!res.ok) {
    let msg = `HTTP ${res.status}`;
    try {
      const data = await res.json();
      msg = data.detail || msg;
    } catch {
      // ignore
    }
    throw new Error(msg);
  }
  return res.json() as Promise<T>;
}

export const api = {
  // Accounts
  listAccounts: () => request<Account[]>("/api/accounts"),
  addBot: (token: string, label?: string) =>
    request<Account>("/api/accounts/bot", {
      method: "POST",
      body: JSON.stringify({ token, label: label || null }),
    }),
  startUserbotLogin: (phone: string) =>
    request<{ login_token: string; message: string }>("/api/accounts/userbot/start-login", {
      method: "POST",
      body: JSON.stringify({ phone }),
    }),
  verifyUserbotCode: (login_token: string, code: string) =>
    request<{ status: "authorized" | "password_required"; account?: Account; message: string }>(
      "/api/accounts/userbot/verify-code",
      { method: "POST", body: JSON.stringify({ login_token, code }) }
    ),
  verifyUserbotPassword: (login_token: string, password: string) =>
    request<{ status: "authorized" | "password_required"; account?: Account; message: string }>(
      "/api/accounts/userbot/verify-password",
      { method: "POST", body: JSON.stringify({ login_token, password }) }
    ),
  syncAccountChats: (id: number) =>
    request<{ synced: number; added: number; updated: number }>(`/api/accounts/${id}/sync-chats`, {
      method: "POST",
    }),
  syncAccountFolders: (id: number) =>
    request<{ folders_imported: number; chats_linked: number }>(`/api/accounts/${id}/sync-folders`, {
      method: "POST",
    }),
  toggleAccount: (id: number) => request<Account>(`/api/accounts/${id}/toggle`, { method: "PATCH" }),
  deleteAccount: (id: number) => request<{ ok: boolean }>(`/api/accounts/${id}`, { method: "DELETE" }),

  // Chats & Folders
  listChats: () => request<Chat[]>("/api/chats"),
  addChatManual: (account_id: number, chat_ref: string) =>
    request<Chat>("/api/chats/manual", {
      method: "POST",
      body: JSON.stringify({ account_id, chat_ref }),
    }),
  resetChatStatus: (id: number) => request<Chat>(`/api/chats/${id}/reset-status`, { method: "POST" }),
  resetAllChatStatuses: () => request<{ ok: boolean; reset: number }>("/api/chats/reset-all-statuses", { method: "POST" }),
  deleteChat: (id: number) => request<{ ok: boolean }>(`/api/chats/${id}`, { method: "DELETE" }),
  bulkDeleteChats: (chat_ids: number[]) =>
    request<{ ok: boolean; deleted: number }>("/api/chats/bulk-delete", {
      method: "POST",
      body: JSON.stringify({ chat_ids }),
    }),
  listFolders: () => request<ChatFolder[]>("/api/folders"),
  createFolder: (name: string, chat_ids: number[]) =>
    request<ChatFolder>("/api/folders", { method: "POST", body: JSON.stringify({ name, chat_ids }) }),
  updateFolder: (id: number, payload: { name?: string; chat_ids?: number[] }) =>
    request<ChatFolder>(`/api/folders/${id}`, { method: "PATCH", body: JSON.stringify(payload) }),
  deleteFolder: (id: number) => request<{ ok: boolean }>(`/api/folders/${id}`, { method: "DELETE" }),

  // Posts
  listPosts: () => request<Post[]>("/api/posts"),
  createPost: (payload: { title: string; text: string; parse_mode: "HTML" | "plain" }) =>
    request<Post>("/api/posts", { method: "POST", body: JSON.stringify(payload) }),
  updatePost: (
    id: number,
    payload: { title?: string; text?: string; parse_mode?: "HTML" | "plain"; publish_mode?: "copy" | "forward" }
  ) => request<Post>(`/api/posts/${id}`, { method: "PATCH", body: JSON.stringify(payload) }),
  uploadPostMedia: (id: number, files: FileList) => {
    const fd = new FormData();
    Array.from(files).forEach((f) => fd.append("files", f));
    return request<Post>(`/api/posts/${id}/media`, { method: "POST", body: fd });
  },
  deletePostMedia: (postId: number, mediaId: number) =>
    request<Post>(`/api/posts/${postId}/media/${mediaId}`, { method: "DELETE" }),
  deletePost: (id: number) => request<{ ok: boolean }>(`/api/posts/${id}`, { method: "DELETE" }),

  // Campaigns
  listCampaigns: () => request<Campaign[]>("/api/campaigns"),
  createCampaign: (payload: Record<string, unknown>) =>
    request<Campaign>("/api/campaigns", { method: "POST", body: JSON.stringify(payload) }),
  updateCampaign: (id: number, payload: Record<string, unknown>) =>
    request<Campaign>(`/api/campaigns/${id}`, { method: "PATCH", body: JSON.stringify(payload) }),
  toggleCampaign: (id: number) => request<Campaign>(`/api/campaigns/${id}/toggle`, { method: "POST" }),
  runCampaignNow: (id: number) =>
    request<{ ok: boolean; stats: { sent: number; skipped_temp: number; failed_perm: number } }>(
      `/api/campaigns/${id}/run-now`,
      { method: "POST" }
    ),
  deleteCampaign: (id: number) => request<{ ok: boolean }>(`/api/campaigns/${id}`, { method: "DELETE" }),

  // Logs
  listLogs: (status?: string) =>
    request<SendLog[]>(`/api/logs${status ? `?status=${encodeURIComponent(status)}` : ""}`),
  getLogStats: () => request<{ sent: number; skipped_temp: number; failed_perm: number }>("/api/logs/stats"),
};
