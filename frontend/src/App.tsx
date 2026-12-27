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

  const switchTab = (next: Tab) => {
    if (next === tab) return;
    setTab(next);
    window.scrollTo({ top: 0, behavior: "smooth" });
  };

  return (
    <div className="app-shell">
      <div key={tab} className="page-transition">
        {tab === "posts" && <PostsPage />}
        {tab === "campaigns" && <CampaignsPage />}
        {tab === "chats" && <ChatsPage />}
        {tab === "accounts" && <AccountsPage />}
        {tab === "logs" && <LogsPage />}
      </div>

      <nav className="bottom-nav">
        <button className={`nav-item ${tab === "posts" ? "active" : ""}`} onClick={() => switchTab("posts")}>
          <FileText size={20} />
          Посты
        </button>
        <button className={`nav-item ${tab === "campaigns" ? "active" : ""}`} onClick={() => switchTab("campaigns")}>
          <Repeat size={20} />
          Кампании
        </button>
        <button className={`nav-item ${tab === "chats" ? "active" : ""}`} onClick={() => switchTab("chats")}>
          <MessageSquare size={20} />
          Чаты
        </button>
        <button className={`nav-item ${tab === "accounts" ? "active" : ""}`} onClick={() => switchTab("accounts")}>
          <Users size={20} />
          Аккаунты
        </button>
        <button className={`nav-item ${tab === "logs" ? "active" : ""}`} onClick={() => switchTab("logs")}>
          <ScrollText size={20} />
          Логи
        </button>
      </nav>
    </div>
  );
}
