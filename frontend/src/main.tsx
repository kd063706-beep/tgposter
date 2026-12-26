import React from "react";
import ReactDOM from "react-dom/client";
import App from "./App";
import "./index.css";

// Notify Telegram WebApp that the Mini App is ready and expand to full height
const tg = (window as unknown as { Telegram?: { WebApp?: { ready: () => void; expand: () => void } } }).Telegram?.WebApp;
if (tg) {
  tg.ready();
  tg.expand();
}

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>
);
