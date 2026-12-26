import React, { useEffect, useState } from "react";
import { RefreshCw } from "lucide-react";
import { api } from "../api/client";
import type { SendLog } from "../types";

export const LogsPage: React.FC = () => {
  const [logs, setLogs] = useState<SendLog[]>([]);
  const [stats, setStats] = useState({ sent: 0, skipped_temp: 0, failed_perm: 0 });
  const [filter, setFilter] = useState<string>("");
  const [error, setError] = useState<string | null>(null);

  const load = async (statusFilter = filter) => {
    try {
      setError(null);
      const [l, s] = await Promise.all([api.listLogs(statusFilter || undefined), api.getLogStats()]);
      setLogs(l);
      setStats(s);
    } catch (e) {
      setError((e as Error).message);
    }
  };

  useEffect(() => {
    void load();
  }, [filter]);

  return (
    <div>
      <div className="header">
        <h1>Логи отправок</h1>
        <button className="btn btn-sec btn-sm" onClick={() => void load()}>
          <RefreshCw size={13} /> Обновить
        </button>
      </div>

      {error && <div className="error-banner">{error}</div>}

      <div className="card">
        <div className="row-between">
          <span className="badge badge-ok">Отправлено: {stats.sent}</span>
          <span className="badge badge-warn">Пропущено временно: {stats.skipped_temp}</span>
          <span className="badge badge-err">Проблемы: {stats.failed_perm}</span>
        </div>
      </div>

      <div className="chip-list">
        {[
          { key: "", label: "Все" },
          { key: "sent", label: "Отправлено" },
          { key: "skipped_temp", label: "Временный пропуск" },
          { key: "failed_perm", label: "Проблемные" },
        ].map((item) => (
          <button
            key={item.key}
            className={`chip ${filter === item.key ? "selected" : ""}`}
            onClick={() => setFilter(item.key)}
          >
            {item.label}
          </button>
        ))}
      </div>

      {logs.length === 0 ? (
        <div className="card muted">Записей пока нет.</div>
      ) : (
        logs.map((l) => (
          <div key={l.id} className="card">
            <div className="row-between">
              <b>{l.chat_title || `Chat #${l.chat_id}`}</b>
              <span
                className={`badge ${
                  l.status === "sent" ? "badge-ok" : l.status === "skipped_temp" ? "badge-warn" : "badge-err"
                }`}
              >
                {l.status === "sent" ? "Отправлено" : l.status === "skipped_temp" ? "Пропущен" : "Ошибка"}
              </span>
            </div>
            <div className="muted" style={{ marginTop: 4 }}>
              {new Date(
                l.created_at.endsWith("Z") || /[+-]\d{2}:\d{2}$/.test(l.created_at)
                  ? l.created_at
                  : `${l.created_at}Z`
              ).toLocaleString()}
              {l.post_id ? ` • Пост #${l.post_id}` : ""}
              {l.campaign_id ? ` • Кампания #${l.campaign_id}` : ""}
            </div>
            {l.error_message && (
              <div className="muted" style={{ color: "#fca5a5", marginTop: 6 }}>
                {l.error_message}
              </div>
            )}
          </div>
        ))
      )}
    </div>
  );
};
