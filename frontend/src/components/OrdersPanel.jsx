import { useEffect, useState } from "react";
import { api, money, shortDate } from "../api.js";
import StatusBadge from "./StatusBadge.jsx";

export default function OrdersPanel({ refreshKey }) {
  const [orders, setOrders] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api
      .orders()
      .then(setOrders)
      .catch((e) => setError(e.message));
  }, [refreshKey]);

  if (error) return <div className="error">{error}</div>;
  if (!orders) return <p className="muted small">Loading orders…</p>;
  if (orders.length === 0) return <p className="muted small">No orders yet.</p>;

  return (
    <>
      {orders.slice(0, 8).map((o) => (
        <div key={o.order_number} className="mini-card">
          <div className="between">
            <strong>Order #{o.order_number}</strong>
            <StatusBadge value={o.status} />
          </div>
          <div className="muted xs" style={{ marginTop: 4 }}>
            {o.items.map((it) => `${it.quantity}× ${it.name}`).join(", ")}
          </div>
          <div className="between xs" style={{ marginTop: 6 }}>
            <span>{money(o.total)}</span>
            <span className="muted">
              {o.delivered_at ? `Delivered ${shortDate(o.delivered_at)}` : shortDate(o.placed_at)}
            </span>
          </div>
        </div>
      ))}
    </>
  );
}
