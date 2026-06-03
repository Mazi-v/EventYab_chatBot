import React from "react";
import { createRoot } from "react-dom/client";
import App from "./App";
import ChatBot from "./ChatBot";
import "./index.css";

// CRA demo: #root — full App with ChatBot
const rootElement = document.getElementById("root");
if (rootElement) {
  const root = createRoot(rootElement);
  root.render(
    <React.StrictMode>
      <App />
    </React.StrictMode>
  );
}

// Symfony / embedded pages: #chatbot-root — widget only (no duplicate #root)
const chatbotHost = document.getElementById("chatbot-root");
if (chatbotHost) {
  const root = createRoot(chatbotHost);
  root.render(
    <React.StrictMode>
      <ChatBot />
    </React.StrictMode>
  );
}
