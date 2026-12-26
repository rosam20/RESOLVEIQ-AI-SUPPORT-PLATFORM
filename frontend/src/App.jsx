import { lazy, Suspense, useCallback, useEffect, useState } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import { api, clearTokens, getAccessToken, setTokens, setUnauthorizedHandler } from "./api.js";
import Layout from "./components/Layout.jsx";
import Login from "./pages/Login.jsx";

// Lazy-load feature pages for fast initial page render
const Dashboard = lazy(() => import("./pages/Dashboard.jsx"));
const ChatPage = lazy(() => import("./pages/ChatPage.jsx"));
const OrdersPage = lazy(() => import("./pages/OrdersPage.jsx"));
const TicketsPage = lazy(() => import("./pages/TicketsPage.jsx"));
const RefundsPage = lazy(() => import("./pages/RefundsPage.jsx"));
const ApprovalsPage = lazy(() => import("./pages/ApprovalsPage.jsx"));
const KnowledgePage = lazy(() => import("./pages/KnowledgePage.jsx"));
const AgentLogsPage = lazy(() => import("./pages/AgentLogsPage.jsx"));

function PageLoader() {
  return (
    <div className="panel center muted" style={{ padding: 48 }}>
      Loading workspace…
    </div>
  );
}

export default function App() {
  const [user, setUser] = useState(null);
  const [booting, setBooting] = useState(Boolean(getAccessToken()));

  const signOut = useCallback(() => {
    clearTokens();
    setUser(null);
  }, []);

  useEffect(() => {
    setUnauthorizedHandler(signOut);
    if (!getAccessToken()) return;
    api
      .me()
      .then(setUser)
      .catch(signOut)
      .finally(() => setBooting(false));
  }, [signOut]);

  const handleLogin = useCallback(({ access, refresh, user: nextUser }) => {
    setTokens(access, refresh);
    setUser(nextUser);
  }, []);

  const handleLogout = useCallback(async () => {
    try {
      await api.logout();
    } catch {
      /* ignore network/expired token on logout */
    }
    signOut();
  }, [signOut]);

  if (booting) {
    return (
      <div className="boot-screen">
        <div className="spinner" />
        <p className="muted">Starting ResolveIQ…</p>
      </div>
    );
  }

  if (!user) {
    return (
      <Routes>
        <Route path="*" element={<Login onLogin={handleLogin} />} />
      </Routes>
    );
  }

  return (
    <Layout user={user} onLogout={handleLogout}>
      <Suspense fallback={<PageLoader />}>
        <Routes>
          <Route path="/" element={<Dashboard user={user} />} />
          <Route path="/chat" element={<ChatPage user={user} />} />
          <Route path="/orders" element={<OrdersPage user={user} />} />
          <Route path="/tickets" element={<TicketsPage user={user} />} />
          <Route path="/refunds" element={<RefundsPage user={user} />} />
          {user.is_staff && (
            <>
              <Route path="/approvals" element={<ApprovalsPage />} />
              <Route path="/knowledge" element={<KnowledgePage />} />
              <Route path="/logs" element={<AgentLogsPage />} />
            </>
          )}
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </Suspense>
    </Layout>
  );
}
