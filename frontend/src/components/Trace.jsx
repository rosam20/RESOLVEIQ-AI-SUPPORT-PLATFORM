export default function Trace({ steps, full = false }) {
  if (!steps || steps.length === 0) return null;
  const totalMs = steps.reduce((sum, s) => sum + (s.latency_ms || 0), 0);

  return (
    <details className="trace">
      <summary>
        <span>{full ? `Tool trace (${steps.length} step${steps.length === 1 ? "" : "s"})` : "How I got this answer"}</span>
        <span className="muted xs">· {totalMs} ms</span>
      </summary>
      <ol className="trace-list">
        {steps.map((s, i) => (
          <li
            key={i}
            className={`trace-item ${s.kind === "error" ? "err" : s.kind === "fallback" ? "fb" : ""}`}
          >
            <div className="trace-head">
              <span className="trace-step">#{s.step}</span>
              <strong>{s.tool || s.kind}</strong>
              <span className="muted xs">{s.latency_ms || 0} ms</span>
            </div>
            <div>{s.summary}</div>
            {full && (
              <>
                {s.thought && <div className="muted xs">Thought: {s.thought}</div>}
                {s.arguments && Object.keys(s.arguments).length > 0 && (
                  <pre>{JSON.stringify(s.arguments, null, 2)}</pre>
                )}
                {s.result && <pre>{JSON.stringify(s.result, null, 2)}</pre>}
              </>
            )}
          </li>
        ))}
      </ol>
    </details>
  );
}
