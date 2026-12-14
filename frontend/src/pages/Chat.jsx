import { useEffect, useRef, useState } from "react";
import { api } from "../api.js";

export default function Chat() {
  const [messages, setMessages] = useState([
    { role: "bot", text: "Hello! Describe your symptoms and I can suggest a department and help you book. (Replies are generated in Chinese.)" },
  ]);
  const [input, setInput] = useState("");
  const [sessionId, setSessionId] = useState(null);
  const [busy, setBusy] = useState(false);
  const [pending, setPending] = useState(false);   // backend is waiting for the user to confirm a booking
  const endRef = useRef(null);

  useEffect(() => { endRef.current?.scrollIntoView({ behavior: "smooth" }); }, [messages, busy]);

  async function send(text) {
    const msg = text.trim();
    if (!msg || busy) return;
    setMessages((m) => [...m, { role: "user", text: msg }]);
    setInput(""); setBusy(true);
    try {
      const res = await api("/api/triage/chat", { method: "POST", body: { message: msg, session_id: sessionId } });
      setSessionId(res.session_id);
      setPending(res.awaiting_confirmation);
      setMessages((m) => [...m, { role: "bot", text: res.reply, emergency: res.emergency, tools: res.tool_calls.map((t) => t.name) }]);
    } catch (err) {
      setMessages((m) => [...m, { role: "bot", text: err.message, error: true }]);
    } finally {
      setBusy(false);
    }
  }

  function reset() {
    if (sessionId) api(`/api/triage/sessions/${sessionId}`, { method: "DELETE" }).catch(() => {});
    setSessionId(null); setPending(false);
    setMessages([{ role: "bot", text: "New conversation started." }]);
  }

  return (
    <div className="chat">
      <div className="chat-log">
        {messages.map((m, i) => (
          <div key={i} className={`bubble ${m.role} ${m.emergency ? "emergency" : ""} ${m.error ? "error" : ""}`}>
            {m.text.split("\n").map((line, j) => <div key={j}>{line}</div>)}
            {m.tools?.length > 0 && <div className="tools">tools: {m.tools.join(", ")}</div>}
          </div>
        ))}
        {busy && <div className="bubble bot muted">Thinking... (the first reply can take several seconds)</div>}
        <div ref={endRef} />
      </div>

      {pending && (
        <div className="row confirm">
          <span>Booking waiting for confirmation:</span>
          <button onClick={() => send("确认")}>Confirm</button>
          <button className="ghost" onClick={() => send("取消")}>Cancel</button>
        </div>
      )}

      <form className="row" onSubmit={(e) => { e.preventDefault(); send(input); }}>
        <input value={input} onChange={(e) => setInput(e.target.value)} placeholder="Describe your symptoms..." maxLength={1000} disabled={busy} />
        <button type="submit" disabled={busy || !input.trim()}>Send</button>
        <button type="button" className="ghost" onClick={reset}>New chat</button>
      </form>
    </div>
  );
}
