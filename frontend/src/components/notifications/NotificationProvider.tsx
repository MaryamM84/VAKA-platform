"use client";

import { createContext, useContext, useEffect, useMemo, useSyncExternalStore, type ReactNode } from "react";
import { useAdminAccess } from "@/components/admin/AdminAccess";
import { mergeNotices, sources, type Notice, type Source } from "@/lib/notifications";

function saved(key: string) {
  try {
    const ids: unknown = JSON.parse(localStorage.getItem(key) || "[]");
    return new Set<string>(Array.isArray(ids) ? ids.filter((id) => typeof id === "string") : []);
  } catch {
    return new Set<string>();
  }
}

const serverSnapshot = {
  key: "",
  items: [] as Notice[],
  read: new Set<string>(),
  loading: true,
  error: false,
  more: false,
  busy: false,
  now: 0,
};

function getServerSnapshot() {
  // Hydration can reach a suspended consumer after the browser feed has started.
  return serverSnapshot;
}

function createFeed(key: string, admin: boolean, userId: string) {
  const { feeds, pages, reviewPages } = sources(admin, userId);
  const streams = [
    { name: "page", load: pages, page: 1 },
    ...(reviewPages ? [{ name: "reviews", load: reviewPages, page: 1 }] : []),
  ];
  const listeners = new Set<() => void>();
  const cache = new Map<string, Awaited<ReturnType<Source>>>();
  let state = {
    ...serverSnapshot,
    key,
    read: new Set<string>(),
  };
  function update(patch: Partial<typeof state>) {
    state = { ...state, ...patch };
    listeners.forEach((fn) => fn());
  }

  let generation = 0;
  const hasMore = (stream: (typeof streams)[number]) => !!cache.get(stream.name + ":" + stream.page)?.more;
  async function refresh(next = false) {
    if (!key || state.busy || document.hidden) return;
    const run = generation;
    update({ busy: true });
    const jobs: Record<string, Source> = next ? {} : { ...feeds };
    for (const stream of streams) {
      if (next && !hasMore(stream)) continue;
      const target = next ? stream.page + 1 : 1;
      jobs[stream.name + ":" + target] = () => stream.load(target);
    }
    const results = await Promise.allSettled(Object.values(jobs).map((load) => load()));
    if (run !== generation) return;
    Object.keys(jobs).forEach((name, i) => {
      const result = results[i];
      if (result.status !== "fulfilled") return;
      const stream = streams.find((s) => name.startsWith(s.name + ":"));
      if (stream && next) stream.page++;
      if (stream && !next && stream.page > 1 && cache.get(name)?.items[0]?.id !== result.value.items[0]?.id) {
        // A new entry shifts offsets only in its own feed.
        for (let i = 2; i <= stream.page; i++) cache.delete(stream.name + ":" + i);
        stream.page = 1;
      }
      cache.set(name, result.value);
    });
    update({
      items: mergeNotices([...cache.values()]),
      now: Date.now(),
      error: results.some((r) => r.status === "rejected"),
      busy: false,
      loading: false,
      more: streams.some(hasMore),
    });
  }

  function start() {
    if (!key) return;
    const sync = (event: StorageEvent) => {
      if (event.key === key || !event.key) update({ read: saved(key) });
    };
    const poll = () => void refresh();
    update({ read: saved(key), busy: false });
    poll();
    const timer = window.setInterval(poll, 30_000);
    document.addEventListener("visibilitychange", poll);
    window.addEventListener("storage", sync);
    return () => {
      generation++;
      clearInterval(timer);
      document.removeEventListener("visibilitychange", poll);
      window.removeEventListener("storage", sync);
    };
  }

  function mark(items: Notice[]) {
    const read = new Set([...state.read, ...saved(key), ...items.map((n) => n.id)]);
    update({ read });
    try {
      localStorage.setItem(key, JSON.stringify([...read].slice(-5000)));
    } catch {
      /* Keep session-only read state when storage is disabled. */
    }
  }

  return {
    snapshot: () => state,
    start,
    refresh,
    mark,
    subscribe(fn: () => void) {
      listeners.add(fn);
      return () => {
        listeners.delete(fn);
      };
    },
  };
}

const Context = createContext<ReturnType<typeof createFeed> | null>(null);

export function NotificationProvider({ children }: { children: ReactNode }) {
  const { user, access } = useAdminAccess();
  const admin = access === "allowed";
  const key =
    user?.user_id && (admin || access === "denied")
      ? `vaka.notifications.${user.user_id}.${admin ? "admin" : "user"}`
      : "";
  const userId = user?.user_id ?? "";
  const feed = useMemo(() => createFeed(key, admin, userId), [key, admin, userId]);
  useEffect(() => feed.start(), [feed]);
  return <Context.Provider value={feed}>{children}</Context.Provider>;
}

export function useNotifications() {
  const feed = useContext(Context)!;
  const state = useSyncExternalStore(feed.subscribe, feed.snapshot, getServerSnapshot);
  return { ...state, mark: feed.mark, refresh: feed.refresh };
}
