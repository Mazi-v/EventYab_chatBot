import React from "react";

// In production, requests must stay relative so they go through the Nginx
// reverse proxy at /api rather than directly to :5001.
export const API_BASE_URL = "/api/v1";
export const API_SECRET = process.env.REACT_APP_API_SECRET || "";

export const CHATBOT_STORAGE_EXPIRY_MS = 24 * 60 * 60 * 1000;
export const SESSION_ID_KEY = "chatbot-session-id";
export const USER_ROLE_KEY = "chatbot-user-role";
export const MAX_FEEDBACK_COMMENT = 300;

export const TOPICS = [
  {
    id: "tickets",
    label: "Attending or buying tickets",
    role: "buyer",
    greeting: "Great. What's your question?",
    icon: () => (
      <svg
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.6"
        strokeLinecap="round"
        strokeLinejoin="round"
      >
        <path d="M3 8a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2v2a2 2 0 0 0 0 4v2a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-2a2 2 0 0 0 0-4V8Z" />
        <path d="M14 6v12" strokeDasharray="2 2" />
      </svg>
    ),
  },
  {
    id: "organize",
    label: "Organizing an event",
    role: "organizer",
    greeting: "Happy to help with your event. What's your question?",
    icon: () => (
      <svg
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.6"
        strokeLinecap="round"
        strokeLinejoin="round"
      >
        <rect x="3.5" y="5" width="17" height="15" rx="2.5" />
        <path d="M3.5 10h17M8 3v4M16 3v4" />
      </svg>
    ),
  },
  {
    id: "other",
    label: "Something else",
    role: null,
    greeting: "Of course. What's your question?",
    icon: () => (
      <svg
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.6"
        strokeLinecap="round"
        strokeLinejoin="round"
      >
        <circle cx="12" cy="12" r="9" />
        <path d="M9.5 9.5a2.5 2.5 0 1 1 3.5 2.3c-.8.4-1 .9-1 1.7M12 17h.01" />
      </svg>
    ),
  },
];
