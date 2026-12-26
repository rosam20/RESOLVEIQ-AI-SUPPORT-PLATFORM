import { useCallback, useEffect, useState } from "react";
import { Plus } from "lucide-react";
import { api } from "../api.js";
import ChatWidget from "../components/ChatWidget.jsx";
import OrdersPanel from "../components/OrdersPanel.jsx";
import RequestsPanel from "../components/RequestsPanel.jsx";

export default function ChatPage() {
  const [conversations, setConversations] = useState([]);
  const [view, setView] = useState({ key: 0, id: null });
  const [activeId, setActiveId] = useState(null);
  const [tab, setTab] = useState("orders");
  const [refreshKey, setRefreshKey] = useState(0);

  const loadConversations = useCallback(() => {
    api
      .conversations()
      .then((rows) => setConversations(rows || []))
      .catch(() => {});
  }, []);

  useEffect(() => {
    loadConversations();
  }, [loadConversations]);

  const openChat = (id) => {
    setActiveId(id);
    setView((v) => ({ key: v.key + 1, id }));
  };

  const remove = async (id) => {
    await api.deleteConversation(id).catch(() => {});
    if (id === activeId) openChat(null);
    loadConversations();
  };

  const onActivity = (id) => {
    setActiveId(id);
    setRefreshKey((k) => k + 1);
    loadConversations();
  };

  return (
    <div className="page full-height">
      <div className="chat-grid">
        <aside className="chat-side">
          <button className="btn-primary full" onClick={() => openChat(null)}>
            <Plus size={15} />
            <span>New chat</span>
          </button>
          <div className="chat-list">
            {conversations.length === 0 && (
              <p className="muted xs center" style={{ padding: 12 }}>
                No conversations yet.
              </p>
            )}
            {conversations.map((c) => (
              <div key={c.id} className={`chat-row ${c.id === activeId ? "active" : ""}`}>
                <button className="row-btn" onClick={() => openChat(c.id)} title={c.title}>
                  {c.title || "New conversation"}
                </button>
                <button className="row-del" onClick={() => remove(c.id)} aria-label="Delete chat">
                  ×
                </button>
              </div>
            ))}
          </div>
        </aside>

        <section className="chat-main">
          <ChatWidget key={view.key} initialId={view.id} onActivity={onActivity} />
        </section>

        <aside className="chat-info">
          <div className="tabs">
            <button className={`tab ${tab === "orders" ? "on" : ""}`} onClick={() => setTab("orders")}>
              Orders
            </button>
            <button className={`tab ${tab === "requests" ? "on" : ""}`} onClick={() => setTab("requests")}>
              Requests
            </button>
          </div>
          <div className="chat-info-body">
            {tab === "orders" ? (
              <OrdersPanel refreshKey={refreshKey} />
            ) : (
              <RequestsPanel refreshKey={refreshKey} />
            )}
          </div>
        </aside>
      </div>
    </div>
  );
}
