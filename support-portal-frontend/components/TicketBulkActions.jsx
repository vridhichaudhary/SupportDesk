"use client";
import { useEffect, useState } from "react";
import api from "@/utils/axiosInstance";

const statuses = ["NEW", "OPEN", "ASSIGNED", "PENDING_CUSTOMER", "PENDING_INTERNAL", "RESOLVED", "CLOSED", "REOPENED", "CANCELLED"];

export default function TicketBulkActions({ selected, onApplied, onBusyChange, onClear }) {
  const [action, setAction] = useState("status");
  const [target, setTarget] = useState("");
  const [agents, setAgents] = useState([]);
  const [teams, setTeams] = useState([]);
  const [optionsFailed, setOptionsFailed] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [results, setResults] = useState([]);
  async function loadOptions() {
    try {
      const [staff, groups] = await Promise.all([api.get("/tickets/collaborators"), api.get("/tickets/assignment-teams")]);
      setAgents(staff.data); setTeams(groups.data); setOptionsFailed(false);
    } catch { setOptionsFailed(true); }
  }
  useEffect(() => { loadOptions(); }, []);
  async function apply(event) {
    event.preventDefault();
    if (busy || !target || !selected.length) return;
    const snapshot = [...selected];
    setBusy(true); onBusyChange(true); setError(""); setResults([]);
    const body = {ticket_ids:snapshot.map(ticket => ticket.id)};
    let path = "/tickets/bulk/status";
    if (action === "status") body.status = target;
    else { path = "/tickets/bulk/assign"; body[action === "agent" ? "assigned_user_id" : "assigned_team_id"] = target === "unassign" ? null : target; }
    try {
      const res = await api.post(path, body);
      const outcomes = res.data.results;
      setResults(outcomes.map(item => ({...item, label:snapshot.find(ticket => ticket.id === item.ticket_id)?.ticket_number || item.ticket_id})));
      await onApplied();
    } catch (err) {
      setError(err.response?.status === 403 ? "You do not have permission for bulk edits." : "The request did not return results. Refresh tickets before retrying; some changes may have completed.");
    } finally { setBusy(false); onBusyChange(false); }
  }
  const options = action === "status" ? statuses.map(value => ({id:value, name:value.replaceAll("_", " ")})) : action === "agent" ? agents : teams;
  return <section className="bg-white border rounded-xl p-4 space-y-3" aria-label="Bulk ticket actions">
    <h2 className="text-sm font-semibold">Bulk actions · {selected.length} selected on this page</h2>
    <p className="text-xs text-stone-500">Each ticket is checked separately. Invalid transitions or unavailable targets are reported below. Assignment changes preserve the other assignment field.</p>
    <form className="flex flex-wrap gap-2" onSubmit={apply}>
      <select aria-label="Bulk action" disabled={busy} value={action} onChange={e => {setAction(e.target.value);setTarget("");}} className="border rounded p-2 text-sm">
        <option value="status">Change status</option><option value="agent">Assign agent</option><option value="team">Assign team</option>
      </select>
      <select aria-label="Bulk action target" required disabled={busy || (optionsFailed && action !== "status")} value={target} onChange={e => setTarget(e.target.value)} className="border rounded p-2 text-sm">
        <option value="">Choose a target</option>
        {action !== "status" && <option value="unassign">Unassign {action} only</option>}
        {options.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}
      </select>
      <button disabled={busy || !selected.length || !target || (optionsFailed && action !== "status")} className="border rounded p-2 text-sm">{busy ? "Applying…" : `Apply to ${selected.length} tickets`}</button>
      <button type="button" disabled={busy || !selected.length} onClick={onClear} className="text-sm underline">Clear selection</button>
    </form>
    {optionsFailed && <p className="text-xs" role="alert">Could not load assignment choices. <button onClick={loadOptions}>Retry choices</button></p>}
    {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
    {results.length > 0 && <div role="status" className="text-sm">
      <p>{results.filter(item => item.success).length} succeeded · {results.filter(item => !item.success).length} failed</p>
      <ul className="max-h-48 overflow-auto">{results.map(item => <li key={item.ticket_id}>{item.label}: {item.success ? "Updated" : item.error || "Could not update"}</li>)}</ul>
    </div>}
  </section>;
}
