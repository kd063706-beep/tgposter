import React, { useEffect, useState } from "react";
import { Plus, Trash2, Edit3, Upload, Forward, Copy } from "lucide-react";
import { api } from "../api/client";
import type { Post } from "../types";

export const PostsPage: React.FC = () => {
  const [posts, setPosts] = useState<Post[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [editing, setEditing] = useState<Post | null>(null);
  const [creating, setCreating] = useState(false);

  const [title, setTitle] = useState("");
  const [text, setText] = useState("");
  const [parseMode, setParseMode] = useState<"HTML" | "plain">("HTML");
  const [publishMode, setPublishMode] = useState<"copy" | "forward">("copy");
  const [saving, setSaving] = useState(false);

  const load = async () => {
    try {
      setLoading(true);
      setError(null);
      setPosts(await api.listPosts());
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void load();
  }, []);

  const openCreate = () => {
    setEditing(null);
    setCreating(true);
    setTitle("Новый пост");
    setText("");
    setParseMode("HTML");
    setPublishMode("copy");
  };

  const openEdit = (p: Post) => {
    setCreating(false);
    setEditing(p);
    setTitle(p.title);
    setText(p.text);
    setParseMode(p.parse_mode);
    setPublishMode(p.publish_mode);
  };

  const closeEditor = () => {
    setCreating(false);
    setEditing(null);
  };

  const handleSave = async () => {
    try {
      setSaving(true);
      setError(null);
      if (creating) {
        const created = await api.createPost({ title, text, parse_mode: parseMode });
        setCreating(false);
        setEditing(created);
      } else if (editing) {
        const updated = await api.updatePost(editing.id, {
          title,
          text,
          parse_mode: parseMode,
          publish_mode: publishMode,
        });
        setEditing(updated);
      }
      await load();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setSaving(false);
    }
  };

  const handleUploadMedia = async (files: FileList | null) => {
    if (!files || !files.length || !editing) return;
    try {
      setSaving(true);
      setError(null);
      const updated = await api.uploadPostMedia(editing.id, files);
      setEditing(updated);
      setPublishMode(updated.publish_mode);
      await load();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setSaving(false);
    }
  };

  const handleDeleteMedia = async (mediaId: number) => {
    if (!editing) return;
    try {
      const updated = await api.deletePostMedia(editing.id, mediaId);
      setEditing(updated);
      await load();
    } catch (e) {
      setError((e as Error).message);
    }
  };

  const handleDeletePost = async (id: number) => {
    try {
      await api.deletePost(id);
      if (editing?.id === id) closeEditor();
      await load();
    } catch (e) {
      setError((e as Error).message);
    }
  };

  if (creating || editing) {
    return (
      <div>
        <div className="header">
          <h1>{creating ? "Создать пост" : `Редактировать пост #${editing?.id}`}</h1>
          <button className="btn btn-sec btn-sm" onClick={closeEditor}>
            Назад
          </button>
        </div>

        {error && <div className="error-banner">{error}</div>}

        <div className="card">
          <label className="label">Название поста (для списка)</label>
          <input className="input" value={title} onChange={(e) => setTitle(e.target.value)} />

          {editing?.can_forward && (
            <>
              <label className="label">Режим публикации</label>
              <div className="chip-list">
                <button
                  type="button"
                  className={`chip ${publishMode === "copy" ? "selected" : ""}`}
                  onClick={() => setPublishMode("copy")}
                >
                  Копировать как новый (можно редактировать)
                </button>
                <button
                  type="button"
                  className={`chip ${publishMode === "forward" ? "selected" : ""}`}
                  onClick={() => setPublishMode("forward")}
                >
                  Репост / Forward (оригинал)
                </button>
              </div>
            </>
          )}

          {publishMode === "forward" ? (
            <p className="muted">
              Пост будет пересылаться оригиналом с сохранением автора. Чтобы изменить текст или медиа, переключитесь на
              «Копировать как новый».
            </p>
          ) : (
            <>
              <label className="label">Форматирование</label>
              <select
                className="select"
                value={parseMode}
                onChange={(e) => setParseMode(e.target.value as "HTML" | "plain")}
              >
                <option value="HTML">HTML (&lt;b&gt;, &lt;i&gt;, &lt;a href="..."&gt;)</option>
                <option value="plain">Обычный текст</option>
              </select>

              <label className="label">Текст поста</label>
              <textarea
                className="textarea"
                value={text}
                onChange={(e) => setText(e.target.value)}
                placeholder="Введите текст поста..."
              />
            </>
          )}

          <button className="btn" onClick={handleSave} disabled={saving}>
            {saving ? "Сохранение..." : creating ? "Создать и перейти к медиа" : "Сохранить изменения"}
          </button>
        </div>

        {editing && publishMode === "copy" && (
          <div className="card">
            <div className="row-between" style={{ marginBottom: 8 }}>
              <div className="card-title" style={{ margin: 0 }}>
                Медиафайлы ({editing.media.length})
              </div>
              <label className="btn btn-sec btn-sm" style={{ cursor: "pointer" }}>
                <Upload size={14} /> Добавить фото/видео
                <input
                  type="file"
                  multiple
                  hidden
                  onChange={(e) => void handleUploadMedia(e.target.files)}
                />
              </label>
            </div>

            {editing.media.length === 0 ? (
              <div className="muted">Медиафайлов нет. Можно прикрепить фото, видео или альбом.</div>
            ) : (
              <div className="media-grid">
                {editing.media.map((m) => (
                  <div key={m.id} className="media-thumb">
                    {m.media_type === "photo" ? (
                      <img src={m.url} alt={m.file_name} />
                    ) : (
                      <span>
                        {m.media_type.toUpperCase()}
                        <br />
                        {m.file_name}
                      </span>
                    )}
                    <button
                      className="media-del"
                      title="Удалить медиа"
                      onClick={() => void handleDeleteMedia(m.id)}
                    >
                      ×
                    </button>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
      </div>
    );
  }

  return (
    <div>
      <div className="header">
        <h1>Посты</h1>
        <button className="btn btn-sm" onClick={openCreate}>
          <Plus size={15} /> Новый пост
        </button>
      </div>

      {error && <div className="error-banner">{error}</div>}

      <div className="card" style={{ marginBottom: 12 }}>
        <div className="muted">
          💡 Вы можете создать пост здесь или просто <b>переслать готовый пост в Telegram-бота</b> — он мгновенно
          появится в этом списке вместе с медиа и форматированием.
        </div>
      </div>

      {loading ? (
        <div className="muted">Загрузка постов...</div>
      ) : posts.length === 0 ? (
        <div className="card muted">Постов пока нет. Создайте пост или перешлите его в бота.</div>
      ) : (
        posts.map((p) => (
          <div key={p.id} className="card">
            <div className="row-between">
              <div className="card-title">{p.title}</div>
              <span className={`badge ${p.publish_mode === "forward" ? "badge-info" : "badge-ok"}`}>
                {p.publish_mode === "forward" ? (
                  <>
                    <Forward size={11} /> Forward
                  </>
                ) : (
                  <>
                    <Copy size={11} /> Копия
                  </>
                )}
              </span>
            </div>

            {p.text && (
              <div className="muted" style={{ margin: "6px 0", whiteSpace: "pre-wrap" }}>
                {p.text.slice(0, 180)}
                {p.text.length > 180 ? "..." : ""}
              </div>
            )}

            <div className="row-between" style={{ marginTop: 10 }}>
              <span className="muted">
                #{p.id} • Медиа: {p.media.length}
              </span>
              <div className="row">
                <button className="btn btn-sec btn-sm" onClick={() => openEdit(p)}>
                  <Edit3 size={13} /> Редактировать
                </button>
                <button className="btn btn-danger btn-sm" onClick={() => void handleDeletePost(p.id)}>
                  <Trash2 size={13} />
                </button>
              </div>
            </div>
          </div>
        ))
      )}
    </div>
  );
};
