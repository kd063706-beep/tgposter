import React, { useEffect, useState } from "react";
import { Play, Pause, Plus, Trash2, Edit3, Send, ShieldAlert } from "lucide-react";
import { api } from "../api/client";
import type { Campaign, Chat, ChatFolder, Post } from "../types";

export const CampaignsPage: React.FC = () => {
  const [campaigns, setCampaigns] = useState<Campaign[]>([]);
  const [posts, setPosts] = useState<Post[]>([]);
  const [chats, setChats] = useState<Chat[]>([]);
  const [folders, setFolders] = useState<ChatFolder[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [editing, setEditing] = useState<Campaign | null>(null);
  const [creating, setCreating] = useState(false);

  const [name, setName] = useState("");
  const [intervalMinutes, setIntervalMinutes] = useState(90);
  const [jitterMinutes, setJitterMinutes] = useState(20);
  const [delayMin, setDelayMin] = useState(30);
  const [delayMax, setDelayMax] = useState(75);
  const [rotationMode, setRotationMode] = useState<"round_robin" | "random" | "all">("round_robin");
  const [addPromoFooter, setAddPromoFooter] = useState(false);
  const [selectedPosts, setSelectedPosts] = useState<number[]>([]);
  const [selectedFolders, setSelectedFolders] = useState<number[]>([]);
  const [selectedChats, setSelectedChats] = useState<number[]>([]);
  const [saving, setSaving] = useState(false);

  const load = async () => {
    try {
      setLoading(true);
      setError(null);
      const [c, p, ch, f] = await Promise.all([
        api.listCampaigns(),
        api.listPosts(),
        api.listChats(),
        api.listFolders(),
      ]);
      setCampaigns(c);
      setPosts(p);
      setChats(ch);
      setFolders(f);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void load();
  }, []);

  const toggleId = (list: number[], id: number, setter: (v: number[]) => void) => {
    setter(list.includes(id) ? list.filter((x) => x !== id) : [...list, id]);
  };

  const openCreate = () => {
    setEditing(null);
    setCreating(true);
    setName("Новая рассылка");
    setIntervalMinutes(90);
    setJitterMinutes(20);
    setDelayMin(30);
    setDelayMax(75);
    setRotationMode("round_robin");
    setAddPromoFooter(false);
    setSelectedPosts([]);
    setSelectedFolders([]);
    setSelectedChats([]);
  };

  const openEdit = (c: Campaign) => {
    setCreating(false);
    setEditing(c);
    setName(c.name);
    setIntervalMinutes(c.interval_minutes);
    setJitterMinutes(c.jitter_minutes);
    setDelayMin(c.delay_min_sec);
    setDelayMax(c.delay_max_sec);
    setRotationMode(c.rotation_mode);
    setAddPromoFooter(c.add_promo_footer ?? true);
    setSelectedPosts(c.post_ids);
    setSelectedFolders(c.folder_ids);
    setSelectedChats(c.chat_ids);
  };

  const handleSave = async () => {
    try {
      setSaving(true);
      setError(null);
      const payload = {
        name,
        interval_minutes: Number(intervalMinutes),
        jitter_minutes: Number(jitterMinutes),
        delay_min_sec: Number(delayMin),
        delay_max_sec: Number(delayMax),
        rotation_mode: rotationMode,
        add_promo_footer: addPromoFooter,
        post_ids: selectedPosts,
        folder_ids: selectedFolders,
        chat_ids: selectedChats,
      };
      if (creating) {
        await api.createCampaign({ ...payload, is_active: true });
      } else if (editing) {
        await api.updateCampaign(editing.id, payload);
      }
      setCreating(false);
      setEditing(null);
      await load();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setSaving(false);
    }
  };

  const handleToggle = async (id: number) => {
    try {
      await api.toggleCampaign(id);
      await load();
    } catch (e) {
      setError((e as Error).message);
    }
  };

  const handleRunNow = async (id: number) => {
    try {
      setNotice("Запуск рассылки...");
      setError(null);
      const res = await api.runCampaignNow(id);
      setNotice(
        `Цикл завершён: отправлено ${res.stats.sent}, пропущено временно ${res.stats.skipped_temp}, проблемных ${res.stats.failed_perm}`
      );
      await load();
    } catch (e) {
      setNotice(null);
      setError((e as Error).message);
    }
  };

  const handleDelete = async (id: number) => {
    try {
      await api.deleteCampaign(id);
      await load();
    } catch (e) {
      setError((e as Error).message);
    }
  };

  if (creating || editing) {
    return (
      <div>
        <div className="header">
          <h1>{creating ? "Новая кампания" : `Редактировать: ${editing?.name}`}</h1>
          <button
            className="btn btn-sec btn-sm"
            onClick={() => {
              setCreating(false);
              setEditing(null);
            }}
          >
            Назад
          </button>
        </div>

        {error && <div className="error-banner">{error}</div>}

        <div className="card">
          <label className="label">Название кампании</label>
          <input className="input" value={name} onChange={(e) => setName(e.target.value)} />

          <div className="grid-2">
            <div>
              <label className="label">Интервал (минут)</label>
              <input
                type="number"
                min={1}
                className="input"
                value={intervalMinutes}
                onChange={(e) => setIntervalMinutes(Number(e.target.value))}
              />
            </div>
            <div>
              <label className="label">Разброс ± (минут)</label>
              <input
                type="number"
                min={0}
                className="input"
                value={jitterMinutes}
                onChange={(e) => setJitterMinutes(Number(e.target.value))}
              />
            </div>
          </div>

          <div className="grid-2">
            <div>
              <label className="label">Пауза между чатами от (сек)</label>
              <input
                type="number"
                min={0}
                className="input"
                value={delayMin}
                onChange={(e) => setDelayMin(Number(e.target.value))}
              />
            </div>
            <div>
              <label className="label">Пауза между чатами до (сек)</label>
              <input
                type="number"
                min={0}
                className="input"
                value={delayMax}
                onChange={(e) => setDelayMax(Number(e.target.value))}
              />
            </div>
          </div>

          <label className="label">Режим отправки нескольких постов</label>
          <select
            className="select"
            value={rotationMode}
            onChange={(e) => setRotationMode(e.target.value as "round_robin" | "random" | "all")}
          >
            <option value="round_robin">По очереди (round-robin)</option>
            <option value="random">Случайный пост за цикл</option>
            <option value="all">Все выбранные посты подряд</option>
          </select>

          <label className="row" style={{ marginBottom: 12, cursor: "pointer", userSelect: "none" }}>
            <input
              type="checkbox"
              checked={addPromoFooter}
              onChange={(e) => setAddPromoFooter(e.target.checked)}
              style={{ width: 16, height: 16 }}
            />
            <span style={{ fontSize: 13.5 }}>Добавлять рекламную подпись (@бота) в конец поста</span>
          </label>

          {(rotationMode === "all" || intervalMinutes < 60 || delayMin < 20) && (
            <div className="error-banner" style={{ marginBottom: 12 }}>
              <b>⚠️ Риск спам-блока Telegram!</b>
              <ul style={{ margin: "6px 0 0 16px", padding: 0, lineHeight: 1.45 }}>
                {rotationMode === "all" && (
                  <li>Режим «Все подряд» шлёт несколько постов подряд в один чат — лучше выберите «По очереди».</li>
                )}
                {intervalMinutes < 60 && (
                  <li>Интервал меньше 60 мин слишком частый — рекомендуется 90–180 мин (±20 мин).</li>
                )}
                {delayMin < 20 && (
                  <li>Пауза между чатами меньше 20 сек опасна — рекомендуется 30–90 сек.</li>
                )}
              </ul>
            </div>
          )}

          <label className="label">Посты ({selectedPosts.length})</label>
          <div className="chip-list">
            {posts.map((p) => (
              <button
                key={p.id}
                type="button"
                className={`chip ${selectedPosts.includes(p.id) ? "selected" : ""}`}
                onClick={() => toggleId(selectedPosts, p.id, setSelectedPosts)}
              >
                #{p.id} {p.title}
              </button>
            ))}
            {posts.length === 0 && <span className="muted">Сначала создайте или перешлите пост</span>}
          </div>

          <label className="label">Папки чатов ({selectedFolders.length})</label>
          <div className="chip-list">
            {folders.map((f) => (
              <button
                key={f.id}
                type="button"
                className={`chip ${selectedFolders.includes(f.id) ? "selected" : ""}`}
                onClick={() => toggleId(selectedFolders, f.id, setSelectedFolders)}
              >
                📁 {f.name} ({f.chat_ids.length})
              </button>
            ))}
            {folders.length === 0 && <span className="muted">Папок пока нет</span>}
          </div>

          <label className="label">Отдельные чаты ({selectedChats.length})</label>
          <div className="chip-list">
            {chats.map((ch) => (
              <button
                key={ch.id}
                type="button"
                className={`chip ${selectedChats.includes(ch.id) ? "selected" : ""}`}
                onClick={() => toggleId(selectedChats, ch.id, setSelectedChats)}
              >
                {ch.title}
              </button>
            ))}
            {chats.length === 0 && <span className="muted">Синхронизируйте чаты в разделе «Аккаунты»</span>}
          </div>

          <button className="btn" onClick={handleSave} disabled={saving}>
            {saving ? "Сохранение..." : "Сохранить кампанию"}
          </button>
        </div>
      </div>
    );
  }

  const rotationLabel: Record<string, string> = {
    round_robin: "По очереди",
    random: "Случайный",
    all: "Все подряд",
  };

  return (
    <div>
      <div className="header">
        <h1>Кампании автопостинга</h1>
        <button className="btn btn-sm" onClick={openCreate}>
          <Plus size={15} /> Создать
        </button>
      </div>

      {error && <div className="error-banner">{error}</div>}
      {notice && (
        <div className="notice-banner">
          {notice}
        </div>
      )}

      <div
        className="card"
        style={{
          borderColor: "rgba(245, 158, 11, 0.38)",
          background: "linear-gradient(135deg, rgba(245,158,11,0.10), rgba(244,63,94,0.06))",
        }}
      >
        <div className="row" style={{ marginBottom: 6, color: "#fcd34d", fontWeight: 700, fontSize: 13.5 }}>
          <ShieldAlert size={16} /> Строгие правила защиты от спам-блока Telegram
        </div>
        <ul className="muted" style={{ margin: 0, paddingLeft: 18, lineHeight: 1.5, color: "var(--text)" }}>
          <li>
            <b>Только 1 пост за цикл:</b> выбирайте режим <b>«По очереди»</b> или <b>«Случайный»</b> — не ставьте «Все
            подряд» в чужих чатах.
          </li>
          <li>
            <b>Интервал:</b> строго <b>90–180 мин</b> со случайным разбросом <b>±15–30 мин</b>.
          </li>
          <li>
            <b>Пауза между чатами:</b> не меньше <b>30–90 сек</b> (5–15 сек быстро триггерят антиспам).
          </li>
          <li>
            <b>Ссылки и @username:</b> в строгих барахолках выключайте галочку рекламной подписи — модераторы часто
            банят за упоминания.
          </li>
          <li>
            <b>Аккаунт:</b> для массовых рассылок используйте отдельный рабочий аккаунт (желательно с Telegram Premium).
          </li>
          <li>
            <b>Если прилетел блок (UserBannedInChannelError):</b> сразу ставьте кампанию на паузу и проверяйте сроки в{" "}
            <b>@SpamBot</b>.
          </li>
        </ul>
      </div>

      {loading ? (
        <div className="muted">Загрузка кампаний...</div>
      ) : campaigns.length === 0 ? (
        <div className="card muted">Кампаний пока нет. Нажмите «Создать», чтобы запустить автопостинг.</div>
      ) : (
        campaigns.map((c) => (
          <div key={c.id} className="card">
            <div className="row-between">
              <div className="card-title">{c.name}</div>
              <span className={`badge ${c.is_active ? "badge-ok" : "badge-warn"}`}>
                {c.is_active ? "Активна" : "На паузе"}
              </span>
            </div>

            <div className="muted" style={{ marginBottom: 8 }}>
              Каждые {c.interval_minutes} мин (±{c.jitter_minutes}) • Пауза {c.delay_min_sec}–{c.delay_max_sec} сек •{" "}
              {rotationLabel[c.rotation_mode] || c.rotation_mode}
            </div>
            <div className="muted" style={{ marginBottom: 10 }}>
              Постов: {c.post_ids.length} • Папок: {c.folder_ids.length} • Чатов: {c.chat_ids.length}
              {c.next_run_at && c.is_active
                ? ` • След. запуск: ${new Date(
                    c.next_run_at.endsWith("Z") || /[+-]\d{2}:\d{2}$/.test(c.next_run_at)
                      ? c.next_run_at
                      : `${c.next_run_at}Z`
                  ).toLocaleTimeString()}`
                : ""}
            </div>

            <div className="row">
              <button className="btn btn-sm" onClick={() => void handleToggle(c.id)}>
                {c.is_active ? (
                  <>
                    <Pause size={13} /> Пауза
                  </>
                ) : (
                  <>
                    <Play size={13} /> Запустить
                  </>
                )}
              </button>
              <button className="btn btn-sec btn-sm" onClick={() => void handleRunNow(c.id)}>
                <Send size={13} /> Сейчас
              </button>
              <button className="btn btn-sec btn-sm" onClick={() => openEdit(c)}>
                <Edit3 size={13} />
              </button>
              <button className="btn btn-danger btn-sm" onClick={() => void handleDelete(c.id)}>
                <Trash2 size={13} />
              </button>
            </div>
          </div>
        ))
      )}
    </div>
  );
};
