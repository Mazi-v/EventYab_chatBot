import { API_BASE_URL, API_SECRET } from "./constants";

function apiFetch(path, options = {}) {
  const headers = { "Content-Type": "application/json", ...options.headers };
  if (API_SECRET) headers["X-Api-Secret"] = API_SECRET;
  return fetch(`${API_BASE_URL}${path}`, { ...options, headers });
}

export async function sendChatMessage(text, role, sessionId) {
  const controller = new AbortController();
  const timeoutId = setTimeout(() => controller.abort(), 38000);
  try {
    const response = await apiFetch("/chat", {
      method: "POST",
      body: JSON.stringify({
        message: text,
        session_id: sessionId,
        ...(role ? { role } : {}),
      }),
      signal: controller.signal,
    });
    const data = await response.json().catch(() => ({}));
    return { response, data };
  } finally {
    clearTimeout(timeoutId);
  }
}

export async function sendFeedbackRequest(turnId, vote, comment, sessionId) {
  return apiFetch("/feedback", {
    method: "POST",
    body: JSON.stringify({
      turn_token: turnId,
      vote,
      comment: comment || null,
      session_id: sessionId,
    }),
  });
}
