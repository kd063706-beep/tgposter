import React, { useEffect, useState } from "react";
import { FolderPlus, RotateCcw, Trash2, Plus } from "lucide-react";
import { api } from "../api/client";
import type { Account, Chat, ChatFolder } from "../types";

export const ChatsPage: React.FC = () => {
  const [chats, setChats] = useState<Chat[]>([]);
  const [folders, setFolders] = useState<ChatFolder[]>([]);
  const [accounts, setAccounts] = useState<Account[]>([]);
  const [error, setError] = useState<string | null>(null);

  // Manual chat add
  const [manualAccountId, setManualAccountId] = useState<number>(0);
  const [manualChatRef, setManualChatRef] = useState("");

  // Folder create
  const [folderName, setFolderName] = useState("");
  const [folderChatIds, setFolderChatIds] = useState<number[]>([]);

  const load = async () => {
    try {
      setError(null);
      const [ch, f, acc] = await Promise.all([api.listChats(), api.listFolders(), api.listAccounts()]);
      setChats(ch);
      setFolders(f);
      setAccounts(acc);
      if (acc.length > 0 && manualAccountId === 0) {
        setManualAccountId(acc[0].id);
      }
    } catch (e) {
      setError((e as Error).message);
    }
  };

  useEffect(() => {
    void load();
  }, []);

  const handleAddManualChat = async () => {
    if (!manualAccountId) {
      setError("Сначала подключите личный аккаунт или бота в разделе «Аккаунты» (внизу экрана).");
      return;
    }
    if (!manualChatRef.trim()) {
      setError("Введите @username или ID чата/канала.");
      return;
    }
    try {
      setError(null);
      await api.addChatManual(manualAccountId, manualChatRef.trim());
      setManualChatRef("");
      await load();
    } catch (e) {
      setError((e as Error).message);
    }
  };

  const handleCreateFolder = async () => {
    if (!folderName.trim()) return;
    try {
      setError(null);
      await api.createFolder(folderName.trim(), folderChatIds);
      setFolderName("");
      setFolderChatIds([]);
      await load();
    } catch (e) {
      setError((e as Error).message);
    }
  };

  const handleResetStatus = async (chatId: number) => {
    try {
      await api.resetChatStatus(chatId);
      await load();
    } catch (e) {
      setError((e as Error).message);
    }
  };

  const toggleFolderChat = (id: number) => {
    setFolderChatIds((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));
  };

  const accountMap = new Map(accounts.map((a) => [a.id, a]));

  return (
    <div>
      <div className="header">
        <h1>Чаты и папки</h1>
      </div>

      {error && <div className="error-banner">{error}</div>}

      <div className="card">
        <div className="card-title">Добавить чат / канал вручную (для бота или по @username)</div>
        <select
          className="select"
          value={manualAccountId}
          onChange={(e) => setManualAccountId(Number(e.target.value))}
          disabled={accounts.length === 0}
        >
          {accounts.length === 0 ? (
            <option value={0}>Нет подключённых аккаунтов/ботов — добавьте в «Аккаунты»</option>
          ) : (
            accounts.map((a) => (
              <option key={a.id} value={a.id}>
                [{a.account_type === "bot" ? "Бот" : "Аккаунт"}] {a.label}
              </option>
            ))
          )}
        </select>
        <div className="row">
          <input
            className="input"
            style={{ flex: 1, marginBottom: 0 }}
            placeholder="@channel_username или -1001234567890"
            value={manualChatRef}
            onChange={(e) => setManualChatRef(e.target.value)}
          />
          <button className="btn" onClick={() => void handleAddManualChat()}>
            <Plus size={14} /> Добавить
          </button>
        </div>
      </div>

      <div className="card">
        <div className="card-title">Папки чатов (пресеты)</div>
        <input
          className="input"
          placeholder="Название папки, напр. Рекламные чаты"
          value={folderName}
          onChange={(e) => setFolderName(e.target.value)}
        />
        {chats.length > 0 && (
          <div className="chip-list">
            {chats.map((ch) => (
              <button
                key={ch.id}
                type="button"
                className={`chip ${folderChatIds.includes(ch.id) ? "selected" : ""}`}
                onClick={() => toggleFolderChat(ch.id)}
              >
                {ch.title}
              </button>
            ))}
          </div>
        )}
        <button className="btn btn-sm" onClick={() => void handleCreateFolder()}>
          <FolderPlus size={14} /> Создать папку
        </button>

        {folders.length > 0 && (
          <div style={{ marginTop: 12 }}>
            {folders.map((f) => (
              <div key={f.id} className="row-between" style={{ padding: "6px 0", borderTop: "1px solid var(--border)" }}>
                <div>
                  <b>📁 {f.name}</b> <span className="muted">({f.chat_ids.length} чатов)</span>
                </div>
                <button
                  className="btn btn-danger btn-sm"
                  onClick={async () => {
                    await api.deleteFolder(f.id);
                    await load();
                  }}
                >
                  <Trash2 size={13} />
                </button>
              </div>
            ))}
          </div>
        )}
      </div>

      <div className="card-title" style={{ margin: "12px 0 8px" }}>
        Все чаты ({chats.length})
      </div>
      {chats.length === 0 ? (
        <div className="card muted">
          Чатов нет. Подключите Userbot в разделе «Аккаунты» и нажмите «Синхронизировать чаты», либо добавьте канал
          вручную выше.
        </div>
      ) : (
        chats.map((ch) => {
          const acc = accountMap.get(ch.account_id);
          return (
            <div key={ch.id} className="card">
              <div className="row-between">
                <div className="card-title" style={{ margin: 0 }}>
                  {ch.title}
                </div>
                <span
                  className={`badge ${
                    ch.status === "active" ? "badge-ok" : ch.status === "cooldown" ? "badge-warn" : "badge-err"
                  }`}
                >
                  {ch.status === "active"
                    ? "Активен"
                    : ch.status === "cooldown"
                    ? "Временная пауза"
                    : "Проблема"}
                </span>
              </div>
              <div className="muted" style={{ marginTop: 4 }}>
                {acc ? `${acc.label} • ` : ""}
                {ch.username ? `@${ch.username} • ` : ""}
                ID: {ch.tg_chat_id}
              </div>
              {ch.last_error && (
                <div className="muted" style={{ color: "#fca5a5", marginTop: 6 }}>
                  {ch.last_error}
                </div>
              )}
              <div className="row" style={{ marginTop: 8 }}>
                {ch.status !== "active" && (
                  <button className="btn btn-sec btn-sm" onClick={() => void handleResetStatus(ch.id)}>
                    <RotateCcw size={13} /> Сбросить статус
                  </button>
                )}
                <button
                  className="btn btn-danger btn-sm"
                  onClick={async () => {
                    await api.deleteChat(ch.id);
                    await load();
                  }}
                >
                  <Trash2 size={13} />
                </button>
              </div>
            </div>
          );
        })
      )}
    </div>
  );
};
