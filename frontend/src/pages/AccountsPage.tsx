import React, { useEffect, useState } from "react";
import { RefreshCw, Trash2, Bot, User, Power, FolderSync } from "lucide-react";
import { api } from "../api/client";
import type { Account } from "../types";

export const AccountsPage: React.FC = () => {
  const [accounts, setAccounts] = useState<Account[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // Bot form
  const [botToken, setBotToken] = useState("");
  const [botLabel, setBotLabel] = useState("");

  // Userbot 3-step login
  const [step, setStep] = useState<"phone" | "code" | "password">("phone");
  const [phone, setPhone] = useState("");
  const [loginToken, setLoginToken] = useState("");
  const [code, setCode] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);

  const load = async () => {
    try {
      setError(null);
      setAccounts(await api.listAccounts());
    } catch (e) {
      setError((e as Error).message);
    }
  };

  useEffect(() => {
    void load();
  }, []);

  const handleAddBot = async () => {
    if (!botToken.trim()) return;
    try {
      setBusy(true);
      setError(null);
      await api.addBot(botToken.trim(), botLabel.trim() || undefined);
      setBotToken("");
      setBotLabel("");
      setNotice("Бот успешно подключён!");
      await load();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const handleStartUserbot = async () => {
    if (!phone.trim()) return;
    try {
      setBusy(true);
      setError(null);
      const res = await api.startUserbotLogin(phone.trim());
      setLoginToken(res.login_token);
      setStep("code");
      setNotice(res.message);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const handleVerifyCode = async () => {
    try {
      setBusy(true);
      setError(null);
      const res = await api.verifyUserbotCode(loginToken, code.trim());
      if (res.status === "password_required") {
        setStep("password");
        setNotice(res.message);
      } else {
        setStep("phone");
        setPhone("");
        setCode("");
        setNotice("Личный аккаунт подключён! Теперь нажмите «Синхронизировать чаты».");
        await load();
      }
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const handleVerifyPassword = async () => {
    try {
      setBusy(true);
      setError(null);
      await api.verifyUserbotPassword(loginToken, password);
      setStep("phone");
      setPhone("");
      setCode("");
      setPassword("");
      setNotice("Личный аккаунт подключён!");
      await load();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const handleSync = async (id: number) => {
    try {
      setBusy(true);
      setError(null);
      const res = await api.syncAccountChats(id);
      setNotice(`Синхронизировано чатов: ${res.synced} (новых: ${res.added}, обновлено: ${res.updated})`);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const handleSyncFolders = async (id: number) => {
    try {
      setBusy(true);
      setError(null);
      const res = await api.syncAccountFolders(id);
      setNotice(`Импортировано папок из Telegram: ${res.folders_imported} (чатов: ${res.chats_linked})`);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div>
      <div className="header">
        <h1>Аккаунты и боты</h1>
      </div>

      {error && <div className="error-banner">{error}</div>}
      {notice && (
        <div className="card" style={{ borderColor: "rgba(34,197,94,0.4)" }}>
          {notice}
        </div>
      )}

      <div className="card">
        <div className="card-title">Подключить личный аккаунт (Userbot / MTProto)</div>
        {step === "phone" && (
          <>
            <input
              className="input"
              placeholder="+79991234567"
              value={phone}
              onChange={(e) => setPhone(e.target.value)}
            />
            <button className="btn" disabled={busy} onClick={() => void handleStartUserbot()}>
              Отправить код в Telegram
            </button>
          </>
        )}
        {step === "code" && (
          <>
            <input
              className="input"
              placeholder="Код из Telegram (например 12345)"
              value={code}
              onChange={(e) => setCode(e.target.value)}
            />
            <div className="row">
              <button className="btn" disabled={busy} onClick={() => void handleVerifyCode()}>
                Подтвердить код
              </button>
              <button className="btn btn-sec" onClick={() => setStep("phone")}>
                Отмена
              </button>
            </div>
          </>
        )}
        {step === "password" && (
          <>
            <input
              type="password"
              className="input"
              placeholder="Облачный пароль 2FA"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
            <button className="btn" disabled={busy} onClick={() => void handleVerifyPassword()}>
              Войти с 2FA
            </button>
          </>
        )}
      </div>

      <div className="card">
        <div className="card-title">Подключить Telegram-бота (Bot API)</div>
        <input
          className="input"
          placeholder="Токен бота от @BotFather"
          value={botToken}
          onChange={(e) => setBotToken(e.target.value)}
        />
        <input
          className="input"
          placeholder="Название (необязательно)"
          value={botLabel}
          onChange={(e) => setBotLabel(e.target.value)}
        />
        <button className="btn" disabled={busy} onClick={() => void handleAddBot()}>
          Добавить бота
        </button>
      </div>

      <div className="card-title" style={{ margin: "12px 0 8px" }}>
        Подключённые отправители ({accounts.length})
      </div>
      {accounts.map((a) => (
        <div key={a.id} className="card">
          <div className="row-between">
            <div className="row">
              {a.account_type === "bot" ? <Bot size={16} /> : <User size={16} />}
              <b>{a.label}</b>
            </div>
            <span className={`badge ${a.is_active ? "badge-ok" : "badge-warn"}`}>
              {a.is_active ? "Активен" : "Выключен"}
            </span>
          </div>
          <div className="muted" style={{ margin: "6px 0 10px" }}>
            {a.account_type === "userbot" ? "Userbot" : "Bot API"}
            {a.username ? ` • @${a.username}` : ""}
            {a.phone ? ` • ${a.phone}` : ""}
          </div>
          <div className="row">
            {a.account_type === "userbot" && (
              <>
                <button className="btn btn-sm" disabled={busy} onClick={() => void handleSync(a.id)}>
                  <RefreshCw size={13} /> Чаты
                </button>
                <button className="btn btn-sec btn-sm" disabled={busy} onClick={() => void handleSyncFolders(a.id)}>
                  <FolderSync size={13} /> Папки из ТГ
                </button>
              </>
            )}
            <button
              className="btn btn-sec btn-sm"
              onClick={async () => {
                await api.toggleAccount(a.id);
                await load();
              }}
            >
              <Power size={13} /> {a.is_active ? "Выкл" : "Вкл"}
            </button>
            <button
              className="btn btn-danger btn-sm"
              onClick={async () => {
                await api.deleteAccount(a.id);
                await load();
              }}
            >
              <Trash2 size={13} />
            </button>
          </div>
        </div>
      ))}
    </div>
  );
};
