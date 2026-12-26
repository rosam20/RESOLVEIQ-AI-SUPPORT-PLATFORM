import { useEffect, useState } from "react";
import { Activity, MessageSquare } from "lucide-react";
import { api, when } from "../api.js";
import StatusBadge from "../components/StatusBadge.jsx";
import Trace from "../components/Trace.jsx";

export default function AgentLogsPage() {
  const [tab, setTab] = useState("transcripts");
  const [conversations, setConversations] = useState(null);
  const [activeId, setActiveId] = useState(null);
  const [detail, setDetail] = useState(null);
  const [logs, setLogs] = useState(null);
  const [kindFilter, setKindFilter] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    if (tab === "transcripts") {
      api
        .adminConversations()
        .then((d) => setConversations(d || []))
        .catch((e) => setError(e.message));
    } else {
      api
        .agentLogs(kindFilter)
        .then((d) => setLogs(d || []))
        .catch((e) => setError(e.message));
    }
  }, [tab, kindFilter]);

  useEffect(() => {
    if (!activeId) return;
    setDetail(null);
    api
      .adminConversation(activeId)
      .then(setDetail)
      .catch((e) => setError(e.message));
  }, [activeId]);

  return (
    <div className="page">
      <div className="page-heading">
        <div>
          <p className="eyebrow">OBSERVABILITY & AUDIT TRAIL</p>
          <h1>Agent logs & transcripts</h1>
          <p className="muted small" style={{ marginTop: 4 }}>
            Inspect every reasoning step, tool call, argument payload, latency, and human approval.
          </p>
        </div>
      </div>

      <div className="tabs" style={{ marginBottom: 16 }}>
        <button className={`tab ${tab === "transcripts" ? "on" : ""}`} onClick={() => setTab("transcripts")}>
          <MessageSquare size={14} style={{ verticalAlign: "middle", marginRight: 6 }} />
          Conversation Transcripts
        </button>
        <button className={`tab ${tab === "events" ? "on" : ""}`} onClick={() => setTab("events")}>
          <Activity size={14} style={{ verticalAlign: "middle", marginRight: 6 }} />
          Audit Event Stream
        </button>
      </div>

      {error && <div className="error">{error}</div>}

      {tab === "transcripts" ? (
        <div className="split">
          <div className="split-list">
            {!conversations && !error && <p className="muted">Loading…</p>}
            {conversations?.length === 0 && <div className="panel empty">No conversations yet.</div>}
            {conversations?.map((c) => (
              <button
                key={c.id}
                className={`split-btn ${c.id === activeId ? "on" : ""}`}
                onClick={() => setActiveId(c.id)}
              >
                <div className="xs muted">
                  <strong>{c.customer}</strong> · {when(c.updated_at)}
                </div>
                <div className="clip">{c.title || "(untitled)"}</div>
                <div className="xs muted">
                  {c.message_count} messages · {c.tool_calls} tool calls
                </div>
              </button>
            ))}
          </div>

          <section className="panel" style={{ minHeight: 360 }}>
            {!activeId && (
              <p className="empty">
                Select a conversation on the left to inspect every tool invocation and result.
              </p>
            )}
            {activeId && !detail && <p className="muted">Loading transcript…</p>}
            {detail && (
              <>
                <h2 style={{ marginBottom: 14 }}>
                  {detail.customer}: {detail.title || "Conversation"}
                </h2>
                <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
                  {detail.messages.map((m) => (
                    <div key={m.id} className={`msg ${m.role}`} style={{ maxWidth: "100%" }}>
                      <div className="bubble">{m.content}</div>
                      {m.role === "assistant" && <Trace steps={m.trace} full />}
                    </div>
                  ))}
                </div>
              </>
            )}
          </section>
        </div>
      ) : (
        <>
          <div className="chips">
            {[["", "All"], ["tool", "Tool calls"], ["approval", "Approvals"], ["fallback", "Fallbacks"], ["error", "Errors"]].map(
              ([val, label]) => (
                <button
                  key={label}
                  className={`chip ${kindFilter === val ? "on" : ""}`}
                  onClick={() => setKindFilter(val)}
                >
                  {label}
                </button>
              )
            )}
          </div>
          <section className="panel">
            {!logs && !error && <p className="muted">Loading events…</p>}
            {logs?.length === 0 && <p className="empty">No events logged yet.</p>}
            {logs?.map((x) => (
              <div key={x.id} className="log-row">
                <Activity size={16} style={{ color: "#635bff", flexShrink: 0, marginTop: 3 }} />
                <div style={{ flex: 1, minWidth: 0 }}>
                  <div className="between">
                    <div className="item-title">
                      <strong className="small">{x.tool_name || x.kind}</strong>
                      <StatusBadge value={x.kind === "error" ? "high" : x.kind === "fallback" ? "warning" : x.kind === "approval" ? "approved" : "normal"} label={x.kind} />
                    </div>
                    <span className="xs muted">{x.latency_ms} ms · {when(x.created_at)}</span>
                  </div>
                  <p className="small muted" style={{ margin: "4px 0" }}>{x.summary}</p>
                  <small className="xs muted">
                    Actor: {x.actor_name || "system"}
                    {x.ticket ? ` · Ticket #${x.ticket}` : ""}
                    {x.conversation ? ` · Chat #${x.conversation}` : ""}
                  </small>
                </div>
              </div>
            ))}
          </section>
        </>
      )}
    </div>
  );
}
