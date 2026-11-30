"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { Activity, AlertCircle, ArrowDownToLine, ArrowUpRight, CheckCircle2, Clock, Inbox, Loader2, RefreshCw, ShieldCheck, Sparkles, Ticket, Users } from "lucide-react";
import { Area, AreaChart, Bar, BarChart, CartesianGrid, Cell, Legend, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import api from "@/utils/axiosInstance";

/** @typedef {import("@/types/analytics").SupportOverview} SupportOverview */
const panel = "rounded-xl border border-slate-200 bg-white";
const priorityColors = { LOW: "#94a3b8", MEDIUM: "#3b82f6", HIGH: "#f59e0b", URGENT: "#f97316", CRITICAL: "#ef4444" };
const readable = (text) => text.toLowerCase().replaceAll("_", " ");
const number = (value) => value == null ? "—" : value.toLocaleString();
const percent = (value) => value == null ? "—" : `${value.toLocaleString(undefined, { maximumFractionDigits: 1 })}%`;
const duration = (minutes) => minutes == null ? "—" : minutes >= 60 ? `${(minutes / 60).toLocaleString(undefined, { maximumFractionDigits: 1 })}h` : `${minutes.toLocaleString(undefined, { maximumFractionDigits: 1 })}m`;
const dateTime = (date) => new Date(date).toLocaleString(undefined, { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit", timeZone: "UTC" });

function Metric({ label, value, detail, icon: Icon, warning }) {
  return <div className={`${panel} p-4`}>
    <div className="mb-3 flex items-center justify-between gap-2"><span className="text-xs font-medium text-slate-500">{label}</span><Icon className={`h-4 w-4 ${warning ? "text-amber-500" : "text-slate-400"}`} /></div>
    <p className="text-2xl font-semibold tracking-tight text-slate-900">{value}</p>
    <p className="mt-1.5 text-[11px] leading-4 text-slate-500">{detail}</p>
  </div>;
}

function Empty({ children }) {
  return <div className="flex min-h-40 items-center justify-center px-6 text-center text-sm text-slate-400">{children}</div>;
}

function Workload({ title, items }) {
  const max = Math.max(1, ...items.map((item) => item.count));
  return <section className={panel}>
    <div className="border-b border-slate-100 px-5 py-4"><h2 className="text-sm font-semibold text-slate-900">{title}</h2><p className="mt-1 text-xs text-slate-500">Current active tickets · top 10</p></div>
    {items.length ? <ul className="space-y-4 p-5">{items.map((item) => <li key={item.id || "unassigned"}>
      <div className="mb-1.5 flex justify-between gap-3 text-xs"><span className="truncate font-medium text-slate-600">{item.name}</span><span className="text-slate-500">{number(item.count)}</span></div>
      <div className="h-1.5 overflow-hidden rounded-full bg-slate-100"><div className="h-full rounded-full bg-blue-500" style={{ width: `${item.count / max * 100}%` }} /></div>
    </li>)}</ul> : <Empty>No active assignments.</Empty>}
  </section>;
}

export default function SupportOverview() {
  const [days, setDays] = useState(30);
  /** @type {[SupportOverview | null, Function]} */
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [exportError, setExportError] = useState("");
  const [exporting, setExporting] = useState(false);
  const [refresh, setRefresh] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setError("");
    api.get("/analytics/overview", { params: { days }, signal: controller.signal })
      .then((response) => { if (!controller.signal.aborted) setData(response.data); })
      .catch(() => { if (!controller.signal.aborted) setError("Support analytics could not be loaded. Please try again."); })
      .finally(() => { if (!controller.signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, [days, refresh]);

  async function exportReport() {
    setExporting(true);
    setExportError("");
    try {
      const response = await api.get("/analytics/export", { params: { type: "overview", days }, responseType: "blob" });
      const url = URL.createObjectURL(response.data);
      const link = document.createElement("a");
      link.href = url;
      link.download = `supportdesk_${days}d.csv`;
      document.body.appendChild(link);
      link.click();
      link.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch { setExportError("The report could not be exported. Please try again."); }
    finally { setExporting(false); }
  }

  return <div className="mx-auto max-w-7xl space-y-5" aria-busy={loading}>
    <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
      <div><div className="mb-1 flex items-center gap-2 text-xs text-slate-500"><Activity className="h-3.5 w-3.5 text-blue-600" />Support operations</div><h1 className="text-xl font-semibold tracking-tight text-slate-900">{data?.scope === "personal" ? "My overview" : "Workspace overview"}</h1><p className="mt-1 text-xs text-slate-500">{data?.scope === "personal" ? "Metrics for tickets currently assigned to you." : "Ticket health, service performance and team workload."}</p></div>
      <div className="flex flex-wrap items-center gap-2">
        <label className="sr-only" htmlFor="overview-period">Reporting period</label>
        <select id="overview-period" value={days} onChange={(event) => setDays(Number(event.target.value))} className="h-9 rounded-lg border border-slate-200 bg-white px-3 text-xs font-medium text-slate-600">
          <option value={7}>Last 7 days</option><option value={30}>Last 30 days</option><option value={90}>Last 90 days</option>
        </select>
        <button type="button" onClick={() => setRefresh((value) => value + 1)} disabled={loading} aria-label="Refresh analytics" className="flex h-9 w-9 items-center justify-center rounded-lg border border-slate-200 bg-white text-slate-500 hover:bg-slate-50 disabled:opacity-50"><RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} /></button>
        <button type="button" onClick={exportReport} disabled={loading || exporting || !data || !!error} className="flex h-9 items-center gap-2 rounded-lg bg-blue-600 px-3 text-xs font-medium text-white hover:bg-blue-700 disabled:opacity-50">{exporting ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <ArrowDownToLine className="h-3.5 w-3.5" />}{exporting ? "Exporting…" : "Export CSV"}</button>
      </div>
    </div>
    {(error || exportError) && <div role="alert" className="flex items-center justify-between gap-3 rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700"><span>{error || exportError}{error && data ? " Previously loaded data is shown below." : ""}</span><button onClick={() => error ? setRefresh((value) => value + 1) : exportReport()} className="shrink-0 font-semibold underline">Retry</button></div>}
    {loading && !data ? <div role="status" aria-label="Loading analytics" className="space-y-5"><div className="grid grid-cols-2 gap-3 lg:grid-cols-4">{Array.from({ length: 8 }, (_, index) => <div key={index} className={`${panel} h-32 animate-pulse bg-slate-100`} />)}</div><div className={`${panel} h-72 animate-pulse bg-slate-100`} /></div> : data && <>
      <div className="flex flex-wrap items-center justify-between gap-1 text-[11px] text-slate-400"><p>Period metrics: {data.days} calendar days including today · UTC</p><p>Updated {dateTime(data.period_end)} UTC</p></div>
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Metric label="Tickets created" value={number(data.total_tickets)} detail="Created in the selected period" icon={Ticket} />
        <Metric label="Active backlog" value={number(data.open_tickets)} detail="Current active tickets, across all dates" icon={Inbox} />
        <Metric label="Resolved tickets" value={number(data.resolved_tickets)} detail="Resolved or closed in the period" icon={CheckCircle2} />
        <Metric label="Unassigned" value={number(data.unassigned_tickets)} detail="Current active tickets without an agent" icon={Users} warning={data.unassigned_tickets > 0} />
        <Metric label="First response" value={duration(data.avg_first_response_minutes)} detail={`${number(data.first_response_sample_size)} created tickets with a public staff reply`} icon={Clock} />
        <Metric label="Resolution time" value={duration(data.avg_resolution_time_hours == null ? null : data.avg_resolution_time_hours * 60)} detail="Mean lifetime of resolved tickets" icon={Clock} />
        <Metric label="SLA compliance" value={percent(data.sla_compliance_percent)} detail={`${data.sla_met_resolutions} of ${data.sla_eligible_resolutions} eligible resolutions on time`} icon={ShieldCheck} />
        <Metric label="Reviewed AI assistance" value={percent(data.ai_assisted_resolution_rate_percent)} detail={`${data.ai_assisted_resolutions} resolved tickets reviewed an AI draft before resolution`} icon={Sparkles} />
      </div>
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-3">
        <section className={`${panel} lg:col-span-2`}>
          <div className="border-b border-slate-100 px-5 py-4"><h2 className="text-sm font-semibold">Ticket volume</h2><p className="mt-1 text-xs text-slate-500">Created and currently resolved/closed tickets by UTC date</p></div>
          {data.total_tickets || data.resolved_tickets ? <div className="h-72 px-3 pb-3 pt-5"><ResponsiveContainer width="100%" height="100%"><AreaChart accessibilityLayer data={data.trends} margin={{ left: -20, right: 12 }}>
            <defs><linearGradient id="ticketVolumeFill" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#3b82f6" stopOpacity={0.15} /><stop offset="100%" stopColor="#3b82f6" stopOpacity={0} /></linearGradient></defs>
            <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#e2e8f0" /><XAxis dataKey="date" tickFormatter={(value) => value.slice(5)} tick={{ fontSize: 10, fill: "#94a3b8" }} minTickGap={25} axisLine={false} tickLine={false} /><YAxis allowDecimals={false} tick={{ fontSize: 10, fill: "#94a3b8" }} axisLine={false} tickLine={false} /><Tooltip contentStyle={{ borderRadius: 8, borderColor: "#e2e8f0", fontSize: 12 }} /><Legend wrapperStyle={{ fontSize: 11 }} />
            <Area type="monotone" name="Created" dataKey="created" stroke="#3b82f6" fill="url(#ticketVolumeFill)" strokeWidth={2} /><Area type="monotone" name="Resolved" dataKey="resolved" stroke="#8b5cf6" fill="transparent" strokeWidth={2} />
          </AreaChart></ResponsiveContainer></div> : <Empty>No ticket activity in this period.</Empty>}
        </section>
        <section className={panel}>
          <div className="border-b border-slate-100 px-5 py-4"><h2 className="text-sm font-semibold">Priority mix</h2><p className="mt-1 text-xs text-slate-500">Tickets created in the period</p></div>
          {data.priority_distribution.length ? <><div className="h-44"><ResponsiveContainer width="100%" height="100%"><PieChart><Pie data={data.priority_distribution} dataKey="value" nameKey="name" innerRadius={45} outerRadius={65} paddingAngle={3}>{data.priority_distribution.map((item) => <Cell key={item.name} fill={priorityColors[item.name] || "#64748b"} />)}</Pie><Tooltip contentStyle={{ borderRadius: 8, fontSize: 12 }} /></PieChart></ResponsiveContainer></div><ul className="space-y-2 px-5 pb-5">{data.priority_distribution.map((item) => <li key={item.name} className="flex justify-between text-xs"><span className="flex items-center gap-2 capitalize text-slate-500"><span className="h-2 w-2 rounded-full" style={{ backgroundColor: priorityColors[item.name] || "#64748b" }} />{readable(item.name)}</span><span className="font-medium text-slate-700">{number(item.value)}</span></li>)}</ul></> : <Empty>No priority data yet.</Empty>}
        </section>
      </div>
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-3">
        <section className={panel}><div className="border-b border-slate-100 px-5 py-4"><h2 className="text-sm font-semibold">Category distribution</h2><p className="mt-1 text-xs text-slate-500">Tickets created in the period</p></div>{data.category_distribution.length ? <div className="h-60 p-3"><ResponsiveContainer width="100%" height="100%"><BarChart accessibilityLayer data={data.category_distribution.map((item) => ({ ...item, label: readable(item.name) }))} layout="vertical" margin={{ left: 0, right: 15 }}><XAxis type="number" allowDecimals={false} hide /><YAxis dataKey="label" type="category" width={100} tick={{ fontSize: 10, fill: "#64748b" }} axisLine={false} tickLine={false} /><Tooltip cursor={{ fill: "#f8fafc" }} /><Bar name="Tickets" dataKey="value" fill="#60a5fa" radius={[0, 4, 4, 0]} maxBarSize={20} /></BarChart></ResponsiveContainer></div> : <Empty>No category data yet.</Empty>}</section>
        <Workload title="Team workload" items={data.team_workload} />
        <Workload title="Agent workload" items={data.agent_workload} />
      </div>
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-3">
        <section className={`${panel} lg:col-span-2`}>
          <div className="flex items-center justify-between border-b border-slate-100 px-5 py-4"><div><h2 className="text-sm font-semibold">SLA watchlist</h2><p className="mt-1 text-xs text-slate-500">Current active tickets, earliest deadline first · UTC</p></div><span className={`rounded-md px-2 py-1 text-[11px] font-medium ${data.current_sla_breaches ? "bg-red-50 text-red-600" : "bg-slate-50 text-slate-500"}`}>{data.current_sla_breaches} overdue</span></div>
          {data.sla_watchlist.length ? <div className="overflow-x-auto"><table className="w-full text-left text-xs"><thead className="bg-slate-50 text-[10px] uppercase tracking-wide text-slate-400"><tr><th className="px-5 py-3">Ticket</th><th className="px-4 py-3">SLA due</th><th className="px-5 py-3">Status</th></tr></thead><tbody>{data.sla_watchlist.map((item) => <tr key={item.id} className="border-t border-slate-100"><td className="max-w-64 px-5 py-3"><Link href={`/admin/tickets/${item.id}`} className="block truncate font-medium text-slate-700 hover:text-blue-600">{item.subject}</Link><span className="mt-0.5 block text-[10px] text-slate-400">{item.ticket_number}</span></td><td className="whitespace-nowrap px-4 py-3 text-slate-500">{dateTime(item.sla_due_at)}</td><td className="px-5 py-3"><span className={`whitespace-nowrap rounded-md px-2 py-1 text-[10px] font-medium ${item.breached ? "bg-red-50 text-red-600" : "bg-blue-50 text-blue-600"}`}>{item.breached ? "Overdue" : "Upcoming"}</span></td></tr>)}</tbody></table></div> : <Empty>No active tickets with an SLA deadline.</Empty>}
        </section>
        <section className={panel}><div className="border-b border-slate-100 px-5 py-4"><h2 className="text-sm font-semibold">Operational signals</h2><p className="mt-1 text-xs text-slate-500">Based on recorded support activity</p></div><ul className="space-y-4 p-5 text-xs leading-5 text-slate-600">
          <li className="flex gap-2.5"><AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-amber-500" /><span><strong className="font-semibold">{data.sla_due_soon}</strong> active tickets have an SLA deadline in the next four hours.</span></li>
          <li className="flex gap-2.5"><Users className="mt-0.5 h-4 w-4 shrink-0 text-blue-500" /><span><strong className="font-semibold">{data.unassigned_tickets}</strong> active tickets are waiting for an agent assignment.</span></li>
          <li className="flex gap-2.5"><Sparkles className="mt-0.5 h-4 w-4 shrink-0 text-violet-500" /><span><strong className="font-semibold">{data.ai_assisted_resolutions}</strong> resolved tickets had a reviewed AI draft. This does not measure automatic resolution.</span></li>
        </ul><div className="mx-5 mb-5 rounded-lg border border-dashed border-slate-200 bg-slate-50 p-3"><p className="text-xs font-medium text-slate-600">Customer satisfaction</p><p className="mt-1 text-[11px] leading-4 text-slate-400">Not collected yet. Satisfaction scores appear when survey responses are available.</p></div></section>
      </div>
      <section className={panel}><div className="flex items-center justify-between border-b border-slate-100 px-5 py-4"><div><h2 className="text-sm font-semibold">Recent ticket activity</h2><p className="mt-1 text-xs text-slate-500">Latest recorded events in the selected period</p></div><Link href="/admin/tickets" className="flex items-center gap-1 text-xs font-medium text-blue-600">View tickets<ArrowUpRight className="h-3 w-3" /></Link></div>
        {data.recent_activity.length ? <ul className="divide-y divide-slate-100">{data.recent_activity.map((item) => <li key={item.id} className="flex items-center justify-between gap-3 px-5 py-3"><div className="min-w-0"><Link href={`/admin/tickets/${item.ticket_id}`} className="block truncate text-xs font-medium text-slate-700 hover:text-blue-600">{item.subject}</Link><p className="mt-1 truncate text-[10px] text-slate-400">{item.ticket_number} · <span className="capitalize">{readable(item.event_type)}</span></p></div><time dateTime={item.created_at} className="shrink-0 text-[10px] text-slate-400">{dateTime(item.created_at)} UTC</time></li>)}</ul> : <Empty>No recorded ticket events in this period.</Empty>}
      </section>
    </>}
  </div>;
}
