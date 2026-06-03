import {
  CHATBOT_STORAGE_EXPIRY_MS,
  SESSION_ID_KEY,
  USER_ROLE_KEY,
} from "./constants";

export function getOrCreateSessionId() {
  try {
    let sid = localStorage.getItem(SESSION_ID_KEY);
    if (!sid) {
      sid =
        typeof crypto !== "undefined" && crypto.randomUUID
          ? crypto.randomUUID()
          : String(Date.now()) + "-" + Math.random().toString(36).slice(2);
      localStorage.setItem(SESSION_ID_KEY, sid);
    }
    return sid;
  } catch {
    return null;
  }
}

export function getStoredState() {
  try {
    const savedAt = localStorage.getItem("chatbot-saved-at");
    if (!savedAt) return null;
    if (Date.now() - Number(savedAt) > CHATBOT_STORAGE_EXPIRY_MS) {
      [
        "chatbot-open",
        "chatbot-messages",
        "chatbot-saved-at",
        USER_ROLE_KEY,
      ].forEach((k) => localStorage.removeItem(k));
      return null;
    }
    const open = localStorage.getItem("chatbot-open");
    const messages = localStorage.getItem("chatbot-messages");
    const role = localStorage.getItem(USER_ROLE_KEY);
    return {
      open: open === "true",
      messages: messages ? JSON.parse(messages) : [],
      role: role === "buyer" || role === "organizer" ? role : null,
    };
  } catch {
    return null;
  }
}
