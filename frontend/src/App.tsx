import { useState } from "react";
import CampaignDashboard from "./components/CampaignDashboard.tsx";
import ContactTable from "./components/ContactTable.tsx";
import AccountCoverage from "./components/AccountCoverage.tsx";
import ExportPanel from "./components/ExportPanel.tsx";
import type { CampaignDTO } from "./types.ts";

type View = "list" | "detail";

export default function App() {
  const [view, setView] = useState<View>("list");
  const [selectedCampaign, setSelectedCampaign] = useState<CampaignDTO | null>(
    null,
  );

  function handleSelectCampaign(campaign: CampaignDTO) {
    setSelectedCampaign(campaign);
    setView("detail");
  }

  function handleBack() {
    setSelectedCampaign(null);
    setView("list");
  }

  return (
    <div style={{ maxWidth: 1200, margin: "0 auto", padding: "24px 16px" }}>
      <header
        style={{
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          marginBottom: 32,
          borderBottom: "2px solid #dfe6e9",
          paddingBottom: 16,
        }}
      >
        <h1 style={{ fontSize: 24, fontWeight: 700 }}>LeadForge</h1>
        {view === "detail" && (
          <button onClick={handleBack} style={linkBtnStyle}>
            Back to Campaigns
          </button>
        )}
      </header>

      {view === "list" && (
        <CampaignDashboard onSelectCampaign={handleSelectCampaign} />
      )}

      {view === "detail" && selectedCampaign && (
        <div>
          <h2 style={{ marginBottom: 8 }}>{selectedCampaign.name}</h2>
          <p style={{ color: "#636e72", marginBottom: 24 }}>
            Status:{" "}
            <StatusBadge status={selectedCampaign.status} /> | Accounts:{" "}
            {selectedCampaign.account_ids.length}
          </p>

          <section style={{ marginBottom: 32 }}>
            <h3 style={sectionHeading}>Contacts</h3>
            <ContactTable campaignId={selectedCampaign.id} />
          </section>

          <section style={{ marginBottom: 32 }}>
            <h3 style={sectionHeading}>Account Coverage</h3>
            <AccountCoverage campaignId={selectedCampaign.id} />
          </section>

          <section style={{ marginBottom: 32 }}>
            <h3 style={sectionHeading}>Export</h3>
            <ExportPanel campaignId={selectedCampaign.id} />
          </section>
        </div>
      )}
    </div>
  );
}

function StatusBadge({ status }: { status: string }) {
  const colors: Record<string, { bg: string; fg: string }> = {
    CREATED: { bg: "#dfe6e9", fg: "#2d3436" },
    RUNNING: { bg: "#ffeaa7", fg: "#6c5ce7" },
    COMPLETED: { bg: "#55efc4", fg: "#00b894" },
    FAILED: { bg: "#fab1a0", fg: "#d63031" },
  };
  const c = colors[status] ?? { bg: "#dfe6e9", fg: "#2d3436" };
  return (
    <span
      style={{
        display: "inline-block",
        padding: "2px 10px",
        borderRadius: 12,
        fontSize: 13,
        fontWeight: 600,
        background: c.bg,
        color: c.fg,
      }}
    >
      {status}
    </span>
  );
}

const linkBtnStyle: React.CSSProperties = {
  background: "none",
  border: "none",
  color: "#0984e3",
  cursor: "pointer",
  fontSize: 14,
  textDecoration: "underline",
};

const sectionHeading: React.CSSProperties = {
  fontSize: 18,
  fontWeight: 600,
  marginBottom: 12,
  borderBottom: "1px solid #dfe6e9",
  paddingBottom: 6,
};
