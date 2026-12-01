"use client";
import { useCallback, useEffect, useState } from "react";
import api from "@/utils/axiosInstance";

export default function TicketRoutingDecision({ ticketId }) {
  const [decision, setDecision] = useState(null);
  const [state, setState] = useState("loading");
  const load = useCallback(async () => {
    setState("loading");
    try {
      const response = await api.get("/routing/decisions", {params:{ticket_id:ticketId, limit:1}});
      setDecision(response.data[0] || null); setState("ready");
    } catch { setState("error"); }
  }, [ticketId]);
  useEffect(() => { load(); }, [load]);
  return <section className="border rounded-xl bg-white p-4 text-xs space-y-2">
    <h2 className="font-semibold text-sm">Recorded routing decision</h2>
    {state === "loading" && <p role="status">Loading routing history…</p>}
    {state === "error" && <p role="alert">Routing history is unavailable. <button onClick={load}>Retry</button></p>}
    {state === "ready" && !decision && <p>No routing decision recorded for this ticket.</p>}
    {state === "ready" && decision && <>
      <p>{new Date(decision.created_at).toLocaleString()}</p>
      <dl><dt>Suggested category</dt><dd>{decision.predicted_category || "Unavailable"}</dd>
        <dt>Suggested priority</dt><dd>{decision.predicted_priority || "Unavailable"}</dd>
        <dt>Suggested SLA</dt><dd>{decision.suggested_sla_hours == null ? "Not set" : `${decision.suggested_sla_hours} hours`}</dd></dl>
      <p className="whitespace-pre-wrap">{decision.reasoning || "No explanation recorded."}</p>
    </>}
  </section>;
}
