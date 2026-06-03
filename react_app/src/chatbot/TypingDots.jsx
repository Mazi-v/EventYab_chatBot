import React from "react";

export function TypingDots() {
  return (
    <div className="ev-msg ev-msg-bot">
      <div className="ev-avatar">
        <svg viewBox="0 0 24 24" fill="none">
          <path
            d="M5 7.5C5 6.12 6.12 5 7.5 5h9C17.88 5 19 6.12 19 7.5v6c0 1.38-1.12 2.5-2.5 2.5H10l-3.6 3a.5.5 0 0 1-.82-.39V7.5Z"
            fill="currentColor"
          />
        </svg>
      </div>
      <div className="ev-bubble ev-bubble-bot ev-typing">
        <i />
        <i />
        <i />
      </div>
    </div>
  );
}
