import React, { useState } from "react";
import { FileText, Repeat, MessageSquare, Users, ScrollText } from "lucide-react";
import { PostsPage } from "./pages/PostsPage";
import { CampaignsPage } from "./pages/CampaignsPage";
import { ChatsPage } from "./pages/ChatsPage";
import { AccountsPage } from "./pages/AccountsPage";
import { LogsPage } from "./pages/LogsPage";

type Tab = "posts" | "campaigns" | "chats" | "accounts" | "logs";

export default function App() {
  const [tab, setTab] = useState<Tab>("posts");

  return (
    <div className="app-shell">
      {tab === "posts" && <PostsPage />}
      {tab === "campaigns" && <CampaignsPage />}
      {tab === "chats" && <ChatsPage />}
      {tab === "accounts" && <AccountsPage />}
      {tab === "logs" && <LogsPage />}

      <nav className="bottom-nav">
        <button className={`nav-item ${tab === "posts" ? "active" : ""}`} onClick={() => setTab("posts")}>
          <FileText size={20} />
          Посты
        </button>
        <button className={`nav-item ${tab === "campaigns" ? "active" : ""}`} onClick={() => setTab("campaigns")}>
          <Repeat size={20} />
          Кампании
        </button>
        <button className={`nav-item ${tab === "chats" ? "active" : ""}`} onClick={() => setTab("chats")}>
          <MessageSquare size={20} />
          Чаты
        </button>
        <button className={`nav-item ${tab === "accounts" ? "active" : ""}`} onClick={() => setTab("accounts")}>
          <Users size={20} />
          Аккаунты
        </button>
        <button className={`nav-item ${tab === "logs" ? "active" : ""}`} onClick={() => setTab("logs")}>
          <ScrollText size={20} />
          Логи
        </button>
      </nav>
    </div>
  );
}
