import React, { useEffect, useState } from "react";
import {
  FolderPlus,
  RotateCcw,
  Trash2,
  Plus,
  ChevronDown,
  ChevronRight,
  FolderSync,
  Folder,
} from "lucide-react";
import { api } from "../api/client";
import type { Account, Chat, ChatFolder } from "../types";

export const ChatsPage: React.FC = () => {
  const [chats, setChats] = useState<Chat[]>([]);
  const [folders, setFolders] = useState<ChatFolder[]>([]);
  const [accounts, setAccounts] = useState<Account[]>([]);
  const [view, setView] = useState<"folders" | "all">("folders");
  const [expandedFolders, setExpandedFolders] = useState<Record<number, boolean>>({});
  const [search, setSearch] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [syncing, setSyncing] = useState(false);

  // Manual chat add
  const [showAddForm, setShowAddForm] = useState(false);
  const [manualAccountId, setManualAccountId] = useState<number>(0);
  const [manualChatRef, setManualChatRef] = useState("");

  // Folder create
  const [showFolderForm, setShowFolderForm] = useState(false);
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

  const userbots = accounts.filter((a) => a.account_type === "userbot");

  const handleImportTgFolders = async () => {
    if (userbots.length === 0) {
      setError("Сначала подключите личный аккаунт (Userbot) во вкладке «Аккаунты».");
      return;
    }
    try {
      setSyncing(true);
      setError(null);
      let totalFolders = 0;
      let totalChats = 0;
      for (const ub of userbots) {
        const res = await api.syncAccountFolders(ub.id);
        totalFolders += res.folders_imported;
        totalChats += res.chats_linked;
      }
      setNotice(`Импортировано папок из Telegram: ${totalFolders} (чатов внутри: ${totalChats})`);
      await load();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setSyncing(false);
    }
  };

  const handleAddManualChat = async () => {
    if (!manualAccountId) {
      setError("Сначала подключите личный аккаунт или бота в разделе «Аккаунты».");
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
      setNotice("Чат добавлен!");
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
      setShowFolderForm(false);
      setNotice("Папка создана!");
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

  const toggleExpand = (folderId: number) => {
    setExpandedFolders((prev) => ({ ...prev, [folderId]: !prev[folderId] }));
  };

  const chatMap = new Map(chats.map((c) => [c.id, c]));
  const accountMap = new Map(accounts.map((a) => [a.id, a]));
  const filteredChats = chats.filter(
    (c) =>
      !search.trim() ||
      c.title.toLowerCase().includes(search.toLowerCase()) ||
      (c.username || "").toLowerCase().includes(search.toLowerCase())
  );

  return (
    <div>
      <div className="header">
        <h1>Чаты и папки</h1>
        <div className="row" style={{ gap: 6 }}>
          <button className="btn btn-sec btn-sm" onClick={() => setShowAddForm((v) => !v)}>
            <Plus size={14} /> Чат
          </button>
          <button className="btn btn-sm" onClick={() => void handleImportTgFolders()} disabled={syncing}>
            <FolderSync size={14} /> {syncing ? "Импорт..." : "Папки из ТГ"}
          </button>
        </div>
      </div>

      {error && <div className="error-banner">{error}</div>}
      {notice && <div className="notice-banner">{notice}</div>}

      {showAddForm && (
        <div className="card">
          <div className="card-title">Добавить чат / канал вручную</div>
          <select
            className="select"
            value={manualAccountId}
            onChange={(e) => setManualAccountId(Number(e.target.value))}
            disabled={accounts.length === 0}
          >
            {accounts.length === 0 ? (
              <option value={0}>Нет подключённых аккаунтов/ботов</option>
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
              placeholder="@username или -1001234567890"
              value={manualChatRef}
              onChange={(e) => setManualChatRef(e.target.value)}
            />
            <button className="btn" onClick={() => void handleAddManualChat()}>
              Добавить
            </button>
          </div>
        </div>
      )}

      <div className="segmented">
        <button className={view === "folders" ? "active" : ""} onClick={() => setView("folders")}>
          По папкам ({folders.length})
        </button>
        <button className={view === "all" ? "active" : ""} onClick={() => setView("all")}>
          Все чаты ({chats.length})
        </button>
      </div>

      {view === "folders" ? (
        <>
          <div className="row-between" style={{ marginBottom: 10 }}>
            <span className="muted">Нажмите на папку, чтобы увидеть чаты внутри</span>
            <button className="btn btn-sec btn-sm" onClick={() => setShowFolderForm((v) => !v)}>
              <FolderPlus size={13} /> Новая папка
            </button>
          </div>

          {showFolderForm && (
            <div className="card">
              <div className="card-title">Создать свою папку</div>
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
                Сохранить папку
              </button>
            </div>
          )}

          {folders.length === 0 ? (
            <div className="card muted">
              Папок пока нет. Нажмите <b>«Папки из ТГ»</b> сверху — бот автоматически заберёт готовые папки и все чаты
              из вашего Telegram-аккаунта!
            </div>
          ) : (
            folders.map((f) => {
              const isOpen = !!expandedFolders[f.id];
              const folderChats = f.chat_ids.map((id) => chatMap.get(id)).filter((c): c is Chat => !!c);
              return (
                <div key={f.id} className="card-compact">
                  <div className="folder-header" onClick={() => toggleExpand(f.id)}>
                    <div className="row" style={{ gap: 8 }}>
                      {isOpen ? <ChevronDown size={16} /> : <ChevronRight size={16} />}
                      <Folder size={16} color="#60a5fa" />
                      <b style={{ fontSize: 14 }}>{f.name}</b>
                      <span className="badge badge-info">{folderChats.length}</span>
                    </div>
                    <button
                      className="btn btn-danger btn-icon"
                      title="Удалить папку"
                      onClick={async (e) => {
                        e.stopPropagation();
                        await api.deleteFolder(f.id);
                        await load();
                      }}
                    >
                      <Trash2 size={13} />
                    </button>
                  </div>

                  {isOpen && (
                    <div className="folder-chats">
                      {folderChats.length === 0 ? (
                        <div className="muted">В папке нет чатов</div>
                      ) : (
                        folderChats.map((ch) => (
                          <div key={ch.id} className="chat-mini-row">
                            <div className="row-nowrap" style={{ minWidth: 0, flex: 1 }}>
                              <span className={`status-dot ${ch.status}`} />
                              <span
                                style={{
                                  overflow: "hidden",
                                  textOverflow: "ellipsis",
                                  whiteSpace: "nowrap",
                                }}
                              >
                                {ch.title}
                              </span>
                            </div>
                            <div className="row" style={{ gap: 4, flexWrap: "nowrap" }}>
                              {ch.status !== "active" && (
                                <button
                                  className="btn btn-sec btn-icon"
                                  title="Сбросить ошибку"
                                  onClick={() => void handleResetStatus(ch.id)}
                                >
                                  <RotateCcw size={12} />
                                </button>
                              )}
                              <span className="muted" style={{ fontSize: 11 }}>
                                {ch.chat_type === "channel" ? "Канал" : "Чат"}
                              </span>
                            </div>
                          </div>
                        ))
                      )}
                    </div>
                  )}
                </div>
              );
            })
          )}
        </>
      ) : (
        <>
          <input
            className="input"
            placeholder="Поиск по названию или @username..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
          {filteredChats.length === 0 ? (
            <div className="card muted">Чатов не найдено.</div>
          ) : (
            filteredChats.map((ch) => {
              const acc = accountMap.get(ch.account_id);
              return (
                <div key={ch.id} className="card-compact">
                  <div className="row-between">
                    <div className="row-nowrap" style={{ minWidth: 0, flex: 1 }}>
                      <span className={`status-dot ${ch.status}`} />
                      <div style={{ minWidth: 0 }}>
                        <div
                          style={{
                            fontWeight: 600,
                            fontSize: 13.5,
                            overflow: "hidden",
                            textOverflow: "ellipsis",
                            whiteSpace: "nowrap",
                          }}
                        >
                          {ch.title}
                        </div>
                        <div className="muted" style={{ fontSize: 11.5 }}>
                          {acc ? `${acc.label} • ` : ""}
                          {ch.username ? `@${ch.username}` : `ID ${ch.tg_chat_id}`}
                        </div>
                      </div>
                    </div>

                    <div className="row" style={{ gap: 5, flexWrap: "nowrap" }}>
                      {ch.status !== "active" && (
                        <button
                          className="btn btn-sec btn-icon"
                          title="Сбросить статус"
                          onClick={() => void handleResetStatus(ch.id)}
                        >
                          <RotateCcw size={13} />
                        </button>
                      )}
                      <button
                        className="btn btn-danger btn-icon"
                        title="Удалить чат"
                        onClick={async () => {
                          await api.deleteChat(ch.id);
                          await load();
                        }}
                      >
                        <Trash2 size={13} />
                      </button>
                    </div>
                  </div>
                  {ch.last_error && (
                    <div className="muted" style={{ color: "#fda4af", marginTop: 5, fontSize: 11.5 }}>
                      {ch.last_error}
                    </div>
                  )}
                </div>
              );
            })
          )}
        </>
      )}
    </div>
  );
};
