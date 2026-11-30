"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { BookOpen, Brain, Building2, FileText, LayoutDashboard, LifeBuoy, Link2, LogOut, Network, Settings, Sparkles, Ticket, Users } from "lucide-react";

const groups = [
  { label: "Workspace", links: [
    { href: "/admin/dashboard", label: "Overview", icon: LayoutDashboard },
    { href: "/admin/tickets", label: "Tickets", icon: Ticket },
    { href: "/admin/customers", label: "Customers", icon: Users },
  ] },
  { label: "AI & knowledge", links: [
    { href: "/admin/ai", label: "AI Assistant", icon: Sparkles },
    { href: "/admin/routing", label: "Routing & automation", icon: Brain },
    { href: "/admin/knowledge", label: "Knowledge base", icon: BookOpen },
    { href: "/admin/documents", label: "Documents", icon: FileText },
  ] },
  { label: "Workforce", links: [
    { href: "/admin/teams", label: "Teams", icon: Network },
    { href: "/admin/agents", label: "Agents", icon: Users },
    { href: "/admin/departments", label: "Departments", icon: Building2 },
  ] },
  { label: "Administration", links: [
    { href: "/admin/integrations", label: "Integrations", icon: Link2 },
    { href: "/admin/settings", label: "Settings", icon: Settings },
  ] },
];

export default function AdminSidebar({ onNavigate, user, organizationName, onSignOut, signingOut }) {
  const pathname = usePathname();
  const name = user?.display_name || [user?.first_name, user?.last_name].filter(Boolean).join(" ");
  return (
    <aside className="flex h-full w-60 flex-col border-r border-slate-200 bg-white">
      <Link href="/admin/dashboard" onClick={onNavigate} className="flex h-16 shrink-0 items-center gap-2.5 border-b border-slate-100 px-5" aria-label="SupportDesk overview">
        <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-blue-600 text-white"><LifeBuoy className="h-5 w-5" /></span>
        <span className="text-lg font-semibold tracking-tight text-slate-900">SupportDesk</span>
      </Link>
      <div className="mx-3 my-4 flex items-center gap-2.5 rounded-lg border border-slate-200 bg-slate-50 px-3 py-2.5">
        <Building2 className="h-4 w-4 shrink-0 text-slate-500" />
        <div className="min-w-0"><div className="truncate text-xs font-semibold text-slate-800">{organizationName || "Your workspace"}</div><div className="mt-0.5 text-[11px] text-slate-500">Support workspace</div></div>
      </div>
      <nav aria-label="Workspace navigation" className="flex-1 space-y-5 overflow-y-auto px-3 pb-5">
        {groups.map((group) => <div key={group.label}>
          <p className="mb-1.5 px-3 text-[10px] font-semibold uppercase tracking-wider text-slate-400">{group.label}</p>
          <ul className="space-y-0.5">{group.links.map(({ href, label, icon: Icon }) => {
            const active = pathname === href || pathname.startsWith(`${href}/`);
            const ai = href === "/admin/ai";
            return <li key={href}><Link href={href} onClick={onNavigate} aria-current={active ? "page" : undefined}
              className={`flex items-center gap-2.5 rounded-lg px-3 py-2 text-[13px] font-medium transition-colors ${active ? "bg-blue-50 text-blue-700" : "text-slate-600 hover:bg-slate-50 hover:text-slate-900"}`}>
              <Icon className={`h-4 w-4 shrink-0 ${active ? "text-blue-600" : ai ? "text-violet-500" : "text-slate-400"}`} />{label}
            </Link></li>;
          })}</ul>
        </div>)}
      </nav>
      <div className="shrink-0 border-t border-slate-200 p-3">
        <Link href="/settings/profile" onClick={onNavigate} className="flex items-center gap-2.5 rounded-lg p-2 hover:bg-slate-50">
          <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-blue-50 text-xs font-semibold text-blue-700">{(name || "S").slice(0, 1).toUpperCase()}</span>
          <span className="min-w-0"><span className="block truncate text-xs font-semibold text-slate-800">{name || "Support agent"}</span><span className="text-[11px] capitalize text-slate-500">{user?.role?.toLowerCase()}</span></span>
        </Link>
        <button type="button" onClick={onSignOut} disabled={signingOut} className="mt-1 flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-xs font-medium text-slate-500 hover:bg-red-50 hover:text-red-600 disabled:opacity-50"><LogOut className="h-4 w-4" />{signingOut ? "Signing out…" : "Sign out"}</button>
      </div>
    </aside>
  );
}
