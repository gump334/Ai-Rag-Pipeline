import { MouseEvent, useState } from "react";
import { SourceRef } from "../types";
import { theme } from "../theme";

interface Props {
  source: SourceRef;
  apiKey: string;
}

export default function SourceCard({ source, apiKey }: Props) {
  const [open, setOpen] = useState(false);
  const [loading, setLoading] = useState(false);

  // browser link clicks can't carry the X-API-Key header, so fetch the doc
  // as a blob and open it in a new tab
  const openDocument = async (e: MouseEvent) => {
    e.stopPropagation();
    setLoading(true);
    try {
      const res = await fetch(`/api/source/${encodeURIComponent(source.doc_name)}`, {
        headers: { "X-API-Key": apiKey },
      });
      if (!res.ok) throw new Error(`${res.status}`);
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      window.open(url, "_blank");
      setTimeout(() => URL.revokeObjectURL(url), 60_000);
    } catch {
      alert("Could not open source document");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div
      onClick={() => setOpen(!open)}
      style={{
        background: theme.panelLight,
        border: `1px solid ${theme.border}`,
        borderLeft: `3px solid ${theme.gold}`,
        borderRadius: 6,
        padding: "9px 12px",
        fontSize: 13,
        cursor: "pointer",
      }}
    >
      <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
        <span style={{ color: theme.accent, fontWeight: 600, flex: 1, minWidth: 0, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
          {source.doc_name} · chunk {source.chunk_index}
        </span>
        <span style={{ color: theme.textDim, flexShrink: 0 }}>
          {source.score > 0 ? `${(source.score * 100).toFixed(0)}%` : "keyword"}
        </span>
        <button
          onClick={openDocument}
          disabled={loading}
          title="Open the source document"
          style={{
            background: "transparent",
            border: `1px solid ${theme.accentDim}`,
            borderRadius: 5,
            color: theme.accent,
            padding: "3px 10px",
            fontSize: 12,
            cursor: "pointer",
            flexShrink: 0,
          }}
        >
          {loading ? "…" : "Open ↗"}
        </button>
      </div>
      {open && (
        <div style={{ color: theme.textDim, marginTop: 6, lineHeight: 1.6 }}>
          {source.excerpt}…
        </div>
      )}
    </div>
  );
}
