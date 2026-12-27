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
  CheckSquare,
  Square,
  Edit3,
  FolderInput,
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

  // Folder create / edit (supports pulling chats from other folders!)
  const [showFolderForm, setShowFolderForm] = useState(false);
  const [editingFolderId, setEditingFolderId] = useState<number | null>(null);
  const [folderName, setFolderName] = useState("");
  const [folderChatIds, setFolderChatIds] = useState<number[]>([]);

  // Bulk selection mode
  const [selectMode, setSelectMode] = useState(false);
  const [selectedChatIds, setSelectedChatIds] = useState<number[]>([]);
  const [showMoveToFolder, setShowMoveToFolder] = useState(false);
  const [targetFolderId, setTargetFolderId] = useState<number>(0);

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
      if (f.length > 0 && targetFolderId === 0) {
        setTargetFolderId(f[0].id);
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

  const openNewFolder = (prefillChatIds: number[] = []) => {
    setEditingFolderId(null);
    setFolderName("");
    setFolderChatIds(prefillChatIds);
    setShowFolderForm(true);
    setView("folders");
  };

  const openEditFolder = (f: ChatFolder) => {
    setEditingFolderId(f.id);
    setFolderName(f.name);
    setFolderChatIds([...f.chat_ids]);
    setShowFolderForm(true);
  };

  const pullChatsFromFolder = (sourceFolder: ChatFolder) => {
    setFolderChatIds((prev) => Array.from(new Set([...prev, ...sourceFolder.chat_ids])));
  };

  const handleSaveFolder = async () => {
    if (!folderName.trim()) {
      setError("Введите название папки.");
      return;
    }
    try {
      setError(null);
      if (editingFolderId) {
        await api.updateFolder(editingFolderId, { name: folderName.trim(), chat_ids: folderChatIds });
        setNotice("Папка обновлена!");
      } else {
        await api.createFolder(folderName.trim(), folderChatIds);
        setNotice("Папка создана!");
      }
      setFolderName("");
      setFolderChatIds([]);
      setEditingFolderId(null);
      setShowFolderForm(false);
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

  const handleResetAllStatuses = async () => {
    try {
      setError(null);
      const res = await api.resetAllChatStatuses();
      setNotice(`Сброшен статус у чатов: ${res.reset}`);
      await load();
    } catch (e) {
      setError((e as Error).message);
    }
  };

  const toggleSelectChat = (id: number) => {
    setSelectedChatIds((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));
  };

  const handleBulkDelete = async () => {
    if (selectedChatIds.length === 0) return;
    try {
      setError(null);
      const res = await api.bulkDeleteChats(selectedChatIds);
      setNotice(`Удалено чатов: ${res.deleted}`);
      setSelectedChatIds([]);
      setSelectMode(false);
      await load();
    } catch (e) {
      setError((e as Error).message);
    }
  };

  const handleAddSelectedToFolder = async () => {
    if (selectedChatIds.length === 0) return;
    if (targetFolderId === -1) {
      // Create new folder pre-filled with selected chats
      const picked = [...selectedChatIds];
      setShowMoveToFolder(false);
      setSelectMode(false);
      setSelectedChatIds([]);
      openNewFolder(picked);
      return;
    }
    const target = folders.find((f) => f.id === targetFolderId);
    if (!target) return;
    try {
      setError(null);
      const merged = Array.from(new Set([...target.chat_ids, ...selectedChatIds]));
      await api.updateFolder(target.id, { chat_ids: merged });
      setNotice(`Добавлено ${selectedChatIds.length} чатов в папку «${target.name}»`);
      setShowMoveToFolder(false);
      setSelectMode(false);
      setSelectedChatIds([]);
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
  const problemCount = chats.filter((c) => c.status !== "active").length;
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

      {problemCount > 0 && (
        <div className="card" style={{ padding: 10, borderColor: "rgba(245,158,11,0.35)" }}>
          <div className="row-between">
            <span className="muted" style={{ color: "#fcd34d" }}>
              ⚠️ Чатов с ошибкой / паузой: <b>{problemCount}</b>
            </span>
            <button className="btn btn-sec btn-sm" onClick={() => void handleResetAllStatuses()}>
              <RotateCcw size={13} /> Сбросить все
            </button>
          </div>
        </div>
      )}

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
            <button
              className="btn btn-sec btn-sm"
              onClick={() => (showFolderForm ? setShowFolderForm(false) : openNewFolder())}
            >
              <FolderPlus size={13} /> {showFolderForm ? "Скрыть" : "Общая папка"}
            </button>
          </div>

          {showFolderForm && (
            <div className="card">
              <div className="card-title">
                {editingFolderId ? "Редактировать папку" : "Создать общую папку"}
              </div>
              <input
                className="input"
                placeholder="Название, напр. Общая рассылка"
                value={folderName}
                onChange={(e) => setFolderName(e.target.value)}
              />

              {folders.length > 0 && (
                <>
                  <label className="label">Быстро вытянуть все чаты из других папок:</label>
                  <div className="chip-list">
                    {folders
                      .filter((f) => f.id !== editingFolderId)
                      .map((f) => (
                        <button
                          key={f.id}
                          type="button"
                          className="chip"
                          onClick={() => pullChatsFromFolder(f)}
                        >
                          + 📁 {f.name} ({f.chat_ids.length})
                        </button>
                      ))}
                  </div>
                </>
              )}

              <label className="label">Чаты в этой папке ({folderChatIds.length}):</label>
              {chats.length > 0 ? (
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
              ) : (
                <div className="muted" style={{ marginBottom: 8 }}>
                  Сначала синхронизируйте чаты или папки.
                </div>
              )}

              <div className="row">
                <button className="btn btn-sm" onClick={() => void handleSaveFolder()}>
                  {editingFolderId ? "Сохранить изменения" : "Создать папку"}
                </button>
                <button className="btn btn-sec btn-sm" onClick={() => setShowFolderForm(false)}>
                  Отмена
                </button>
              </div>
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
                    <div className="row" style={{ gap: 5, flexWrap: "nowrap" }}>
                      <button
                        className="btn btn-sec btn-icon"
                        title="Редактировать папку"
                        onClick={(e) => {
                          e.stopPropagation();
                          openEditFolder(f);
                        }}
                      >
                        <Edit3 size={13} />
                      </button>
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
          <div className="row" style={{ marginBottom: 10 }}>
            <input
              className="input"
              style={{ flex: 1, marginBottom: 0 }}
              placeholder="Поиск по названию или @username..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
            <button
              className={`btn btn-sm ${selectMode ? "" : "btn-sec"}`}
              onClick={() => {
                setSelectMode((v) => !v);
                setSelectedChatIds([]);
                setShowMoveToFolder(false);
              }}
            >
              <CheckSquare size={14} /> {selectMode ? "Готово" : "Выбрать"}
            </button>
          </div>

          {selectMode && (
            <div className="card" style={{ padding: 10 }}>
              <div className="row-between" style={{ flexWrap: "wrap", gap: 6 }}>
                <div className="row" style={{ gap: 6 }}>
                  <button
                    className="btn btn-sec btn-sm"
                    onClick={() =>
                      setSelectedChatIds(
                        selectedChatIds.length === filteredChats.length ? [] : filteredChats.map((c) => c.id)
                      )
                    }
                  >
                    {selectedChatIds.length === filteredChats.length ? "Снять все" : "Выбрать все"}
                  </button>
                  <span className="muted">Выбрано: {selectedChatIds.length}</span>
                </div>
                <div className="row" style={{ gap: 6 }}>
                  <button
                    className="btn btn-sec btn-sm"
                    disabled={selectedChatIds.length === 0}
                    onClick={() => setShowMoveToFolder((v) => !v)}
                  >
                    <FolderInput size={13} /> В папку
                  </button>
                  <button
                    className="btn btn-danger btn-sm"
                    disabled={selectedChatIds.length === 0}
                    onClick={() => void handleBulkDelete()}
                  >
                    <Trash2 size={13} /> Удалить ({selectedChatIds.length})
                  </button>
                </div>
              </div>

              {showMoveToFolder && selectedChatIds.length > 0 && (
                <div className="row" style={{ marginTop: 10 }}>
                  <select
                    className="select"
                    style={{ flex: 1, marginBottom: 0 }}
                    value={targetFolderId}
                    onChange={(e) => setTargetFolderId(Number(e.target.value))}
                  >
                    {folders.map((f) => (
                      <option key={f.id} value={f.id}>
                        📁 {f.name} ({f.chat_ids.length})
                      </option>
                    ))}
                    <option value={-1}>+ Создать новую общую папку...</option>
                  </select>
                  <button className="btn btn-sm" onClick={() => void handleAddSelectedToFolder()}>
                    Добавить
                  </button>
                </div>
              )}
            </div>
          )}

          {filteredChats.length === 0 ? (
            <div className="card muted">Чатов не найдено.</div>
          ) : (
            filteredChats.map((ch) => {
              const acc = accountMap.get(ch.account_id);
              const isChecked = selectedChatIds.includes(ch.id);
              return (
                <div
                  key={ch.id}
                  className="card-compact"
                  style={{
                    cursor: selectMode ? "pointer" : "default",
                    borderColor: selectMode && isChecked ? "var(--btn)" : undefined,
                  }}
                  onClick={() => {
                    if (selectMode) toggleSelectChat(ch.id);
                  }}
                >
                  <div className="row-between">
                    <div className="row-nowrap" style={{ minWidth: 0, flex: 1 }}>
                      {selectMode ? (
                        isChecked ? (
                          <CheckSquare size={18} color="#3b82f6" />
                        ) : (
                          <Square size={18} color="#8b9bb4" />
                        )
                      ) : (
                        <span className={`status-dot ${ch.status}`} />
                      )}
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

                    {!selectMode && (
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
                    )}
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
