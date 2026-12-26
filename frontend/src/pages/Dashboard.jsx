import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  Activity,
  ArrowRight,
  BookOpen,
  CheckCircle2,
  MessageSquare,
  Package,
  RotateCcw,
  Ticket,
} from "lucide-react";
import { api } from "../api.js";

function StatCard({ to, icon: Icon, label, value }) {
  return (
    <Link to={to} className="stat-card">
      <div className="stat-top">
        <Icon />
        <span>{label}</span>
      </div>
      <strong>{value}</strong>
    </Link>
  );
}

export default function Dashboard({ user }) {
  const [data, setData] = useState(null);
  const [stats, setStats] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    const tasks = [api.dashboard()];
    if (user.is_staff) tasks.push(api.adminStats());
    Promise.all(tasks)
      .then(([dash, adm]) => {
        if (!active) return;
        setData(dash);
        if (adm) setStats(adm);
      })
      .catch((e) => active && setError(e.message));
    return () => {
      active = false;
    };
  }, [user.is_staff]);

  if (error) {
    return (
      <div className="page">
        <div className="error">{error}</div>
      </div>
    );
  }
  if (!data) {
    return (
      <div className="page">
        <p className="muted">Loading dashboard…</p>
      </div>
    );
  }

  const maxCat = Math.max(1, ...(data.categories || []).map((c) => c.count));
  const maxTool = Math.max(1, ...(stats?.tool_usage || []).map((t) => t.count));

  return (
    <div className="page">
      <div className="page-heading">
        <div>
          <p className="eyebrow">{user.is_staff ? "OPERATIONS COMMAND CENTER" : "CUSTOMER PORTAL"}</p>
          <h1>Welcome back, {user.first_name || user.username}</h1>
          <p className="muted small" style={{ marginTop: 4 }}>
            LLM: <strong>{data.llm_provider}</strong> · RAG Embedder: <strong>{data.embedding_backend}</strong>{" "}
            · {data.kb_chunks} indexed knowledge chunks
          </p>
        </div>
        <Link to="/chat" className="btn-primary">
          <MessageSquare size={15} />
          <span>Open AI Assistant</span>
        </Link>
      </div>

      <div className="stats-grid">
        <StatCard to="/orders" icon={Package} label={user.is_staff ? "Total Orders" : "My Orders"} value={data.orders} />
        <StatCard to="/tickets" icon={Ticket} label="Open Tickets" value={data.open_tickets} />
        <StatCard to="/refunds" icon={RotateCcw} label="Pending Refunds" value={data.pending_refunds} />
        {user.is_staff ? (
          <StatCard
            to="/approvals"
            icon={CheckCircle2}
            label="Pending Approvals"
            value={data.pending_approvals}
          />
        ) : (
          <StatCard
            to="/chat"
            icon={MessageSquare}
            label="Conversations"
            value={data.conversations}
          />
        )}
      </div>

      {user.is_staff && stats && (
        <div className="stats-grid">
          <StatCard to="/logs" icon={Activity} label="Tool Calls" value={stats.tool_calls} />
          <StatCard to="/logs" icon={Activity} label="Auto Hand-offs" value={stats.fallbacks} />
          <StatCard to="/logs" icon={Activity} label="Avg Step Latency" value={`${stats.avg_step_latency_ms} ms`} />
          <StatCard to="/knowledge" icon={BookOpen} label="KB Documents" value={stats.kb_documents} />
        </div>
      )}

      <div className={user.is_staff ? "two-col" : ""}>
        <section className="panel">
          <h2>Tickets by category</h2>
          {data.categories.length === 0 ? (
            <p className="empty">No tickets yet.</p>
          ) : (
            data.categories.map((c) => (
              <div key={c.category} className="bar-row">
                <span className="bar-label">{c.category}</span>
                <div className="bar-track">
                  <div className="bar-fill" style={{ width: `${(c.count / maxCat) * 100}%` }} />
                </div>
                <strong className="small">{c.count}</strong>
              </div>
            ))
          )}
        </section>

        {user.is_staff && stats && (
          <section className="panel">
            <h2>Agent tool usage</h2>
            {stats.tool_usage.length === 0 ? (
              <p className="empty">No tool calls recorded yet. Try chatting with Aria!</p>
            ) : (
              stats.tool_usage.map((t) => (
                <div key={t.tool_name} className="bar-row">
                  <span className="bar-label" style={{ textTransform: "none" }}>
                    {t.tool_name}
                  </span>
                  <div className="bar-track">
                    <div className="bar-fill" style={{ width: `${(t.count / maxTool) * 100}%` }} />
                  </div>
                  <strong className="small">{t.count}</strong>
                </div>
              ))
            )}
          </section>
        )}
      </div>

      <div className="info-banner">
        <div>
          <strong>Human-in-the-loop safety is active</strong>
          <p>
            Every refund amount is computed by deterministic server-side rules, every query is
            isolated to the signed-in customer, and high-priority escalations require staff approval.
          </p>
        </div>
        <Link to="/chat" className="btn-secondary">
          <span>Try a live scenario</span>
          <ArrowRight size={15} />
        </Link>
      </div>
    </div>
  );
}
