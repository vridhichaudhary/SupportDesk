"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { BookOpen, Loader2, Search, Ticket, X } from "lucide-react";
import api from "@/utils/axiosInstance";

/** @typedef {import("@/types/workspace").SearchItem} SearchItem */

export default function WorkspaceSearch() {
  const [query, setQuery] = useState("");
  const [open, setOpen] = useState(false);
  const [results, setResults] = useState({ items: [], loading: false, error: "" });
  const root = useRef(null);
  const input = useRef(null);

  useEffect(() => {
    const close = (event) => {
      if (!root.current?.contains(event.target)) setOpen(false);
    };
    const shortcut = (event) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        input.current?.focus();
        setOpen(true);
      }
      if (event.key === "Escape") setOpen(false);
    };
    document.addEventListener("pointerdown", close);
    document.addEventListener("keydown", shortcut);
    return () => {
      document.removeEventListener("pointerdown", close);
      document.removeEventListener("keydown", shortcut);
    };
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    const term = query.trim();
    if (term.length < 2) {
      setResults({ items: [], loading: false, error: "" });
      return () => controller.abort();
    }
    setResults({ items: [], loading: true, error: "" });
    const timer = setTimeout(async () => {
      try {
        const config = { signal: controller.signal };
        const [tickets, articles] = await Promise.all([
          api.get("/tickets", { ...config, params: { q: term, limit: 5 } }),
          api.get("/knowledge/articles", { ...config, params: { query: term, size: 5 } }),
        ]);
        if (controller.signal.aborted) return;
        const ticketData = tickets.data?.data ?? tickets.data;
        const articleData = articles.data?.data ?? articles.data;
        /** @type {SearchItem[]} */
        const items = [
          ...(ticketData.items ?? []).map((item) => ({
            id: item.id, title: item.subject, subtitle: item.ticket_number,
            href: `/admin/tickets/${item.id}`, kind: "ticket",
          })),
          ...(articleData.items ?? []).map((item) => ({
            id: item.id, title: item.title, subtitle: "Knowledge article",
            href: `/admin/knowledge/${item.id}`, kind: "article",
          })),
        ];
        setResults({ items, loading: false, error: "" });
      } catch (error) {
        if (!controller.signal.aborted) {
          setResults({ items: [], loading: false, error: "Search is unavailable. Please try again." });
        }
      }
    }, 250);
    return () => { clearTimeout(timer); controller.abort(); };
  }, [query]);

  return (
    <div ref={root} className="relative w-full max-w-md">
      <div className="flex h-10 items-center gap-2 rounded-lg border border-slate-200 bg-slate-50 px-3 focus-within:border-blue-400 focus-within:bg-white focus-within:ring-2 focus-within:ring-blue-100">
        <Search className="h-4 w-4 shrink-0 text-slate-400" aria-hidden="true" />
        <input ref={input} type="search" aria-label="Search tickets and knowledge" maxLength={200}
          value={query} onChange={(event) => { setQuery(event.target.value); setOpen(true); }}
          onFocus={() => setOpen(true)} placeholder="Search tickets and knowledge…"
          aria-expanded={open} aria-controls="workspace-search-results"
          className="min-w-0 flex-1 bg-transparent text-sm text-slate-700 outline-none placeholder:text-slate-400" />
        <kbd className="hidden rounded border border-slate-200 bg-white px-1.5 text-[10px] text-slate-400 md:block">⌘ K</kbd>
      </div>
      {open && (
        <div id="workspace-search-results" className="absolute left-0 right-0 z-50 mt-2 max-h-96 overflow-y-auto rounded-xl border border-slate-200 bg-white p-2 shadow-lg">
          <div className="flex items-center justify-between px-2 pb-2 pt-1 text-xs font-medium text-slate-500">
            <span>Workspace search</span>
            <button type="button" aria-label="Close search" onClick={() => setOpen(false)} className="rounded p-1 hover:bg-slate-100"><X className="h-4 w-4" /></button>
          </div>
          <div role="status" aria-live="polite" className="text-sm text-slate-500">
            {query.trim().length < 2 ? <p className="p-3">Enter at least two characters.</p> :
              results.loading ? <p className="flex items-center gap-2 p-3"><Loader2 className="h-4 w-4 animate-spin" />Searching…</p> :
              results.error ? <p className="p-3 text-red-600">{results.error}</p> :
              !results.items.length ? <p className="p-3">No matching tickets or articles.</p> : null}
          </div>
          <ul>
            {results.items.map((item) => {
              const Icon = item.kind === "ticket" ? Ticket : BookOpen;
              return <li key={`${item.kind}-${item.id}`}>
                <Link href={item.href} onClick={() => setOpen(false)} className="flex items-center gap-3 rounded-lg p-3 hover:bg-blue-50 focus-visible:bg-blue-50">
                  <Icon className="h-4 w-4 shrink-0 text-blue-600" />
                  <span className="min-w-0"><span className="block truncate text-sm font-medium text-slate-800">{item.title}</span><span className="text-xs text-slate-500">{item.subtitle}</span></span>
                </Link>
              </li>;
            })}
          </ul>
        </div>
      )}
    </div>
  );
}
