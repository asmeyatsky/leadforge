import { useState } from "react";

interface Props {
  campaignId: string;
}

export default function ExportPanel({ campaignId }: Props) {
  const [csvLoading, setCsvLoading] = useState(false);
  const [sheetsLoading, setSheetsLoading] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function handleCSVExport() {
    setCsvLoading(true);
    setMessage(null);
    setError(null);
    try {
      const res = await fetch(`/api/campaigns/${campaignId}/export/csv`, {
        method: "POST",
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);

      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `leadforge-${campaignId}-contacts.csv`;
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      URL.revokeObjectURL(url);
      setMessage("CSV downloaded successfully.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "CSV export failed");
    } finally {
      setCsvLoading(false);
    }
  }

  async function handleSheetsExport() {
    setSheetsLoading(true);
    setMessage(null);
    setError(null);
    try {
      const res = await fetch(`/api/campaigns/${campaignId}/export/sheets`, {
        method: "POST",
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();
      setMessage(`Pushed to Google Sheets: ${data.url ?? "done"}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Sheets export failed");
    } finally {
      setSheetsLoading(false);
    }
  }

  return (
    <div style={panelStyle}>
      <div style={{ display: "flex", gap: 12 }}>
        <button
          onClick={handleCSVExport}
          disabled={csvLoading}
          style={exportBtn}
        >
          {csvLoading ? "Exporting..." : "Download CSV"}
        </button>

        <button
          onClick={handleSheetsExport}
          disabled={sheetsLoading}
          style={{ ...exportBtn, background: "#00b894" }}
        >
          {sheetsLoading ? "Pushing..." : "Push to Google Sheets"}
        </button>
      </div>

      {message && (
        <p style={{ marginTop: 10, color: "#00b894", fontSize: 14 }}>
          {message}
        </p>
      )}
      {error && (
        <p style={{ marginTop: 10, color: "#d63031", fontSize: 14 }}>
          Error: {error}
        </p>
      )}
    </div>
  );
}

const panelStyle: React.CSSProperties = {
  background: "#fff",
  border: "1px solid #dfe6e9",
  borderRadius: 8,
  padding: 20,
};

const exportBtn: React.CSSProperties = {
  background: "#0984e3",
  color: "#fff",
  border: "none",
  borderRadius: 6,
  padding: "10px 20px",
  fontSize: 14,
  fontWeight: 600,
  cursor: "pointer",
};
