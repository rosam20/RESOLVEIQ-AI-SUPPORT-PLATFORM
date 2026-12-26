import { NavLink } from "react-router-dom";
import {
  Activity,
  BookOpen,
  Bot,
  CheckCircle2,
  LayoutDashboard,
  LogOut,
  MessageSquare,
  Package,
  RotateCcw,
  Ticket,
} from "lucide-react";

export default function Layout({ user, onLogout, children }) {
  const linkClass = ({ isActive }) => `nav-link${isActive ? " active" : ""}`;

  return (
    <div className="layout">
      <aside className="sidebar">
        <NavLink to="/" className="brand">
          <span className="brand-icon">
            <Bot size={20} />
          </span>
          <span>ResolveIQ</span>
        </NavLink>

        <small className="nav-label">WORKSPACE</small>
        <NavLink to="/" end className={linkClass}>
          <LayoutDashboard />
          <span>Overview</span>
        </NavLink>
        <NavLink to="/chat" className={linkClass}>
          <MessageSquare />
          <span>AI Assistant</span>
        </NavLink>
        <NavLink to="/orders" className={linkClass}>
          <Package />
          <span>{user.is_staff ? "All Orders" : "My Orders"}</span>
        </NavLink>
        <NavLink to="/tickets" className={linkClass}>
          <Ticket />
          <span>Support Tickets</span>
        </NavLink>
        <NavLink to="/refunds" className={linkClass}>
          <RotateCcw />
          <span>{user.is_staff ? "Refund Queue" : "My Refunds"}</span>
        </NavLink>

        {user.is_staff && (
          <>
            <small className="nav-label">OPERATIONS</small>
            <NavLink to="/approvals" className={linkClass}>
              <CheckCircle2 />
              <span>Escalation Approvals</span>
            </NavLink>
            <NavLink to="/knowledge" className={linkClass}>
              <BookOpen />
              <span>Knowledge Base</span>
            </NavLink>
            <NavLink to="/logs" className={linkClass}>
              <Activity />
              <span>Agent Logs & Traces</span>
            </NavLink>
          </>
        )}

        <div className="sidebar-bottom">
          <div className="user-pill">
            <span className="avatar">
              {(user.first_name || user.username || "U")[0].toUpperCase()}
            </span>
            <div>
              <b>{user.first_name || user.username}</b>
              <small>{user.is_staff ? "Staff / Admin" : "Customer"}</small>
            </div>
          </div>
          <button className="logout" onClick={onLogout}>
            <LogOut />
            <span>Sign out</span>
          </button>
        </div>
      </aside>

      <main className="main">
        <header className="topbar">
          <span>ResolveIQ / Unified AI Support Platform</span>
          <div className="topbar-right">
            {user.demo_mode && (
              <span className="badge warning" title="Set LLM_PROVIDER=openai or anthropic in backend/.env for a live LLM">
                Demo mode · {user.llm_provider}
              </span>
            )}
            {!user.demo_mode && <span className="badge info">LLM: {user.llm_provider}</span>}
            <span className="dot-ready">System ready</span>
          </div>
        </header>
        {children}
      </main>
    </div>
  );
}
