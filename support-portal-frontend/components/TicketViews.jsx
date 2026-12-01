"use client";
import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import api from "@/utils/axiosInstance";

export default function TicketViews({ filters, onApply }) {
  const [views, setViews] = useState([]);
  const [mentions, setMentions] = useState([]);
  const [name, setName] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const load = useCallback(async () => {
    setBusy(true);
    try {
      const [saved, inbox] = await Promise.all([api.get("/tickets/saved-filters"), api.get("/tickets/mentions")]);
      setViews(saved.data); setMentions(inbox.data); setError("");
    } catch { setError("Could not load saved views and mentions."); }
    finally { setBusy(false); }
  }, []);
  useEffect(() => { load(); }, [load]);
  async function save(event) {
    event.preventDefault(); setBusy(true);
    try { await api.post("/tickets/saved-filters", { name: name.trim(), filters }); setName(""); await load(); }
    catch { setError("Could not save this view. Use a unique name and retry."); setBusy(false); }
  }
  async function remove(id) {
    setBusy(true);
    try { await api.delete(`/tickets/saved-filters/${id}`); await load(); }
    catch { setError("Could not delete this view."); setBusy(false); }
  }
  return <section className="bg-white border rounded-xl p-4 space-y-3">
    <h2 className="text-sm font-semibold">Your ticket views</h2>
    {error && <p role="alert" className="text-sm text-red-700">{error} <button onClick={load}>Retry</button></p>}
    <form onSubmit={save} className="flex flex-wrap gap-2">
      <input aria-label="Saved view name" required maxLength={80} value={name} onChange={e => setName(e.target.value)} placeholder="Name this view" className="border rounded p-2 text-sm" />
      <button disabled={busy || !name.trim()} className="border rounded p-2 text-sm">Save current filters</button>
    </form>
    <div className="flex flex-wrap gap-2">{views.map(view => <span key={view.id} className="border rounded p-2 text-xs">
      <button disabled={busy} onClick={() => onApply(view.filters_json)}>{view.name}</button>
      <button disabled={busy} aria-label={`Delete view ${view.name}`} onClick={() => remove(view.id)} className="ml-3">×</button>
    </span>)}</div>
    {!busy && !views.length && <p className="text-xs text-stone-500">No saved views yet.</p>}
    <details><summary className="text-sm cursor-pointer">Your mentions ({mentions.length}{mentions.length === 50 ? "+" : ""})</summary>
      <button onClick={load} disabled={busy} className="text-xs underline">Refresh mentions</button>
      {!mentions.length && <p className="text-xs">No recent mentions.</p>}
      {mentions.map(item => <article key={item.id} className="border-t py-2 text-sm">
        <Link className="underline" href={`/admin/tickets/${item.ticket_id}`}>{item.ticket_number}: {item.subject}</Link>
        <p className="whitespace-pre-wrap">{item.body}</p>
      </article>)}
    </details>
  </section>;
}
