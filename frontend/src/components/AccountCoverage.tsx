import { useEffect, useState } from "react";
import type { AccountCoverage as AccountCoverageDTO } from "../types.ts";

interface Props {
  campaignId: string;
}

const SENIORITY_LABELS = ["C_SUITE", "VP", "DIRECTOR", "MANAGER", "IC"];
const DEPARTMENT_LABELS = ["ENGINEERING", "IT", "FINANCE", "PROCUREMENT"];

export default function AccountCoverage({ campaignId }: Props) {
  const [coverage, setCoverage] = useState<AccountCoverageDTO[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    async function load() {
      setLoading(true);
      setError(null);
      try {
        const res = await fetch(
          `/api/campaigns/${campaignId}/account-coverage`,
        );
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const data: AccountCoverageDTO[] = await res.json();
        setCoverage(data);
      } catch (err) {
        setError(
          err instanceof Error ? err.message : "Failed to load coverage",
        );
      } finally {
        setLoading(false);
      }
    }
    load();
  }, [campaignId]);

  if (loading) return <p>Loading coverage data...</p>;
  if (error) return <p style={{ color: "#d63031" }}>Error: {error}</p>;
  if (coverage.length === 0)
    return <p style={{ color: "#636e72" }}>No account coverage data yet.</p>;

  // Find max count for color scaling
  const maxCount = Math.max(
    1,
    ...coverage.flatMap((c) => [
      ...Object.values(c.contacts_by_seniority),
      ...Object.values(c.contacts_by_department),
    ]),
  );

  return (
    <div style={{ overflowX: "auto" }}>
      <h4 style={{ fontSize: 14, fontWeight: 600, marginBottom: 8 }}>
        Contacts by Seniority
      </h4>
      <table style={tableStyle}>
        <thead>
          <tr>
            <th style={thStyle}>Account</th>
            {SENIORITY_LABELS.map((s) => (
              <th key={s} style={{ ...thStyle, textAlign: "center" }}>
                {s}
              </th>
            ))}
            <th style={{ ...thStyle, textAlign: "center" }}>Total</th>
          </tr>
        </thead>
        <tbody>
          {coverage.map((c) => (
            <tr key={c.account.id}>
              <td style={tdStyle}>{c.account.name}</td>
              {SENIORITY_LABELS.map((s) => {
                const count = c.contacts_by_seniority[s] ?? 0;
                return (
                  <td key={s} style={{ ...tdStyle, textAlign: "center" }}>
                    <HeatCell count={count} max={maxCount} />
                  </td>
                );
              })}
              <td
                style={{
                  ...tdStyle,
                  textAlign: "center",
                  fontWeight: 700,
                }}
              >
                {c.total_contacts}
              </td>
            </tr>
          ))}
        </tbody>
      </table>

      <h4
        style={{ fontSize: 14, fontWeight: 600, marginTop: 20, marginBottom: 8 }}
      >
        Contacts by Department
      </h4>
      <table style={tableStyle}>
        <thead>
          <tr>
            <th style={thStyle}>Account</th>
            {DEPARTMENT_LABELS.map((d) => (
              <th key={d} style={{ ...thStyle, textAlign: "center" }}>
                {d}
              </th>
            ))}
            <th style={{ ...thStyle, textAlign: "center" }}>Total</th>
          </tr>
        </thead>
        <tbody>
          {coverage.map((c) => (
            <tr key={c.account.id}>
              <td style={tdStyle}>{c.account.name}</td>
              {DEPARTMENT_LABELS.map((d) => {
                const count = c.contacts_by_department[d] ?? 0;
                return (
                  <td key={d} style={{ ...tdStyle, textAlign: "center" }}>
                    <HeatCell count={count} max={maxCount} />
                  </td>
                );
              })}
              <td
                style={{
                  ...tdStyle,
                  textAlign: "center",
                  fontWeight: 700,
                }}
              >
                {c.total_contacts}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function HeatCell({ count, max }: { count: number; max: number }) {
  if (count === 0) {
    return (
      <span style={{ color: "#b2bec3", fontSize: 13 }}>0</span>
    );
  }

  const intensity = Math.round((count / max) * 255);
  const bg = `rgba(9, 132, 227, ${(intensity / 255) * 0.6 + 0.1})`;

  return (
    <span
      style={{
        display: "inline-block",
        width: 36,
        height: 28,
        lineHeight: "28px",
        borderRadius: 4,
        background: bg,
        color: intensity > 128 ? "#fff" : "#2d3436",
        fontSize: 13,
        fontWeight: 600,
        textAlign: "center",
      }}
    >
      {count}
    </span>
  );
}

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
};
