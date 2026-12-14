import { useEffect, useState } from "react";
import { api } from "../api.js";

// Shared by "My Health" (patient) and "Patient Lookup" (staff)
export default function Health({ patientId }) {
  const [risk, setRisk] = useState(undefined);     // undefined = loading, null = none yet
  const [timeline, setTimeline] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    let alive = true;
    (async () => {
      try {
        const t = await api(`/api/patients/${patientId}/timeline`);
        if (alive) setTimeline(t);
        try {
          const r = await api(`/api/risk/patients/${patientId}/latest`);
          if (alive) setRisk(r);
        } catch (e) {
          if (e.status === 404 && alive) setRisk(null);   // no assessment yet is not an error
          else throw e;
        }
      } catch (e) { if (alive) setError(e.message); }
    })();
    return () => { alive = false; };   // avoid setting state after unmount
  }, [patientId]);

  if (error) return <div className="alert error">{error}</div>;

  return (
    <div className="stack">
      <section className="card">
        <h2>Diabetes risk (patient #{patientId})</h2>
        {risk === undefined && <p className="muted">Loading...</p>}
        {risk === null && <p className="muted">No assessment yet. It is generated after a record with enough lab values is processed.</p>}
        {risk && <RiskView risk={risk} />}
      </section>

      <section className="card">
        <h2>Health timeline</h2>
        {!timeline && <p className="muted">Loading...</p>}
        {timeline?.length === 0 && <p className="muted">No structured data yet.</p>}
        {timeline?.length > 0 && (
          <table>
            <thead><tr><th>Date</th><th>Type</th><th>Item</th><th>Value</th></tr></thead>
            <tbody>
              {timeline.map((t, i) => (
                <tr key={i}>
                  <td>{new Date(t.effectiveAt).toLocaleDateString()}</td>
                  <td><span className="badge">{t.category}</span></td>
                  <td>{t.display}{t.code && <span className="muted small"> ({t.code})</span>}</td>
                  <td>{t.value != null ? `${t.value} ${t.unit ?? ""}` : ""}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
    </div>
  );
}

// Exported so the Risk Calculator can reuse it
export function RiskView({ risk }) {
  const pct = Math.round(risk.probability * 1000) / 10;
  const maxAbs = Math.max(...risk.top_factors.map((f) => Math.abs(f.contribution)), 0.01);
  return (
    <>
      <div className="risk-head">
        <div className={`risk-score ${risk.risk_level}`}>{pct}%</div>
        <div>
          <span className={`badge level ${risk.risk_level}`}>{risk.risk_level.toUpperCase()}</span>
          <div className="muted small">model {risk.model_version}</div>
        </div>
      </div>
      <h3>Top contributing factors</h3>
      {risk.top_factors.map((f) => (
        <div className="factor" key={f.feature}>
          <div className="factor-label">{f.label}: {f.value} {f.unit}</div>
          <div className="bar-wrap">
            <div className={`bar ${f.direction}`} style={{ width: `${(Math.abs(f.contribution) / maxAbs) * 100}%` }} />
          </div>
          <div className="small muted">{f.direction === "increase" ? "raises" : "lowers"} risk ({f.contribution > 0 ? "+" : ""}{f.contribution})</div>
        </div>
      ))}
      {risk.missing?.length > 0 && <p className="muted small">Not available: {risk.missing.join(", ")}</p>}
      {risk.disclaimer && <p className="alert warn small">{risk.disclaimer}</p>}
    </>
  );
}
