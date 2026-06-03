import { useState, useRef, useEffect } from "react";
import { MAX_FEEDBACK_COMMENT, SESSION_ID_KEY, USER_ROLE_KEY } from "./constants";
import { getOrCreateSessionId, getStoredState } from "./storage";
import { sendChatMessage, sendFeedbackRequest } from "./api";

let _msgId = 0;
const nextId = () => ++_msgId;

export function useChatBot() {
  const stored = getStoredState();

  const [isOpen, setIsOpen] = useState(() => stored?.open ?? false);
  const [messages, setMessages] = useState(() => stored?.messages ?? []);
  const [userRole, setUserRole] = useState(() => stored?.role ?? null);
  const [inputValue, setInputValue] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [feedbackSubmitted, setFeedbackSubmitted] = useState({});
  const [commentOpenTurnId, setCommentOpenTurnId] = useState(null);
  const [commentText, setCommentText] = useState("");

  const messagesEndRef = useRef(null);
  const taRef = useRef(null);

  const inConversation = messages.length > 0;

  useEffect(() => {
    getOrCreateSessionId();
  }, []);

  useEffect(() => {
    try {
      localStorage.setItem("chatbot-open", isOpen.toString());
      localStorage.setItem("chatbot-saved-at", String(Date.now()));
    } catch {}
  }, [isOpen]);

  useEffect(() => {
    try {
      localStorage.setItem("chatbot-messages", JSON.stringify(messages.slice(-40)));
      localStorage.setItem("chatbot-saved-at", String(Date.now()));
      if (userRole) localStorage.setItem(USER_ROLE_KEY, userRole);
      else localStorage.removeItem(USER_ROLE_KEY);
    } catch {}
  }, [messages, userRole]);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, isLoading]);

  const handlePickTopic = (topic) => {
    setUserRole(topic.role);
    setMessages([
      { id: nextId(), from: "user", text: topic.label },
      { id: nextId(), from: "bot", text: topic.greeting, isGreeting: true },
    ]);
  };

  const handleSendMessage = async () => {
    const text = inputValue.trim();
    if (!text || isLoading) return;

    setMessages((prev) => [...prev, { id: nextId(), from: "user", text }]);
    setInputValue("");
    if (taRef.current) taRef.current.style.height = "auto";
    setIsLoading(true);

    try {
      const { response, data } = await sendChatMessage(
        text,
        userRole,
        getOrCreateSessionId(),
      );

      if (!response.ok) {
        const errorText =
          (response.status === 400 || response.status === 429) && data.error
            ? data.error
            : "Sorry, I'm having trouble connecting to the server. Please try again later.";
        setMessages((prev) => [
          ...prev,
          { id: nextId(), from: "bot", text: errorText, error: true },
        ]);
        return;
      }

      setMessages((prev) => [
        ...prev,
        {
          id: nextId(),
          from: "bot",
          text:
            data.answer ||
            "I'm sorry, I couldn't find an answer. For assistance, please contact Support@EventYab.com.",
          source: data.source,
          ...(data.turn_token != null ? { turn_token: data.turn_token } : {}),
        },
      ]);
    } catch (err) {
      const isTimeout = err?.name === "AbortError";
      setMessages((prev) => [
        ...prev,
        {
          id: nextId(),
          from: "bot",
          text: isTimeout
            ? "The request took too long. Please try again."
            : "Sorry, I'm having trouble connecting to the server. Please try again later.",
          error: true,
        },
      ]);
    } finally {
      setIsLoading(false);
    }
  };

  const handleKeyDown = (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSendMessage();
    }
  };

  const handleInput = (e) => {
    setInputValue(e.target.value);
    const ta = taRef.current;
    if (ta) {
      ta.style.height = "auto";
      ta.style.height = Math.min(120, ta.scrollHeight) + "px";
    }
  };

  const sendFeedback = async (turnId, vote, comment = null) => {
    try {
      const res = await sendFeedbackRequest(
        turnId,
        vote,
        comment,
        getOrCreateSessionId(),
      );
      if (res.ok) {
        setFeedbackSubmitted((prev) => ({ ...prev, [turnId]: true }));
        setCommentOpenTurnId((open) => (open === turnId ? null : open));
        setCommentText("");
      }
    } catch {}
  };

  const handleLike = (turnId) => {
    if (feedbackSubmitted[turnId]) return;
    setCommentOpenTurnId((open) => (open === turnId ? null : open));
    sendFeedback(turnId, "up", null);
  };

  const handleDislike = (turnId) => {
    if (feedbackSubmitted[turnId]) return;
    // Mark as pending so thumbs buttons are blocked and the comment box stays open.
    // The vote is sent immediately; handleSubmitReason will update it with the comment.
    setFeedbackSubmitted((prev) => ({ ...prev, [turnId]: "pending" }));
    setCommentOpenTurnId(turnId);
    setCommentText("");
    sendFeedbackRequest(turnId, "down", null, getOrCreateSessionId()).catch(() => {});
  };

  const handleSubmitReason = (turnId) => {
    sendFeedback(turnId, "down", commentText.slice(0, MAX_FEEDBACK_COMMENT) || null);
  };

  const handleStartOver = () => {
    setMessages([]);
    setUserRole(null);
    setFeedbackSubmitted({});
    setCommentOpenTurnId(null);
    setCommentText("");
    setInputValue("");
    try {
      localStorage.removeItem(SESSION_ID_KEY);
      localStorage.removeItem(USER_ROLE_KEY);
      getOrCreateSessionId();
    } catch {}
  };

  return {
    isOpen,
    setIsOpen,
    messages,
    userRole,
    inputValue,
    isLoading,
    feedbackSubmitted,
    commentOpenTurnId,
    commentText,
    setCommentText,
    inConversation,
    messagesEndRef,
    taRef,
    handlePickTopic,
    handleSendMessage,
    handleKeyDown,
    handleInput,
    handleLike,
    handleDislike,
    handleSubmitReason,
    handleStartOver,
  };
}
