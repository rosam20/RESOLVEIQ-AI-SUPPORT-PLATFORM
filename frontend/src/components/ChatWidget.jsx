import { useEffect, useRef, useState } from "react";
import { Send } from "lucide-react";
import { api, money } from "../api.js";
import Trace from "./Trace.jsx";

const SUGGESTIONS = [
  "My order 1023 arrived damaged, I want a refund",
  "Where is my order 1025?",
  "I changed my mind about order 1024, can I return it?",
  "My payment was deducted but subscription is still inactive",
  "What are the Plus membership benefits?",
  "Cancel order 1028",
  "Can I return innerwear?",
  "I want to talk to a human",
];

export default function ChatWidget({ initialId, onActivity }) {
  const [convId, setConvId] = useState(initialId);
  const [messages, setMessages] = useState([]);
  const [text, setText] = useState("");
  const [sending, setSending] = useState(false);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(Boolean(initialId));
  const bottomRef = useRef(null);

  useEffect(() => {
    if (!initialId) return;
    let cancelled = false;
    api
      .conversation(initialId)
      .then((c) => !cancelled && setMessages(c.messages || []))
      .catch((e) => !cancelled && setError(e.message))
      .finally(() => !cancelled && setLoading(false));
    return () => {
      cancelled = true;
    };
  }, [initialId]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages, sending]);

  const send = async (content) => {
    const clean = content.trim();
    if (!clean || sending) return;
    setError("");
    setSending(true);
    setText("");
    const tempId = `tmp-${Date.now()}`;
    setMessages((prev) => [...prev, { id: tempId, role: "user", content: clean, citations: [], trace: [] }]);
    try {
      let id = convId;
      if (!id) {
        id = (await api.createConversation()).id;
        setConvId(id);
      }
      const data = await api.sendMessage(id, clean);
      setMessages((prev) => [
        ...prev.filter((m) => m.id !== tempId),
        data.user_message,
        {
          ...data.assistant_message,
          refund: data.refund,
          ticket: data.ticket,
          approval: data.approval,
        },
      ]);
      onActivity(id);
    } catch (e) {
      setMessages((prev) => prev.filter((m) => m.id !== tempId));
      setText(clean);
      setError(e.message);
    } finally {
      setSending(false);
    }
  };

  const empty = !loading && messages.length === 0;

  return (
    <div className="chat-widget">
      <div className="messages" aria-live="polite">
        {loading && <p className="muted center">Loading conversation…</p>}
        {empty && (
          <div className="welcome">
            <p className="eyebrow">AGENTIC SUPPORT STUDIO</p>
            <h2>How can Aria help today?</h2>
            <p className="muted small" style={{ marginBottom: 16 }}>
              I can inspect your orders, search store & subscription policies via Hybrid RAG,
              submit refund requests using deterministic server rules, triage billing issues,
              and escalate to human support.
            </p>
            <div className="chips" style={{ justifyContent: "center" }}>
              {SUGGESTIONS.map((s) => (
                <button key={s} className="chip" onClick={() => send(s)}>
                  {s}
                </button>
              ))}
            </div>
          </div>
        )}

        {messages.map((m) => (
          <div key={m.id} className={`msg ${m.role}`}>
            <div className="bubble">{m.content}</div>
            {m.role === "assistant" && (
              <>
                {m.refund && (
                  <div className="inline-card">
                    Refund request #{m.refund.id} · {money(m.refund.amount)} ·{" "}
                    <strong>{m.refund.status_label}</strong>
                  </div>
                )}
                {m.ticket && (
                  <div className="inline-card">
                    Support ticket #{m.ticket.id} · {m.ticket.priority} priority ·{" "}
                    <strong>{m.ticket.status_label}</strong>
                  </div>
                )}
                {m.approval && (
                  <div className="warning-box" style={{ marginTop: 0 }}>
                    Human approval queued (#{m.approval.id}) · Action: <strong>{m.approval.action}</strong>
                  </div>
                )}
                {m.citations?.length > 0 && (
                  <div className="cites">
                    {m.citations.map((c, idx) => (
                      <span key={idx} className="cite" title="Policy citation">
                        {c.source} › {c.heading}
                      </span>
                    ))}
                  </div>
                )}
                <Trace steps={m.trace} />
              </>
            )}
          </div>
        ))}

        {sending && (
          <div className="msg assistant">
            <div className="bubble typing">
              <span />
              <span />
              <span />
            </div>
          </div>
        )}
        <div ref={bottomRef} />
      </div>

      {error && (
        <div className="error" style={{ margin: "0 14px 8px" }} role="alert">
          {error}
        </div>
      )}

      <form
        className="composer"
        onSubmit={(e) => {
          e.preventDefault();
          send(text);
        }}
      >
        <input
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder="Ask about an order, refund, subscription, or policy…"
          maxLength={2000}
          disabled={sending}
        />
        <button className="btn-primary" disabled={sending || !text.trim()}>
          <Send size={15} />
          <span>Send</span>
        </button>
      </form>
    </div>
  );
}
