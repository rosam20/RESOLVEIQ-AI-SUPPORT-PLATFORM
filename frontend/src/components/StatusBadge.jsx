const TONE_MAP = {
  resolved: "success",
  approved: "success",
  delivered: "success",
  escalated: "info",
  shipped: "info",
  in_progress: "info",
  processing: "info",
  pending: "warning",
  pending_approval: "warning",
  waiting_approval: "warning",
  open: "warning",
  high: "danger",
  rejected: "danger",
  cancelled: "danger",
  negative: "danger",
  positive: "success",
  normal: "info",
  low: "",
};

export default function StatusBadge({ value, label }) {
  const key = String(value || "").toLowerCase();
  const tone = TONE_MAP[key] || "";
  const text = label || String(value || "").replaceAll("_", " ");
  return <span className={`badge ${tone}`}>{text}</span>;
}
