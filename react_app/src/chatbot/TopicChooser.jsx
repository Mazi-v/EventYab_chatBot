import React from "react";
import { TOPICS } from "./constants";

export function TopicChooser({ onPick }) {
  return (
    <div className="ev-topics">
      <div className="ev-greet">
        <div className="ev-greet-eyebrow">EventYab assistant</div>
        <h2 className="ev-greet-title">Hi, how can I help you today?</h2>
        <p className="ev-greet-sub">
          Choose a topic below or type your question.
        </p>
      </div>
      <div className="ev-topic-list">
        {TOPICS.map((t, i) => (
          <button
            key={t.id}
            className="ev-topic"
            onClick={() => onPick(t)}
            style={{ animationDelay: `${80 + i * 60}ms` }}
          >
            <span className="ev-topic-icon">{t.icon()}</span>
            <span className="ev-topic-text">
              <span className="ev-topic-label">{t.label}</span>
              <span className="ev-topic-sub">{t.sub}</span>
            </span>
            <span className="ev-topic-arrow" aria-hidden="true">
              <svg
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="1.8"
                strokeLinecap="round"
                strokeLinejoin="round"
              >
                <path d="M9 6l6 6-6 6" />
              </svg>
            </span>
          </button>
        ))}
      </div>
      <div className="ev-disclaimer">
        <svg
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="1.6"
          strokeLinecap="round"
          strokeLinejoin="round"
        >
          <circle cx="12" cy="12" r="9" />
          <path d="M12 8v5M12 16h.01" />
        </svg>
        <div>
          Answers are AI-generated and may be wrong. For anything involving
          payments, refunds, or financial decisions, please double-check with
          our <a href="mailto:Support@EventYab.com">customer support team</a>{" "}
          before you act. EventYab is not liable for actions taken solely based
          on this assistant's responses.
        </div>
      </div>
    </div>
  );
}
