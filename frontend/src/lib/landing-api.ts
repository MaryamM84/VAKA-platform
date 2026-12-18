import { RateLimitError, rateLimitMessage } from "./request-errors";
import type { TaskCategory } from "./task-api";
import type { DiscoverableTaskApi } from "./worker-api";

export type LandingTask = DiscoverableTaskApi & {
  locations: { city: string; region: string }[];
};

export type LandingStats = {
  specialists_count: number;
  published_tasks_count: number;
  collaborations_count: number;
  satisfaction_percent: number | null;
  period: string;
};

export type RecommendationMode = "ANY" | "IN_PERSON" | "REMOTE";

export type LandingRecommendations = {
  category: TaskCategory;
  tasks: LandingTask[];
  mode_supported: boolean;
  reason: string;
};

type DiscoveryPage = { count: number; results: LandingTask[] };

async function publicRequest<T>(path: string, signal: AbortSignal, body?: object): Promise<T> {
  const base = process.env.NEXT_PUBLIC_API_BASE_URL?.trim().replace(/\/+$/, "");
  if (!base) throw new Error("آدرس API واکا تنظیم نشده است.");

  const response = await fetch(`${base}${path}`, {
    signal,
    cache: "no-store",
    credentials: "omit",
    method: body ? "POST" : "GET",
    headers: body
      ? { Accept: "application/json", "Content-Type": "application/json" }
      : { Accept: "application/json" },
    body: body && JSON.stringify(body),
  });
  if (response.status === 429) throw new RateLimitError(rateLimitMessage(response));
  if (!response.ok) throw new Error("دریافت اطلاعات از واکا ممکن نشد.");
  return (await response.json()) as T;
}

export function getLandingCategories(signal: AbortSignal) {
  return publicRequest<TaskCategory[]>("/api/task-categories/", signal);
}

export function getLandingStats(signal: AbortSignal) {
  return publicRequest<LandingStats>("/api/landing/stats/", signal);
}

export function getLandingTasks(categoryId: string, query: string, signal: AbortSignal) {
  const params = new URLSearchParams({ page_size: "6", ordering: "-published_at" });
  if (categoryId !== "all") {
    params.set("category_id", categoryId);
    params.set("include_subcategories", "true");
  }
  if (query) params.set("search", query);
  return publicRequest<DiscoveryPage>(`/api/discovery/tasks/?${params}`, signal);
}

export function recommendLandingTasks(
  categoryId: string,
  duration: number,
  mode: RecommendationMode,
  signal: AbortSignal,
) {
  return publicRequest<LandingRecommendations>("/api/landing/recommendations/", signal, {
    category_id: categoryId,
    duration_minutes: duration,
    mode,
    include_subcategories: true,
  });
}
