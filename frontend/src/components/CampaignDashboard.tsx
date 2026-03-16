import { useEffect, useState } from "react";
import type {
  CampaignDTO,
  CreateCampaignRequest,
  Seniority,
  Department,
} from "../types.ts";

interface Props {
  onSelectCampaign: (campaign: CampaignDTO) => void;
}

const SENIORITY_OPTIONS: Seniority[] = [
  "C_SUITE",
  "VP",
  "DIRECTOR",
  "MANAGER",
  "IC",
];
const DEPARTMENT_OPTIONS: Department[] = [
  "ENGINEERING",
  "IT",
  "FINANCE",
  "PROCUREMENT",
];

export default function CampaignDashboard({ onSelectCampaign }: Props) {
  const [campaigns, setCampaigns] = useState<CampaignDTO[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Create form state
  const [showForm, setShowForm] = useState(false);
  const [name, setName] = useState("");
  const [seniority, setSeniority] = useState<Seniority[]>([]);
  const [departments, setDepartments] = useState<Department[]>([]);
  const [creating, setCreating] = useState(false);

  async function fetchCampaigns() {
    setLoading(true);
    setError(null);
    try {
      const res = await fetch("/api/campaigns");
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data: CampaignDTO[] = await res.json();
      setCampaigns(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load campaigns");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    fetchCampaigns();
  }, []);

  async function handleCreate() {
    if (!name.trim()) return;
    setCreating(true);
    try {
      const body: CreateCampaignRequest = {
        name: name.trim(),
        target_seniority: seniority,
        target_departments: departments,
      };
      const res = await fetch("/api/campaigns", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      setName("");
      setSeniority([]);
      setDepartments([]);
      setShowForm(false);
      await fetchCampaigns();
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to create campaign",
      );
    } finally {
      setCreating(false);
    }
  }

  async function handleTriggerDiscovery(campaignId: string) {
    try {
      const res = await fetch(`/api/campaigns/${campaignId}/discover`, {
        method: "POST",
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      await fetchCampaigns();
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to trigger discovery",
      );
    }
  }

  function toggleSeniority(s: Seniority) {
    setSeniority((prev) =>
      prev.includes(s) ? prev.filter((x) => x !== s) : [...prev, s],
    );
  }

  function toggleDepartment(d: Department) {
    setDepartments((prev) =>
      prev.includes(d) ? prev.filter((x) => x !== d) : [...prev, d],
    );
  }

  if (loading) return <p>Loading campaigns...</p>;
  if (error) return <p style={{ color: "#d63031" }}>Error: {error}</p>;

  return (
    <div>
      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          marginBottom: 16,
        }}
      >
        <h2 style={{ fontSize: 20 }}>Campaigns</h2>
        <button onClick={() => setShowForm(!showForm)} style={primaryBtn}>
          {showForm ? "Cancel" : "New Campaign"}
        </button>
      </div>

      {showForm && (
        <div style={formCard}>
          <div style={{ marginBottom: 12 }}>
            <label style={labelStyle}>Campaign Name</label>
            <input
              type="text"
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="e.g. Q1 Enterprise Outreach"
              style={inputStyle}
            />
          </div>

          <div style={{ marginBottom: 12 }}>
            <label style={labelStyle}>Target Seniority</label>
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
              {SENIORITY_OPTIONS.map((s) => (
                <button
                  key={s}
                  onClick={() => toggleSeniority(s)}
                  style={
                    seniority.includes(s) ? chipActiveStyle : chipStyle
                  }
                >
                  {s}
                </button>
              ))}
            </div>
          </div>

          <div style={{ marginBottom: 12 }}>
            <label style={labelStyle}>Target Departments</label>
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
              {DEPARTMENT_OPTIONS.map((d) => (
                <button
                  key={d}
                  onClick={() => toggleDepartment(d)}
                  style={
                    departments.includes(d) ? chipActiveStyle : chipStyle
                  }
                >
                  {d}
                </button>
              ))}
            </div>
          </div>

          <button
            onClick={handleCreate}
            disabled={creating || !name.trim()}
            style={primaryBtn}
          >
            {creating ? "Creating..." : "Create Campaign"}
          </button>
        </div>
      )}

      {campaigns.length === 0 ? (
        <p style={{ color: "#636e72" }}>
          No campaigns yet. Create one to get started.
        </p>
      ) : (
        <table style={tableStyle}>
          <thead>
            <tr>
              <th style={thStyle}>Name</th>
              <th style={thStyle}>Status</th>
              <th style={thStyle}>Accounts</th>
              <th style={thStyle}>Created</th>
              <th style={thStyle}>Actions</th>
            </tr>
          </thead>
          <tbody>
            {campaigns.map((c) => (
              <tr key={c.id} style={trStyle}>
                <td style={tdStyle}>
                  <button
                    onClick={() => onSelectCampaign(c)}
                    style={linkBtnStyle}
                  >
                    {c.name}
                  </button>
                </td>
                <td style={tdStyle}>
                  <span style={statusBadge(c.status)}>{c.status}</span>
                </td>
                <td style={tdStyle}>{c.account_ids.length}</td>
                <td style={tdStyle}>
                  {new Date(c.created_at).toLocaleDateString()}
                </td>
                <td style={tdStyle}>
                  {c.status === "CREATED" && (
                    <button
                      onClick={() => handleTriggerDiscovery(c.id)}
                      style={smallBtn}
                    >
                      Run Discovery
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Styles
// ---------------------------------------------------------------------------
const primaryBtn: React.CSSProperties = {
  background: "#0984e3",
  color: "#fff",
  border: "none",
  borderRadius: 6,
  padding: "8px 18px",
  fontSize: 14,
  fontWeight: 600,
  cursor: "pointer",
};

const smallBtn: React.CSSProperties = {
  background: "#00b894",
  color: "#fff",
  border: "none",
  borderRadius: 4,
  padding: "4px 12px",
  fontSize: 13,
  cursor: "pointer",
};

const formCard: React.CSSProperties = {
  background: "#fff",
  border: "1px solid #dfe6e9",
  borderRadius: 8,
  padding: 20,
  marginBottom: 20,
};

const labelStyle: React.CSSProperties = {
  display: "block",
  fontWeight: 600,
  fontSize: 13,
  marginBottom: 4,
  color: "#636e72",
};

const inputStyle: React.CSSProperties = {
  width: "100%",
  padding: "8px 12px",
  border: "1px solid #b2bec3",
  borderRadius: 4,
  fontSize: 14,
};

const chipStyle: React.CSSProperties = {
  background: "#dfe6e9",
  border: "1px solid #b2bec3",
  borderRadius: 16,
  padding: "4px 12px",
  fontSize: 12,
  cursor: "pointer",
};

const chipActiveStyle: React.CSSProperties = {
  ...chipStyle,
  background: "#0984e3",
  color: "#fff",
  borderColor: "#0984e3",
};

const tableStyle: React.CSSProperties = {
  width: "100%",
  borderCollapse: "collapse",
  background: "#fff",
  borderRadius: 8,
  overflow: "hidden",
  boxShadow: "0 1px 3px rgba(0,0,0,0.08)",
};

const thStyle: React.CSSProperties = {
  textAlign: "left",
  padding: "10px 14px",
  fontSize: 13,
  fontWeight: 600,
  color: "#636e72",
  borderBottom: "2px solid #dfe6e9",
  background: "#fafafa",
};

const tdStyle: React.CSSProperties = {
  padding: "10px 14px",
  fontSize: 14,
  borderBottom: "1px solid #f0f0f0",
};

const trStyle: React.CSSProperties = {};

const linkBtnStyle: React.CSSProperties = {
  background: "none",
  border: "none",
  color: "#0984e3",
  cursor: "pointer",
  fontSize: 14,
  textDecoration: "underline",
  padding: 0,
};

function statusBadge(status: string): React.CSSProperties {
  const colors: Record<string, { bg: string; fg: string }> = {
    CREATED: { bg: "#dfe6e9", fg: "#2d3436" },
    RUNNING: { bg: "#ffeaa7", fg: "#6c5ce7" },
    COMPLETED: { bg: "#55efc4", fg: "#00b894" },
    FAILED: { bg: "#fab1a0", fg: "#d63031" },
  };
  const c = colors[status] ?? { bg: "#dfe6e9", fg: "#2d3436" };
  return {
    display: "inline-block",
    padding: "2px 10px",
    borderRadius: 12,
    fontSize: 12,
    fontWeight: 600,
    background: c.bg,
    color: c.fg,
  };
}
