import { useCallback, useEffect, useState } from "react";
import { FileText, RefreshCw, Search, Trash2, UploadCloud } from "lucide-react";
import { api, when } from "../api.js";

export default function KnowledgePage() {
  const [docs, setDocs] = useState([]);
  const [title, setTitle] = useState("");
  const [category, setCategory] = useState("general");
  const [content, setContent] = useState("");
  const [query, setQuery] = useState("");
  const [hits, setHits] = useState(null);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(() => {
    api
      .documents()
      .then((d) => setDocs(d || []))
      .catch((e) => setError(e.message));
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const addDoc = async (e) => {
    e.preventDefault();
    setError("");
    setNotice("");
    setBusy(true);
    try {
      await api.createDocument({ title, category, content });
      setTitle("");
      setContent("");
      setNotice("Document saved and indexed into Hybrid RAG immediately!");
      load();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const removeDoc = async (doc) => {
    setError("");
    setNotice("");
    try {
      await api.deleteDocument(doc.id);
      setNotice(`Removed “${doc.title}” from the knowledge base and RAG index.`);
      load();
    } catch (err) {
      setError(err.message);
    }
  };

  const reindex = async () => {
    setBusy(true);
    setError("");
    try {
      const { stats } = await api.reindexKB();
      setNotice(
        `RAG re-index complete: +${stats.added} added, ~${stats.updated} updated, ${stats.unchanged} unchanged, -${stats.removed} removed.`
      );
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const testSearch = async (e) => {
    e.preventDefault();
    if (!query.trim()) return;
    setError("");
    try {
      const { results } = await api.searchKB(query);
      setHits(results || []);
    } catch (err) {
      setError(err.message);
    }
  };

  return (
    <div className="page">
      <div className="page-heading">
        <div>
          <p className="eyebrow">HYBRID RAG KNOWLEDGE</p>
          <h1>Knowledge base</h1>
          <p className="muted small" style={{ marginTop: 4 }}>
            Policy markdown files and documents added here are automatically chunked by heading and indexed.
          </p>
        </div>
        <button className="btn-secondary" disabled={busy} onClick={reindex}>
          <RefreshCw size={14} />
          <span>Sync all policies</span>
        </button>
      </div>

      {notice && <div className="notice">{notice}</div>}
      {error && <div className="error">{error}</div>}

      <div className="two-col">
        <form className="panel" onSubmit={addDoc}>
          <h2>
            <UploadCloud size={18} />
            <span>Add knowledge document</span>
          </h2>
          <label>Title</label>
          <input
            required
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            placeholder="e.g., Festive Return Extension Policy"
          />
          <label>Category</label>
          <select value={category} onChange={(e) => setCategory(e.target.value)}>
            <option value="general">General</option>
            <option value="refund">Refunds</option>
            <option value="billing">Billing & Subscriptions</option>
            <option value="shipping">Shipping</option>
            <option value="account">Account</option>
          </select>
          <label>Content (use ## Heading for multi-chunk sections)</label>
          <textarea
            required
            rows={8}
            value={content}
            onChange={(e) => setContent(e.target.value)}
            placeholder={"## Holiday window\nOrders placed in December can be returned until January 15."}
          />
          <button className="btn-primary full" disabled={busy} style={{ marginTop: 14 }}>
            Save & index into RAG
          </button>
        </form>

        <div>
          <section className="panel">
            <h2>
              <Search size={17} />
              <span>Test Hybrid RAG retrieval</span>
            </h2>
            <form onSubmit={testSearch} className="decide-bar" style={{ marginTop: 0 }}>
              <input
                placeholder="Ask a test query, e.g. 'Plus membership benefits'…"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
              />
              <button className="btn-primary">Search</button>
            </form>
            {hits && (
              <div style={{ marginTop: 12 }}>
                {hits.length === 0 ? (
                  <p className="muted small">No chunks scored above threshold.</p>
                ) : (
                  hits.map((h, i) => (
                    <div key={i} className="doc-row">
                      <FileText size={16} style={{ color: "#635bff", flexShrink: 0, marginTop: 2 }} />
                      <div style={{ flex: 1 }}>
                        <div className="between">
                          <strong className="small">
                            {h.source} › {h.heading}
                          </strong>
                          <span className="badge info">score {h.score}</span>
                        </div>
                        <p className="xs muted" style={{ margin: "4px 0 0" }}>
                          {h.text.slice(0, 220)}
                          {h.text.length > 220 ? "…" : ""}
                        </p>
                      </div>
                    </div>
                  ))
                )}
              </div>
            )}
          </section>

          <section className="panel">
            <h2>UI-managed documents ({docs.length})</h2>
            {docs.length === 0 ? (
              <p className="empty">No custom documents uploaded yet.</p>
            ) : (
              docs.map((d) => (
                <div key={d.id} className="doc-row">
                  <FileText size={17} style={{ color: "#635bff", flexShrink: 0, marginTop: 2 }} />
                  <div style={{ flex: 1, minWidth: 0 }}>
                    <div className="between">
                      <strong className="small">{d.title}</strong>
                      <button
                        className="icon-btn"
                        title="Delete document"
                        onClick={() => removeDoc(d)}
                      >
                        <Trash2 size={14} />
                      </button>
                    </div>
                    <small className="muted">
                      {d.category} · {d.content.length} chars · Updated {when(d.updated_at)}
                    </small>
                  </div>
                </div>
              ))
            )}
          </section>
        </div>
      </div>
    </div>
  );
}
