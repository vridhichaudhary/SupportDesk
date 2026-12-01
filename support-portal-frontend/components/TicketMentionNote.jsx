"use client";
import { useEffect, useState } from "react";
import api from "@/utils/axiosInstance";

export default function TicketMentionNote({ ticketId, onCreated }) {
  const [staff, setStaff] = useState([]);
  const [targets, setTargets] = useState([]);
  const [body, setBody] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [failed, setFailed] = useState(false);
  async function load() {
    try { const res = await api.get("/tickets/collaborators"); setStaff(res.data); setFailed(false); }
    catch { setFailed(true); }
  }
  useEffect(() => { load(); }, []);
  async function submit(event) {
    event.preventDefault(); setBusy(true); setMessage("");
    try {
      await api.post(`/tickets/${ticketId}/mention-note`, {body: body.trim(), user_ids:targets});
      setBody(""); setTargets([]); setMessage("Internal note added. Mentioned staff can find it in their inbox.");
      await onCreated();
    } catch { setMessage("Could not add the note. Check your permissions and retry."); }
    finally { setBusy(false); }
  }
  return <form onSubmit={submit} className="bg-white border rounded-xl p-4 space-y-3">
    <h2 className="font-semibold text-sm">Mention staff in an internal note</h2>
    <p className="text-xs text-stone-500">Visible to staff only. Select up to 20 colleagues.</p>
    {failed && <p role="alert" className="text-sm">Could not load colleagues. <button type="button" onClick={load}>Retry</button></p>}
    <label className="block text-xs">Colleagues
      <select multiple value={targets} onChange={e => setTargets(Array.from(e.target.selectedOptions, x => x.value))} className="block w-full border rounded p-2" disabled={busy}>
        {staff.map(person => <option key={person.id} value={person.id}>{person.name}</option>)}
      </select>
    </label>
    <label className="block text-xs">Internal note
      <textarea required maxLength={20000} value={body} onChange={e => setBody(e.target.value)} className="block w-full border rounded p-2" disabled={busy} />
    </label>
    <button disabled={busy || !targets.length || targets.length > 20 || !body.trim()} className="border rounded p-2 text-sm">{busy ? "Adding…" : "Add internal note"}</button>
    {message && <p role="status" className="text-sm">{message}</p>}
  </form>;
}
