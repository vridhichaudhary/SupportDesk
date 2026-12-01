"use client";
import { useState } from "react";
import api from "@/utils/axiosInstance";

export default function TicketAssignment({ ticketId, onUpdated }) {
  const [open, setOpen] = useState(false);
  const [agents, setAgents] = useState([]);
  const [teams, setTeams] = useState([]);
  const [agent, setAgent] = useState("keep");
  const [team, setTeam] = useState("keep");
  const [busy, setBusy] = useState(false);
  const [loaded, setLoaded] = useState(false);
  const [error, setError] = useState("");
  async function load() {
    setOpen(true); setBusy(true); setError("");
    try {
      const [people, groups] = await Promise.all([api.get("/tickets/collaborators"), api.get("/tickets/assignment-teams")]);
      setAgents(people.data); setTeams(groups.data); setLoaded(true);
    } catch { setError("Could not load assignment choices."); }
    finally { setBusy(false); }
  }
  async function save(event) {
    event.preventDefault(); setBusy(true); setError("");
    const body = {};
    if (agent !== "keep") body.assigned_user_id = agent === "unassign" ? null : agent;
    if (team !== "keep") body.assigned_team_id = team === "unassign" ? null : team;
    try { await api.post(`/tickets/${ticketId}/assign`, body); await onUpdated(); setOpen(false); }
    catch { setError("Assignment could not be saved. Check permissions and retry."); }
    finally { setBusy(false); }
  }
  return <div className="space-y-2 text-xs">
    <button type="button" onClick={load} disabled={busy} className="border rounded px-3 py-2 w-full">Change assignment</button>
    {open && <form onSubmit={save} className="space-y-2">
      <p>Only selected assignment fields change. Other assignments are preserved.</p>
      <label className="block">Agent<select className="block w-full border rounded p-2" value={agent} onChange={e => setAgent(e.target.value)} disabled={busy || !loaded}>
        <option value="keep">Keep current agent</option><option value="unassign">Unassign agent</option>
        {agents.map(person => <option key={person.id} value={person.id}>{person.name}</option>)}
      </select></label>
      <label className="block">Team<select className="block w-full border rounded p-2" value={team} onChange={e => setTeam(e.target.value)} disabled={busy || !loaded}>
        <option value="keep">Keep current team</option><option value="unassign">Unassign team</option>
        {teams.map(group => <option key={group.id} value={group.id}>{group.name}</option>)}
      </select></label>
      <button disabled={busy || !loaded || (agent === "keep" && team === "keep")} className="border rounded p-2">{busy ? "Saving…" : "Save assignment"}</button>
      <button type="button" disabled={busy} onClick={() => setOpen(false)} className="ml-2 underline">Cancel</button>
      {error && <p role="alert" className="text-red-700">{error}</p>}
    </form>}
  </div>;
}
