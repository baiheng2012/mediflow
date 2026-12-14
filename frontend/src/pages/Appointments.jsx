import { useCallback, useEffect, useState } from "react";
import { api } from "../api.js";

export default function Appointments() {
  const [items, setItems] = useState(null);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    try { setItems(await api("/api/appointments")); setError(""); }
    catch (e) { setError(e.message); }
  }, []);
  useEffect(() => { load(); }, [load]);

  async function cancel(id) {
    if (!window.confirm("Cancel this appointment?")) return;
    try { await api(`/api/appointments/${id}`, { method: "DELETE" }); load(); }
    catch (e) { setError(e.message); }
  }

  if (error) return <div className="alert error">{error}</div>;
  if (!items) return <p className="muted">Loading...</p>;
  if (items.length === 0) return <p className="muted">No appointments yet. Use Triage Chat to book one.</p>;

  return (
    <table>
      <thead><tr><th>ID</th><th>Schedule</th><th>Status</th><th>Booked at</th><th></th></tr></thead>
      <tbody>
        {items.map((a) => (
          <tr key={a.id}>
            <td>{a.id}</td>
            <td>#{a.scheduleId}</td>
            <td><span className={`badge ${a.status === "BOOKED" ? "ok" : "off"}`}>{a.status}</span></td>
            <td>{new Date(a.createdAt).toLocaleString()}</td>
            <td>{a.status === "BOOKED" && <button className="ghost" onClick={() => cancel(a.id)}>Cancel</button>}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
