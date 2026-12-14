import { useEffect, useState } from "react";
import { clearAuth, getAuth, setAuth, setUnauthorizedHandler } from "./api.js";
import Login from "./pages/Login.jsx";
import Chat from "./pages/Chat.jsx";
import Appointments from "./pages/Appointments.jsx";
import Health from "./pages/Health.jsx";
import SubmitRecord from "./pages/SubmitRecord.jsx";
import Calculator from "./pages/Calculator.jsx";

// Tabs per role. Patients see their own data; doctors/admins work with any patient.
const PATIENT_TABS = [
  ["chat", "Triage Chat"],
  ["appointments", "My Appointments"],
  ["health", "My Health"],
];
const STAFF_TABS = [
  ["record", "Submit Record"],
  ["lookup", "Patient Lookup"],
  ["calculator", "Risk Calculator"],
];

export default function App() {
  const [auth, setAuthState] = useState(getAuth());
  const [tab, setTab] = useState(null);
  const [notice, setNotice] = useState("");

  const logout = () => { clearAuth(); setAuthState(null); setTab(null); };

  // A 401 from any request returns the user to the login page
  useEffect(() => {
    setUnauthorizedHandler(() => { setAuthState(null); setTab(null); setNotice("Session expired. Please sign in again."); });
  }, []);

  if (!auth) {
    return <Login notice={notice} onLogin={(a) => { setAuth(a); setAuthState(a); setNotice(""); }} />;
  }

  const isStaff = auth.user.role === "DOCTOR" || auth.user.role === "ADMIN";
  const tabs = isStaff ? STAFF_TABS : PATIENT_TABS;
  const current = tab ?? tabs[0][0];

  return (
    <div className="app">
      <header className="topbar">
        <h1>MediFlow</h1>
        <nav>
          {tabs.map(([key, label]) => (
            <button key={key} className={current === key ? "tab active" : "tab"} onClick={() => setTab(key)}>
              {label}
            </button>
          ))}
        </nav>
        <div className="user">
          <span>{auth.user.username} <em className="badge">{auth.user.role}</em></span>
          <button className="ghost" onClick={logout}>Sign out</button>
        </div>
      </header>

      <main>
        {current === "chat" && <Chat />}
        {current === "appointments" && <Appointments />}
        {current === "health" && <Health patientId={auth.user.id} />}
        {current === "record" && <SubmitRecord />}
        {current === "lookup" && <Lookup />}
        {current === "calculator" && <Calculator />}
      </main>

      <footer>Educational demo. Synthetic data only. Not for real clinical use.</footer>
    </div>
  );
}

// Staff look up any patient by numeric ID (the Health view is reused)
function Lookup() {
  const [input, setInput] = useState("");
  const [pid, setPid] = useState(null);
  return (
    <div>
      <form className="row" onSubmit={(e) => { e.preventDefault(); if (input) setPid(Number(input)); }}>
        <input type="number" min="1" placeholder="Patient ID (e.g. 3)" value={input} onChange={(e) => setInput(e.target.value)} />
        <button type="submit">Look up</button>
      </form>
      {pid && <Health key={pid} patientId={pid} />}
    </div>
  );
}
