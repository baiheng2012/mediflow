import { useState } from "react";
import { api } from "../api.js";
import { RiskView } from "./Health.jsx";

// [field, label, placeholder]
const FIELDS = [
  ["fpg", "Fasting glucose (mg/dL)", "150"],
  ["hba1c", "HbA1c (%)", "7.2"],
  ["bmi", "BMI (kg/m²)", "31"],
  ["sbp", "Systolic BP (mmHg)", "140"],
  ["dbp", "Diastolic BP (mmHg)", "90"],
  ["total_chol", "Total cholesterol (mg/dL)", "220"],
];

export default function Calculator() {
  const [vals, setVals] = useState({});
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");

  async function submit(e) {
    e.preventDefault();
    setError(""); setResult(null);
    // Send only the filled fields; the model handles missing values natively
    const body = Object.fromEntries(Object.entries(vals).filter(([, v]) => v !== "").map(([k, v]) => [k, Number(v)]));
    try { setResult(await api("/api/risk/predict", { method: "POST", body })); }
    catch (err) { setError(err.message); }
  }

  return (
    <div className="stack">
      <form className="card" onSubmit={submit}>
        <h2>Risk calculator</h2>
        <p className="muted small">Fill at least two values. Empty fields are treated as missing. Nothing is stored.</p>
        <div className="grid">
          {FIELDS.map(([k, label, ph]) => (
            <label key={k}>{label}
              <input type="number" step="any" placeholder={ph} value={vals[k] ?? ""} onChange={(e) => setVals({ ...vals, [k]: e.target.value })} />
            </label>
          ))}
        </div>
        <button type="submit">Calculate</button>
        {error && <div className="alert error">{error}</div>}
      </form>
      {result && <section className="card"><RiskView risk={result} /></section>}
    </div>
  );
}
