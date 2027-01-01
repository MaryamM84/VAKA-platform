
import { checkCaptchaError, rateLimitMessage } from "./request-errors";

import {
  getAccessToken,
  refreshAccessToken,
  type AuthResponse,
  type TokenRefreshResponse,
} from "./auth-api";

const API_BASE_URL = process.env.NEXT_PUBLIC_API_BASE_URL
  ?.trim()
  .replace(/\/+$/, "");

const AUTH_STORAGE_KEY = "vaka.auth";

export interface TaskCategory {
  category_id: string;
  name: string;
  description: string | null;
  parent_category_id: string | null;
  parent_category_name: string | null;
}

export interface TaskLocationInput {
  location_type: string;
  stop_order: number;
  city: string;
  region: string;
  latitude: number;
  longitude: number;
}

export interface TaskCreatePayload {
  category_id: string;
  title: string;
  description: string;
  estimated_duration_minutes: number;
  wage_budget_amount: number;
  item_cost_cap_amount?: number | null;
  receipt_required: boolean;
  execution_window_start_at: string;
  execution_window_end_at: string;
  deadline_at?: string | null;
  proposal_deadline_at: string;
  delivery_criteria: string;
  locations?: TaskLocationInput[];
  required_skills?: { skill_id: string; importance: number }[];
}

export interface CreatedTask {
  task_id: string;
  title: string;
  status: string;
  category_id: string;
  created_at: string;
}

export type ApiFieldErrors = Record<string, string>;

function getApiUrl(path: string): string {
  if (!API_BASE_URL) {
    throw new Error(
      "آدرس سرور مشخص نشده است. NEXT_PUBLIC_API_BASE_URL را در .env.local تنظیم کنید."
    );
  }

  return `${API_BASE_URL}${path}`;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function getErrorRoot(payload: unknown): Record<string, unknown> | null {
  if (!isRecord(payload)) return null;

  if (isRecord(payload.error)) {
    return payload.error;
  }

  return payload;
}

function translateValidationMessage(field: string, message: string): string {
  const normalized = message.toLowerCase();

  if (
    field === "email" &&
    (normalized.includes("cannot be used") ||
      normalized.includes("already exists") ||
      normalized.includes("already been taken") ||
      normalized.includes("unique"))
  ) {
    return "این ایمیل قبلاً در حساب کاربری دیگری ثبت شده است. لطفاً از ایمیل دیگری استفاده کنید.";
  }

  if (
    field === "email" &&
    (normalized.includes("valid email") || normalized.includes("invalid"))
  ) {
    return "لطفاً یک آدرس ایمیل معتبر وارد کنید.";
  }

  if (
    field === "phone" &&
    (normalized.includes("already exists") ||
      normalized.includes("already been taken") ||
      normalized.includes("unique"))
  ) {
    return "این شماره تلفن قبلاً در حساب کاربری دیگری ثبت شده است.";
  }

  if (normalized.includes("required") || normalized.includes("may not be blank")) {
    const labels: Record<string, string> = {
      email: "ایمیل",
      phone: "شماره تلفن",
      full_name: "نام و نام خانوادگی",
      birth_date: "تاریخ تولد",
      province_id: "استان",
      city_id: "شهر",
      bio: "درباره من",
    };

    return `وارد کردن ${labels[field] ?? "این فیلد"} الزامی است.`;
  }

  return message;
}

function extractFieldErrors(payload: unknown): ApiFieldErrors {
  const root = getErrorRoot(payload);
  if (!root) return {};

  const details = root.details;
  const result: ApiFieldErrors = {};

  if (Array.isArray(details)) {
    for (const item of details) {
      if (!isRecord(item)) continue;

      const field = typeof item.field === "string" ? item.field : "";
      const message = typeof item.message === "string" ? item.message : "";

      if (field && message) {
        result[field] = translateValidationMessage(field, message);
      }
    }
  } else if (isRecord(details)) {
    for (const [field, value] of Object.entries(details)) {
      const message = Array.isArray(value)
        ? value.find((item): item is string => typeof item === "string")
        : typeof value === "string"
          ? value
          : null;

      if (message) {
        result[field] = translateValidationMessage(field, message);
      }
    }
  }

  return result;
}

function getErrorMessage(payload: unknown, status: number): string {
  const root = getErrorRoot(payload);

  if (root) {
    const fieldErrors = extractFieldErrors(payload);
    const fieldMessages = Object.values(fieldErrors);

    if (fieldMessages.length > 0) {
      return fieldMessages.join(" ");
    }

    if (typeof root.detail === "string") {
      return root.detail;
    }

    if (typeof root.message === "string" && status !== 400) {
      return root.message;
    }

    // پشتیبانی از پاسخ‌های اعتبارسنجی قدیمی‌تر بک‌اند
    const messages = Object.entries(root)
      .filter(([key]) => key !== "error" && key !== "details")
      .flatMap(([key, value]) => {
        const values = Array.isArray(value) ? value : [value];

        return values
          .filter((item): item is string => typeof item === "string")
          .map((item) => `${key}: ${item}`);
      });

    if (messages.length) return messages.join(" ");
  }

  if (status === 401) {
    return "نشست شما منقضی شده است. لطفاً دوباره وارد حساب شوید.";
  }

  if (status === 403) {
    return "اجازه انجام این درخواست را ندارید.";
  }

  if (status === 404) {
    return "اطلاعات یا مسیر موردنظر پیدا نشد.";
  }

  if (status === 400) {
    return "اطلاعات واردشده قابل قبول نیست. لطفاً فیلدهای فرم را بررسی کنید.";
  }

  if (status >= 500) {
    return "در سرور مشکلی پیش آمده است. لطفاً کمی بعد دوباره تلاش کنید.";
  }

  return "انجام درخواست با خطا مواجه شد. لطفاً دوباره تلاش کنید.";
}

function getStoredAuth(): AuthResponse | null {
  if (typeof window === "undefined") return null;

  try {
    const raw =
      localStorage.getItem(AUTH_STORAGE_KEY) ??
      sessionStorage.getItem(AUTH_STORAGE_KEY);

    if (!raw) return null;

    const auth = JSON.parse(raw) as Partial<AuthResponse>;

    if (
      typeof auth.access !== "string" ||
      typeof auth.refresh !== "string" ||
      !auth.user
    ) {
      return null;
    }

    return auth as AuthResponse;
  } catch {
    return null;
  }
}

function saveRefreshedTokens(
  tokens: TokenRefreshResponse,
  previousAuth: AuthResponse
): void {
  if (typeof window === "undefined") return;

  const updatedAuth: AuthResponse = {
    ...previousAuth,
    access: tokens.access,
    refresh: tokens.refresh ?? previousAuth.refresh,
  };

  const storage = localStorage.getItem(AUTH_STORAGE_KEY)
    ? localStorage
    : sessionStorage;

  storage.setItem(AUTH_STORAGE_KEY, JSON.stringify(updatedAuth));
}

async function parseResponse(response: Response): Promise<unknown> {
  const responseText = await response.text();

  if (!responseText) return null;

  try {
    return JSON.parse(responseText);
  } catch {
    return responseText;
  }
}

let refreshPromise: Promise<string> | null = null;

async function getValidAccessToken(): Promise<string | null> {
  const auth = getStoredAuth();

  if (!auth) {
    return getAccessToken();
  }

  if (!auth.refresh) {
    return auth.access || null;
  }

  if (!refreshPromise) {
    refreshPromise = (async () => {
      const tokens = await refreshAccessToken(auth.refresh);

      if (!tokens.access) {
        throw new Error("سرور توکن دسترسی جدیدی برنگرداند.");
      }

      saveRefreshedTokens(tokens, auth);

      return tokens.access;
    })().finally(() => {
      refreshPromise = null;
    });
  }

  return refreshPromise;
}

export class ApiRequestError extends Error {
  constructor(
    message: string,
    public readonly status: number,
    public readonly fieldErrors: ApiFieldErrors = {},
    public readonly code?: string
  ) {
    super(message);
    this.name = "ApiRequestError";
  }
}

async function sendRequest(
  path: string,
  options: RequestInit,
  token: string | null
): Promise<Response> {
  return fetch(getApiUrl(path), {
    ...options,
    headers: {
      Accept: "application/json",
      ...(typeof FormData !== "undefined" && options.body instanceof FormData
        ? {}
        : { "Content-Type": "application/json" }),
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...options.headers,
    },
    cache: "no-store",
  });
}

export async function apiResponse(
  path: string,
  options: RequestInit = {}
): Promise<Response> {
  const method = (options.method ?? "GET").toUpperCase();
  const token = getAccessToken();

  if (!token && method !== "GET") {
    throw new Error("برای انجام این عملیات ابتدا وارد حساب کاربری شوید.");
  }

  let response: Response;

  try {
    response = await sendRequest(path, options, token);

    if (response.status === 401 && getStoredAuth()?.refresh) {
      const newToken = await getValidAccessToken();

      if (newToken) {
        response = await sendRequest(path, options, newToken);
      }
    }
  } catch (error) {
    if (error instanceof Error) {
      throw error;
    }

    throw new Error(
      "ارتباط با سرور برقرار نشد. اتصال اینترنت و آدرس API را بررسی کنید."
    );
  }

  if (!response.ok) {
    if (response.status === 429) {
      throw new ApiRequestError(rateLimitMessage(response), 429);
    }

    const payload = await parseResponse(response);
    checkCaptchaError(payload);

    const root = getErrorRoot(payload);
    const fieldErrors = extractFieldErrors(payload);
    const code = root && typeof root.code === "string" ? root.code : undefined;

    throw new ApiRequestError(
      getErrorMessage(payload, response.status),
      response.status,
      fieldErrors,
      code
    );
  }

  return response;
}

export async function apiRequest<T>(
  path: string,
  options: RequestInit = {}
): Promise<T> {
  return (await parseResponse(await apiResponse(path, options))) as T;
}

/** دریافت دسته‌بندی‌های فعال */
export function getTaskCategories(): Promise<TaskCategory[]> {
  return apiRequest<TaskCategory[]>("/api/task-categories/", {
    method: "GET",
  });
}

export function createTask(
  payload: TaskCreatePayload
): Promise<CreatedTask> {
  return apiRequest<CreatedTask>("/api/tasks/", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function apiBlob(
  path: string,
  options: RequestInit = {}
): Promise<Blob> {
  const response = await apiResponse(path, options);
  return response.blob();
}

/** Follow pagination without forwarding credentials to a server-supplied origin. */
export async function readAllPages<T>(
  path: string,
  signal?: AbortSignal
): Promise<T[]> {
  const results: T[] = [];
  const visited = new Set<string>();
  let next: string | null = path;

  while (next) {
    if (visited.has(next)) {
      throw new Error("چرخه نامعتبر در صفحه‌بندی سرور");
    }

    visited.add(next);

    const page: { results: T[]; next: string | null } = await apiRequest(
      next,
      { signal }
    );

    results.push(...page.results);

    if (!page.next) break;

    const url: URL = new URL(page.next, getApiUrl(next));

    if (url.pathname !== path.split("?")[0]) {
      throw new Error("مسیر صفحه‌بندی نامعتبر است");
    }

    next = url.pathname + url.search;
  }

  return results;
}
