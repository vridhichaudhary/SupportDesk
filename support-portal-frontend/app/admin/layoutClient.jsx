"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { Loader2, Menu, X } from "lucide-react";
import AdminSidebar from "@/components/AdminSidebar";
import WorkspaceSearch from "@/components/WorkspaceSearch";
import api from "@/utils/axiosInstance";
import { signOut } from "@/utils/session";

export default function AdminLayoutClient({ children }) {
  const [open, setOpen] = useState(false);
  const [user, setUser] = useState(null);
  const [organizationName, setOrganizationName] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [signingOut, setSigningOut] = useState(false);
  const router = useRouter();
  const pathname = usePathname();
  const drawer = useRef(null);
  const menuButton = useRef(null);

  const loadIdentity = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const response = await api.get("/auth/me");
      const profile = response.data?.data ?? response.data;
      if (profile.role === "CUSTOMER") {
        router.replace("/portal/dashboard");
        return;
      }
      setUser(profile);
      try {
        const organization = await api.get(`/organizations/${profile.organization_id}`);
        setOrganizationName((organization.data?.data ?? organization.data)?.name || "");
      } catch {
        setOrganizationName("");
      }
    } catch (failure) {
      if (failure.response?.status === 401) router.replace("/login");
      else setError("Your workspace could not be loaded. Please try again.");
    } finally {
      setLoading(false);
    }
  }, [router]);

  useEffect(() => { loadIdentity(); }, [loadIdentity]);
  useEffect(() => { setOpen(false); }, [pathname]);
  useEffect(() => {
    if (!open) return;
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    const elements = () => [...(drawer.current?.querySelectorAll("a,button") ?? [])].filter((element) => !element.disabled);
    elements()[0]?.focus();
    const onKey = (event) => {
      if (event.key === "Escape") { setOpen(false); menuButton.current?.focus(); }
      if (event.key === "Tab") {
        const controls = elements();
        const first = controls[0];
        const last = controls[controls.length - 1];
        if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last?.focus(); }
        else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first?.focus(); }
      }
    };
    document.addEventListener("keydown", onKey);
    return () => { document.body.style.overflow = previousOverflow; document.removeEventListener("keydown", onKey); };
  }, [open]);

  async function handleSignOut() {
    setSigningOut(true);
    setError("");
    try { await signOut(); }
    catch { setError("Sign out failed. Please try again."); setSigningOut(false); }
  }

  if (loading) return <div className="flex min-h-screen items-center justify-center gap-2 bg-slate-50 text-sm text-slate-500" role="status"><Loader2 className="h-5 w-5 animate-spin text-blue-600" />Loading workspace…</div>;
  if (!user) return <main className="flex min-h-screen flex-col items-center justify-center gap-4 bg-slate-50 p-6"><p role="alert" className="text-sm text-slate-600">{error || "Redirecting to your workspace…"}</p>{error && <button onClick={loadIdentity} className="rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium text-white">Try again</button>}<Link href="/login" className="text-sm text-blue-600">Go to sign in</Link></main>;

  const sidebar = <AdminSidebar user={user} organizationName={organizationName} onNavigate={() => { setOpen(false); menuButton.current?.focus(); }} onSignOut={handleSignOut} signingOut={signingOut} />;
  return (
    <div className="flex min-h-screen bg-slate-50 text-slate-900">
      <a href="#workspace-content" className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-[100] focus:rounded-lg focus:bg-blue-600 focus:p-3 focus:text-white">Skip to content</a>
      <div className="sticky top-0 hidden h-screen shrink-0 lg:block">{sidebar}</div>
      {open && <div className="fixed inset-0 z-50 lg:hidden">
        <div className="absolute inset-0 bg-slate-900/30" onClick={() => { setOpen(false); menuButton.current?.focus(); }} aria-hidden="true" />
        <div ref={drawer} role="dialog" aria-modal="true" aria-label="Workspace navigation" className="absolute inset-y-0 left-0 flex bg-white shadow-xl">
          {sidebar}
          <button type="button" aria-label="Close navigation" onClick={() => { setOpen(false); menuButton.current?.focus(); }} className="absolute left-full top-4 ml-3 rounded-lg bg-white p-2 text-slate-600"><X className="h-5 w-5" /></button>
        </div>
      </div>}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex h-16 items-center gap-3 border-b border-slate-200 bg-white px-4 sm:px-6">
          <button ref={menuButton} type="button" aria-label="Open navigation" aria-expanded={open} onClick={() => setOpen(true)} className="rounded-lg p-2 text-slate-500 hover:bg-slate-100 lg:hidden"><Menu className="h-5 w-5" /></button>
          <WorkspaceSearch />
          <Link href="/settings/profile" className="ml-auto hidden shrink-0 rounded-lg px-3 py-2 text-xs font-medium text-slate-600 hover:bg-slate-50 sm:block">My profile</Link>
        </header>
        {error && <div role="alert" className="flex items-center justify-between gap-3 border-b border-red-100 bg-red-50 px-6 py-3 text-sm text-red-700"><span>{error}</span><button onClick={handleSignOut} disabled={signingOut} className="font-semibold underline">Retry sign out</button></div>}
        <main id="workspace-content" tabIndex={-1} className="flex-1 p-4 outline-none sm:p-6 lg:p-8">{children}</main>
      </div>
    </div>
  );
}
