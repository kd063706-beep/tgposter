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
  const [visited, setVisited] = useState<Record<Tab, boolean>>({
    posts: true,
    campaigns: false,
    chats: false,
    accounts: false,
    logs: false,
  });

  const switchTab = (next: Tab) => {
    if (next === tab) return;
    setTab(next);
    if (!visited[next]) {
      setVisited((prev) => ({ ...prev, [next]: true }));
    }
    window.scrollTo({ top: 0, behavior: "auto" });
  };

  return (
    <div className="app-shell">
      {visited.posts && (
        <div className={tab === "posts" ? "page-transition" : "tab-panel-hidden"}>
          <PostsPage />
        </div>
      )}
      {visited.campaigns && (
        <div className={tab === "campaigns" ? "page-transition" : "tab-panel-hidden"}>
          <CampaignsPage />
        </div>
      )}
      {visited.chats && (
        <div className={tab === "chats" ? "page-transition" : "tab-panel-hidden"}>
          <ChatsPage />
        </div>
      )}
      {visited.accounts && (
        <div className={tab === "accounts" ? "page-transition" : "tab-panel-hidden"}>
          <AccountsPage />
        </div>
      )}
      {visited.logs && (
        <div className={tab === "logs" ? "page-transition" : "tab-panel-hidden"}>
          <LogsPage />
        </div>
      )}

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
