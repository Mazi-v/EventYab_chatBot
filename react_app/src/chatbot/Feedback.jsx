import React from "react";
import { MAX_FEEDBACK_COMMENT } from "./constants";

export function Feedback({
  msg,
  feedbackSubmitted,
  onLike,
  onDislike,
  onSubmitReason,
  commentOpenId,
  commentText,
  onCommentChange,
}) {
  const turnId = msg.turn_token;
  if (turnId == null) return null;

  if (feedbackSubmitted[turnId] === true) {
    return (
      <div className="ev-fb">
        <div className="ev-fb-row">
          <span className="ev-fb-thanks">
            Thanks — we'll use this to improve.
          </span>
        </div>
      </div>
    );
  }

  const isCommentOpen = commentOpenId === turnId;

  return (
    <div className="ev-fb">
      <div className="ev-fb-row">
        <button
          className="ev-fb-btn"
          onClick={() => onLike(turnId)}
          aria-label="Helpful"
          title="Helpful"
        >
          <svg
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.7"
            strokeLinecap="round"
            strokeLinejoin="round"
          >
            <path d="M7 11v9H4v-9h3Zm0 0 4-7c1.5 0 2.5 1 2.5 2.5V10h5.2c1 0 1.7.9 1.5 1.9l-1.6 7c-.2.9-1 1.6-2 1.6H7" />
          </svg>
        </button>
        <button
          className="ev-fb-btn"
          onClick={() => onDislike(turnId)}
          aria-label="Not helpful"
          title="Not helpful"
        >
          <svg
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.7"
            strokeLinecap="round"
            strokeLinejoin="round"
          >
            <path d="M17 13V4h3v9h-3Zm0 0-4 7c-1.5 0-2.5-1-2.5-2.5V14H5.3c-1 0-1.7-.9-1.5-1.9l1.6-7c.2-.9 1-1.6 2-1.6H17" />
          </svg>
        </button>
      </div>
      {isCommentOpen && (
        <div className="ev-fb-reason">
          <label className="ev-fb-label">What went wrong?</label>
          <div className="ev-fb-tags">
            {["Inaccurate", "Unhelpful", "Off-topic", "Unclear"].map((tag) => (
              <button
                type="button"
                key={tag}
                className="ev-fb-tag"
                onClick={() =>
                  onCommentChange(commentText ? commentText + " " + tag : tag)
                }
              >
                {tag}
              </button>
            ))}
          </div>
          <div className="ev-fb-input-row">
            <input
              className="ev-fb-input"
              placeholder="Tell us more (optional)"
              value={commentText}
              onChange={(e) =>
                onCommentChange(e.target.value.slice(0, MAX_FEEDBACK_COMMENT))
              }
              autoFocus
            />
            <button
              type="button"
              className="ev-fb-submit"
              onClick={() => onSubmitReason(turnId)}
            >
              Send
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
