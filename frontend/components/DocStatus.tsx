import { DocumentStatus } from "@/lib/api";

const LABEL: Record<DocumentStatus, string> = {
  pending: "Queued",
  processing: "Processing…",
  ready: "Ready",
  failed: "Failed",
};

export default function DocStatus({ status }: { status: DocumentStatus }) {
  return <span className={`badge status-${status}`}>{LABEL[status]}</span>;
}
