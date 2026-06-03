import React from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";

export function MarkdownLink({ node: _node, href, children, ...props }) {
  const safe = href && /^(https?:|mailto:)/i.test(href) ? href : "#";
  return (
    <a {...props} href={safe} target="_blank" rel="noopener noreferrer">
      {children}
    </a>
  );
}

export function BotMessage({ text, source }) {
  const cls = source === "faq_direct" ? "ev-md ev-md-faq-direct" : "ev-md";
  return (
    <div className={cls}>
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        components={{ a: MarkdownLink }}
      >
        {text}
      </ReactMarkdown>
    </div>
  );
}
