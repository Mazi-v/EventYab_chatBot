import React from "react";
import "./ChatBot.css";

import { useChatBot } from "./chatbot/useChatBot";
import { BotMessage } from "./chatbot/BotMessage";
import { TypingDots } from "./chatbot/TypingDots";
import { TopicChooser } from "./chatbot/TopicChooser";
import { Feedback } from "./chatbot/Feedback";

const ChatBot = () => {
  const {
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
  } = useChatBot();

  return (
    <>
      <button
        className="ev-launcher"
        data-open={isOpen ? "1" : "0"}
        onClick={() => setIsOpen((o) => !o)}
        aria-label={isOpen ? "Close chat" : "Open chat"}
      >
        <span className="ev-launcher-icon">
          {isOpen ? (
            <svg
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="2"
              strokeLinecap="round"
            >
              <path d="M6 6l12 12M18 6L6 18" />
            </svg>
          ) : (
            <svg viewBox="0 0 24 24" fill="none">
              <path
                d="M5 7.5C5 6.12 6.12 5 7.5 5h9C17.88 5 19 6.12 19 7.5v6c0 1.38-1.12 2.5-2.5 2.5H10l-3.6 3a.5.5 0 0 1-.82-.39V7.5Z"
                fill="currentColor"
              />
              <circle cx="9.5" cy="10.5" r="1" fill="#fff" />
              <circle cx="12.5" cy="10.5" r="1" fill="#fff" />
              <circle cx="15.5" cy="10.5" r="1" fill="#fff" />
            </svg>
          )}
        </span>
      </button>

      <div
        className="ev-panel"
        data-open={isOpen ? "1" : "0"}
        role="dialog"
        aria-label="EventYab chat"
      >
        <div className="ev-panel-bg" />

        <header className="ev-header">
          <div className="ev-header-l">
            <div className="ev-brand-mark">
              <svg viewBox="0 0 24 24" fill="none">
                <path
                  d="M5 7.5C5 6.12 6.12 5 7.5 5h9C17.88 5 19 6.12 19 7.5v6c0 1.38-1.12 2.5-2.5 2.5H10l-3.6 3a.5.5 0 0 1-.82-.39V7.5Z"
                  fill="currentColor"
                />
              </svg>
            </div>
            <div>
              <div className="ev-brand-name">EventYab</div>
            </div>
          </div>
          <div className="ev-header-r">
            {inConversation && (
              <button
                className="ev-iconbtn ev-restart"
                onClick={handleStartOver}
                title="Start over"
              >
                <svg
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="1.7"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                >
                  <path d="M3 12a9 9 0 1 0 3-6.7" />
                  <path d="M3 4v5h5" />
                </svg>
                <span>Start over</span>
              </button>
            )}
            <button
              className="ev-iconbtn"
              onClick={() => setIsOpen(false)}
              aria-label="Close"
            >
              <svg
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="1.8"
                strokeLinecap="round"
              >
                <path d="M6 6l12 12M18 6L6 18" />
              </svg>
            </button>
          </div>
        </header>

        <div className="ev-body">
          {!inConversation ? (
            <TopicChooser onPick={handlePickTopic} />
          ) : (
            <div className="ev-stream">
              {messages.map((msg) => (
                <div key={msg.id} className="ev-msg-group">
                  <div className={`ev-msg ev-msg-${msg.from}`}>
                    {msg.from === "bot" && (
                      <div className="ev-avatar">
                        <svg viewBox="0 0 24 24" fill="none">
                          <path
                            d="M5 7.5C5 6.12 6.12 5 7.5 5h9C17.88 5 19 6.12 19 7.5v6c0 1.38-1.12 2.5-2.5 2.5H10l-3.6 3a.5.5 0 0 1-.82-.39V7.5Z"
                            fill="currentColor"
                          />
                        </svg>
                      </div>
                    )}
                    <div className={`ev-bubble ev-bubble-${msg.from}`}>
                      {msg.from === "bot" && !msg.error ? (
                        <BotMessage text={msg.text} source={msg.source} />
                      ) : (
                        msg.text
                      )}
                    </div>
                  </div>
                  {msg.from === "bot" &&
                    !msg.error &&
                    msg.turn_token != null && (
                      <Feedback
                        msg={msg}
                        feedbackSubmitted={feedbackSubmitted}
                        onLike={handleLike}
                        onDislike={handleDislike}
                        onSubmitReason={handleSubmitReason}
                        commentOpenId={commentOpenTurnId}
                        commentText={commentText}
                        onCommentChange={setCommentText}
                      />
                    )}
                </div>
              ))}
              {isLoading && <TypingDots />}
              <div ref={messagesEndRef} />
            </div>
          )}
        </div>

        {inConversation && (
          <div className="ev-composer">
            <textarea
              ref={taRef}
              className="ev-input"
              rows={1}
              placeholder={
                isLoading
                  ? "Thinking…"
                  : userRole === "buyer"
                    ? "Ask about tickets, refunds, your order…"
                    : userRole === "organizer"
                      ? "Ask about your event, payouts, sales…"
                      : "Type your message…"
              }
              value={inputValue}
              onChange={handleInput}
              onKeyDown={handleKeyDown}
              maxLength={300}
              disabled={isLoading}
            />
            <button
              className="ev-send"
              onClick={handleSendMessage}
              disabled={isLoading || !inputValue.trim()}
              aria-label="Send message"
            >
              <svg
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="2"
                strokeLinecap="round"
                strokeLinejoin="round"
              >
                <path d="M5 12h14M13 6l6 6-6 6" />
              </svg>
            </button>
          </div>
        )}

        <footer className="ev-foot">
          <span className="ev-foot-note">
            Always verify financial details with{" "}
            <a href="mailto:Support@EventYab.com">support</a>.
          </span>
        </footer>
      </div>
    </>
  );
};

export default ChatBot;
