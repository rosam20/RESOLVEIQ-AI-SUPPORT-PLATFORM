import { useEffect, useState } from "react";
import { api, money } from "../api.js";
import StatusBadge from "./StatusBadge.jsx";

export default function RequestsPanel({ refreshKey }) {
  const [refunds, setRefunds] = useState([]);
  const [tickets, setTickets] = useState([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    Promise.all([api.myRefunds(), api.tickets()])
      .then(([r, t]) => {
        setRefunds(r || []);
        setTickets(t || []);
      })
      .catch(() => {})
      .finally(() => setLoading(false));
  }, [refreshKey]);

  if (loading) return <p className="muted small">Loading requests…</p>;
  if (refunds.length === 0 && tickets.length === 0) {
    return <p className="muted small">No refund requests or tickets yet.</p>;
  }

  return (
    <>
      {refunds.map((r) => (
        <div key={`r-${r.id}`} className="mini-card">
          <div className="between">
            <strong>Refund #{r.id} · #{r.order_number}</strong>
            <StatusBadge value={r.status} label={r.status_label} />
          </div>
          <div className="xs muted" style={{ marginTop: 4 }}>
            {money(r.amount)} · {r.reason_category.replaceAll("_", " ")}
          </div>
        </div>
      ))}
      {tickets.slice(0, 6).map((t) => (
        <div key={`t-${t.id}`} className="mini-card">
          <div className="between">
            <strong>Ticket #{t.id}</strong>
            <StatusBadge value={t.status} label={t.status_label} />
          </div>
          <div className="xs" style={{ marginTop: 4 }}>
            {t.subject}
          </div>
          <div className="xs muted" style={{ marginTop: 4 }}>
            {t.category} · {t.priority} priority
          </div>
        </div>
      ))}
    </>
  );
}
