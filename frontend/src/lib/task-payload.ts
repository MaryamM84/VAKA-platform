import type { TaskFormData } from "../components/task-creation/types";
import type { TaskCreatePayload, TaskLocationInput } from "./task-api";

export function normalizeDigits(value: string): string {
  return value
    .replace(/[۰-۹]/g, (digit) => String("۰۱۲۳۴۵۶۷۸۹".indexOf(digit)))
    .replace(/[٠-٩]/g, (digit) => String("٠١٢٣٤٥٦٧٨٩".indexOf(digit)));
}

function parseNumber(value: string, fieldName: string): number {
  const normalized = normalizeDigits(value)
    .replace(/[,،٬\s]/g, "")
    .trim();

  const result = Number(normalized);

  if (!Number.isFinite(result)) {
    throw new Error(`مقدار فیلد ${fieldName} معتبر نیست.`);
  }

  return result;
}

function parseTomanAsRial(value: string, fieldName: string): number {
  const toman = parseNumber(value, fieldName);
  const rial = toman * 10;

  if (!Number.isInteger(toman) || !Number.isSafeInteger(rial) || rial < 0) {
    throw new Error(`مقدار فیلد ${fieldName} معتبر نیست.`);
  }

  return rial;
}

export function isValidDateTime(value: string): boolean {
  const match = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})$/.exec(value);
  if (!match) return false;
  const [, y, m, d, h, min] = match.map(Number);
  const date = new Date(value);
  return (
    Number.isFinite(date.getTime()) &&
    date.getFullYear() === y &&
    date.getMonth() + 1 === m &&
    date.getDate() === d &&
    date.getHours() === h &&
    date.getMinutes() === min
  );
}

function toISOString(value: string, fieldName: string): string {
  const date = new Date(value);

  if (!isValidDateTime(value)) {
    throw new Error(`تاریخ فیلد ${fieldName} معتبر نیست.`);
  }

  return date.toISOString();
}

export function buildTaskLocations(data: TaskFormData): TaskLocationInput[] {
  const points = data.locationMode === "route"
    ? [{ prefix: "origin", type: "PICKUP", label: "مبدأ" }, { prefix: "destination", type: "DROPOFF", label: "مقصد" }] as const
    : [{ prefix: "location", type: "SERVICE", label: "محل انجام کار" }] as const;

  return points.map(({ prefix, type, label }, index) => {
    const latitude = Number(data[`${prefix}Latitude`]);
    const longitude = Number(data[`${prefix}Longitude`]);
    const city = data[`${prefix}City`].trim();
    const region = data[`${prefix}Region`].trim();
    if (!data[`${prefix}Latitude`].trim() || !data[`${prefix}Longitude`].trim()
        || !Number.isFinite(latitude) || !Number.isFinite(longitude)
        || Math.abs(latitude) > 90 || Math.abs(longitude) > 180) {
      throw new Error(`نقطهٔ ${label} را روی نقشه انتخاب کنید.`);
    }
    if (!city || !region || city.length > 100 || region.length > 120) {
      throw new Error(`شهر و منطقهٔ ${label} را وارد کنید.`);
    }
    return { location_type: type, stop_order: index + 1, city, region, latitude, longitude };
  });
}

export function buildTaskCreatePayload(data: TaskFormData): TaskCreatePayload {
  if (!data.categoryId.trim()) {
    throw new Error("شناسه دسته‌بندی انتخاب نشده است.");
  }

  const payload: TaskCreatePayload = {
    category_id: data.categoryId,
    locations: buildTaskLocations(data),
    required_skills: data.requiredSkills.map(({ skill_id }) => ({
      skill_id,
      importance: 1,
    })),
    title: data.title.trim(),
    description: data.description.trim(),
    delivery_criteria: data.deliveryCriteria.trim(),

    estimated_duration_minutes: parseNumber(
      data.estimatedDurationMinutes,
      "مدت انجام کار",
    ),

    wage_budget_amount: parseTomanAsRial(data.wageBudgetAmount, "دستمزد"),

    item_cost_cap_amount:
      data.goodsPurchaseRequired === "true"
        ? parseTomanAsRial(data.itemCostCapAmount, "سقف هزینه خرید")
        : null,

    receipt_required: data.invoiceRequired === "true",

    execution_window_start_at: toISOString(
      data.executionStartTime,
      "زمان شروع اجرای کار",
    ),

    execution_window_end_at: toISOString(
      data.executionWindowEndAt,
      "زمان پایان اجرای کار",
    ),

    proposal_deadline_at: toISOString(
      data.proposalDeadlineAt,
      "مهلت دریافت پیشنهادها",
    ),

    deadline_at: data.deadlineAt
      ? toISOString(data.deadlineAt, "مهلت نهایی انجام کار")
      : null,
  };

  return payload;
}
