"use client";
import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import api from "@/utils/axiosInstance";

export default function TicketConnections({ ticketId }) {
  const [links, setLinks] = useState([]);
  const [similar, setSimilar] = useState([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(true);
  const load = useCallback(async () => {
    setBusy(true);
    try {
      const [linked, matches] = await Promise.all([
        api.get(`/tickets/${ticketId}/links`), api.get(`/tickets/${ticketId}/similar`),
      ]);
      setLinks(linked.data);
      setSimilar(matches.data.items);
      setError("");
    } catch { setError("Could not load ticket connections."); }
    finally { setBusy(false); }
  }, [ticketId]);
  useEffect(() => { load(); }, [load]);
  async function change(path, method, body) {
    setBusy(true);
    try { await api[method](path, body); await load(); }
    catch { setError("Could not update this connection. Check your permissions and retry."); setBusy(false); }
  }
  return <section className="bg-white border border-stone-200 rounded-xl p-4 space-y-3">
    <h2 className="font-semibold text-sm">Ticket connections</h2>
    {error && <p role="alert" className="text-sm text-red-700">{error} <button onClick={load}>Retry</button></p>}
    {busy && <p role="status" className="text-xs">Loading…</p>}
    {!busy && !links.length && <p className="text-xs text-stone-500">No linked tickets.</p>}
    {links.map(item => <div key={item.id} className="flex gap-2 items-center text-xs">
      <Link href={`/admin/tickets/${item.ticket_id}`} className="underline flex-1">{item.ticket_number}: {item.subject}</Link>
      <span>{item.link_type}</span>
      <button disabled={busy} aria-label={`Remove link to ${item.ticket_number}`} onClick={() => change(`/tickets/${ticketId}/links/${item.id}`, "delete")}>Remove</button>
    </div>)}
    <h3 className="font-semibold text-xs">Similar subjects</h3>
    <p className="text-xs text-stone-500">Keyword matches for review. Linking never merges tickets.</p>
    {similar.map(item => <div key={item.id} className="space-y-1 text-xs border-t pt-2">
      <Link href={`/admin/tickets/${item.id}`} className="underline">{item.ticket_number}: {item.subject}</Link>
      {!links.some(link => link.ticket_id === item.id) && <div className="flex gap-3">
        {["related", "duplicate"].map(type => <button key={type} disabled={busy} onClick={() => change(`/tickets/${ticketId}/links`, "post", {target_ticket_id:item.id, link_type:type})}>Link as {type}</button>)}
      </div>}
    </div>)}
  </section>;
}
