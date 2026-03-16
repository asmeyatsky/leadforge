import { useEffect, useState } from "react";
import type { ContactDTO } from "../types.ts";

interface Props {
  campaignId: string;
}

type SortKey = keyof Pick<
  ContactDTO,
  | "first_name"
  | "last_name"
  | "title"
  | "seniority"
  | "department"
  | "source"
  | "confidence_score"
  | "data_freshness_days"
>;

export default function ContactTable({ campaignId }: Props) {
  const [contacts, setContacts] = useState<ContactDTO[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [sortKey, setSortKey] = useState<SortKey>("confidence_score");
  const [sortAsc, setSortAsc] = useState(false);
  const [filterSource, setFilterSource] = useState<string>("");
  const [filterSeniority, setFilterSeniority] = useState<string>("");

  useEffect(() => {
    async function load() {
      setLoading(true);
      setError(null);
      try {
        const res = await fetch(`/api/campaigns/${campaignId}/contacts`);
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const data: ContactDTO[] = await res.json();
        setContacts(data);
      } catch (err) {
        setError(
          err instanceof Error ? err.message : "Failed to load contacts",
        );
      } finally {
        setLoading(false);
      }
    }
    load();
  }, [campaignId]);

  function handleSort(key: SortKey) {
    if (key === sortKey) {
      setSortAsc(!sortAsc);
    } else {
      setSortKey(key);
      setSortAsc(key !== "confidence_score");
    }
  }

  const filtered = contacts.filter((c) => {
    if (filterSource && c.source !== filterSource) return false;
    if (filterSeniority && c.seniority !== filterSeniority) return false;
    return true;
  });

  const sorted = [...filtered].sort((a, b) => {
    const aVal = a[sortKey];
    const bVal = b[sortKey];
    let cmp: number;
    if (typeof aVal === "number" && typeof bVal === "number") {
      cmp = aVal - bVal;
    } else {
      cmp = String(aVal).localeCompare(String(bVal));
    }
    return sortAsc ? cmp : -cmp;
  });

  if (loading) return <p>Loading contacts...</p>;
  if (error) return <p style={{ color: "#d63031" }}>Error: {error}</p>;
  if (contacts.length === 0)
    return <p style={{ color: "#636e72" }}>No contacts discovered yet.</p>;

  return (
    <div>
      <div style={{ display: "flex", gap: 12, marginBottom: 12 }}>
        <select
          value={filterSource}
          onChange={(e) => setFilterSource(e.target.value)}
          style={selectStyle}
        >
          <option value="">All Sources</option>
          <option value="ZOOMINFO">ZoomInfo</option>
          <option value="SALES_NAV">Sales Nav</option>
          <option value="ENRICHED">Enriched</option>
        </select>

        <select
          value={filterSeniority}
          onChange={(e) => setFilterSeniority(e.target.value)}
          style={selectStyle}
        >
          <option value="">All Seniority</option>
          <option value="C_SUITE">C-Suite</option>
          <option value="VP">VP</option>
          <option value="DIRECTOR">Director</option>
          <option value="MANAGER">Manager</option>
          <option value="IC">IC</option>
        </select>

        <span style={{ color: "#636e72", fontSize: 13, alignSelf: "center" }}>
          {sorted.length} of {contacts.length} contacts
        </span>
      </div>

      <div style={{ overflowX: "auto" }}>
        <table style={tableStyle}>
          <thead>
            <tr>
              {COLUMNS.map((col) => (
                <th
                  key={col.key}
                  onClick={() => handleSort(col.key)}
                  style={{
                    ...thStyle,
                    cursor: "pointer",
                    userSelect: "none",
                  }}
                >
                  {col.label}
                  {sortKey === col.key ? (sortAsc ? " ^" : " v") : ""}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {sorted.map((c) => (
              <tr key={c.id}>
                <td style={tdStyle}>
                  {c.first_name} {c.last_name}
                </td>
                <td style={tdStyle}>{c.title}</td>
                <td style={tdStyle}>{c.email}</td>
                <td style={tdStyle}>{c.seniority}</td>
                <td style={tdStyle}>{c.department}</td>
                <td style={tdStyle}>{c.source}</td>
                <td style={tdStyle}>
                  <ScoreBadge score={c.confidence_score} />
                </td>
                <td style={tdStyle}>{c.data_freshness_days}d</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function ScoreBadge({ score }: { score: number }) {
  let bg: string;
  if (score >= 0.8) bg = "#55efc4";
  else if (score >= 0.5) bg = "#ffeaa7";
  else bg = "#fab1a0";

  return (
    <span
      style={{
        display: "inline-block",
        padding: "2px 8px",
        borderRadius: 10,
        fontSize: 12,
        fontWeight: 700,
        background: bg,
        color: "#2d3436",
        minWidth: 42,
        textAlign: "center",
      }}
    >
      {(score * 100).toFixed(0)}%
    </span>
  );
}

const COLUMNS: { key: SortKey; label: string }[] = [
  { key: "first_name", label: "Name" },
  { key: "title", label: "Title" },
  { key: "last_name", label: "Email" },
  { key: "seniority", label: "Seniority" },
  { key: "department", label: "Department" },
  { key: "source", label: "Source" },
  { key: "confidence_score", label: "Score" },
  { key: "data_freshness_days", label: "Freshness" },
];

const selectStyle: React.CSSProperties = {
  padding: "6px 10px",
  border: "1px solid #b2bec3",
  borderRadius: 4,
  fontSize: 13,
  background: "#fff",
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
  padding: "8px 12px",
  fontSize: 12,
  fontWeight: 600,
  color: "#636e72",
  borderBottom: "2px solid #dfe6e9",
  background: "#fafafa",
  whiteSpace: "nowrap",
};

const tdStyle: React.CSSProperties = {
  padding: "8px 12px",
  fontSize: 13,
  borderBottom: "1px solid #f0f0f0",
  whiteSpace: "nowrap",
};
