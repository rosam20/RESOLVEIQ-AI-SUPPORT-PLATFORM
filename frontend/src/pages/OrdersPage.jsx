import { useEffect, useState } from "react";
import { api, money, shortDate } from "../api.js";
import StatusBadge from "../components/StatusBadge.jsx";

const FILTERS = ["", "DELIVERED", "SHIPPED", "PROCESSING", "PLACED", "CANCELLED"];

export default function OrdersPage({ user }) {
  const [status, setStatus] = useState("");
  const [orders, setOrders] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    setOrders(null);
    api
      .orders(status)
      .then(setOrders)
      .catch((e) => setError(e.message));
  }, [status]);

  return (
    <div className="page">
      <div className="page-heading">
        <div>
          <p className="eyebrow">STORE ORDERS</p>
          <h1>{user.is_staff ? "All customer orders" : "My orders"}</h1>
          <p className="muted small" style={{ marginTop: 4 }}>
            {user.is_staff
              ? "Inspect order lifecycle, tracking numbers, and returnability flags."
              : "Ask Aria in AI Assistant to track, cancel, or request a refund on any order."}
          </p>
        </div>
      </div>

      <div className="chips">
        {FILTERS.map((f) => (
          <button key={f || "all"} className={`chip ${status === f ? "on" : ""}`} onClick={() => setStatus(f)}>
            {f ? f.charAt(0) + f.slice(1).toLowerCase() : "All orders"}
          </button>
        ))}
      </div>

      {error && <div className="error">{error}</div>}
      {!orders && !error && <p className="muted">Loading orders…</p>}

      {orders && orders.length === 0 && <div className="panel empty">No orders match this filter.</div>}

      {orders && orders.length > 0 && (
        <div className="panel table-wrap" style={{ padding: 0, overflow: "hidden" }}>
          <table className="data">
            <thead>
              <tr>
                <th>Order</th>
                {user.is_staff && <th>Customer</th>}
                <th>Items</th>
                <th>Status</th>
                <th>Placed / Delivered</th>
                <th>Tracking</th>
                <th>Total</th>
              </tr>
            </thead>
            <tbody>
              {orders.map((o) => (
                <tr key={o.order_number}>
                  <td><strong>#{o.order_number}</strong></td>
                  {user.is_staff && <td>{o.customer_name}</td>}
                  <td>
                    {o.items.map((it) => (
                      <div key={it.sku} className="small">
                        {it.quantity}× {it.name}{" "}
                        {!it.returnable && <span className="badge warning">Final sale</span>}
                      </div>
                    ))}
                  </td>
                  <td><StatusBadge value={o.status} /></td>
                  <td className="small muted">
                    <div>Placed: {shortDate(o.placed_at)}</div>
                    {o.delivered_at && <div>Delivered: {shortDate(o.delivered_at)}</div>}
                  </td>
                  <td className="small muted">
                    {o.tracking_number ? `${o.carrier || "Carrier"} · ${o.tracking_number}` : "—"}
                  </td>
                  <td>
                    <strong>{money(o.total)}</strong>
                    {Number(o.shipping_fee) > 0 && (
                      <div className="xs muted">incl. {money(o.shipping_fee)} shipping</div>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
