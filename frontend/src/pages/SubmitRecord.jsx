import { useEffect, useRef, useState } from "react";
import { api } from "../api.js";

const SAMPLE = "患者男，58岁。主诉：口干多饮、乏力3个月。既往2型糖尿病病史5年。今日测空腹血糖9.6mmol/L，糖化血红蛋白8.1%，血压148/92mmHg，体重82kg，身高170cm。诊断：2型糖尿病，高血压。处理：二甲双胍0.5g每日两次口服。无发热，无胸痛。";

export default function SubmitRecord() {
  const [patientId, setPatientId] = useState("");
  const [content, setContent] = useState("");
  const [record, setRecord] = useState(null);      // latest known state of the submitted record
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const timer = useRef(null);

  useEffect(() => () => clearTimeout(timer.current), []);   // stop polling on unmount

  // Extraction is asynchronous (Kafka + LLM): poll every 3 s until PENDING ends, up to ~3 minutes
  function poll(id, tries = 0) {
    timer.current = setTimeout(async () => {
      try {
        const r = await api(`/api/records/${id}`);
        setRecord(r);
        if (r.status === "PENDING" && tries < 60) poll(id, tries + 1);
      } catch (e) { setError(e.message); }
    }, 3000);
  }

  async function submit(e) {
    e.preventDefault();
    clearTimeout(timer.current);
    setError(""); setRecord(null); setBusy(true);
    try {
      const r = await api("/api/records", { method: "POST", body: { patientId: Number(patientId), content } });
      setRecord(r);
      poll(r.id);
    } catch (err) { setError(err.message); }
    finally { setBusy(false); }
  }

  return (
    <div className="stack">
      <form className="card" onSubmit={submit}>
        <h2>Submit a clinical note</h2>
        <p className="muted small">Free text is extracted into FHIR resources asynchronously (Kafka + local LLM). Notes can be in Chinese.</p>
        <label>Patient ID
          <input type="number" min="1" value={patientId} onChange={(e) => setPatientId(e.target.value)} required placeholder="e.g. 3" />
        </label>
        <label>Note
          <textarea rows={7} value={content} onChange={(e) => setContent(e.target.value)} required maxLength={5000} />
        </label>
        <div className="row">
          <button type="submit" disabled={busy}>Submit</button>
          <button type="button" className="ghost" onClick={() => setContent(SAMPLE)}>Insert sample</button>
        </div>
        {error && <div className="alert error">{error}</div>}
      </form>

      {record && (
        <section className="card">
          <h2>Record #{record.id} <span className={`badge status ${record.status}`}>{record.status}</span></h2>
          {record.status === "PENDING" && <p className="muted">Extracting... this page refreshes automatically.</p>}
          {record.status === "FAILED" && <div className="alert error">{record.failureReason}</div>}
          {record.status === "PROCESSED" && (
            <table>
              <thead><tr><th>Type</th><th>Category</th><th>Item</th><th>Code</th><th>Value</th></tr></thead>
              <tbody>
                {record.items.map((it, i) => (
                  <tr key={i}>
                    <td>{it.resourceType}</td><td>{it.category}</td><td>{it.display}</td>
                    <td>{it.code ?? "-"}</td><td>{it.value != null ? `${it.value} ${it.unit ?? ""}` : ""}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </section>
      )}
    </div>
  );
}
