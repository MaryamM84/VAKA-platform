"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { getTaskCategories, type TaskCategory } from "@/lib/task-api";
import type { EmployerTaskApi, EmployerTaskUpdate } from "@/lib/employer-api";
import styles from "./MyTasks.module.css";
import TaskLocationEditor, { initialLocations, buildLocations } from "./TaskLocationEditor";

type Props = {
  task: EmployerTaskApi;
  busy: boolean;
  error: string | null;
  onClose: () => void;
  onSave: (payload: EmployerTaskUpdate) => Promise<void>;
};

function localDate(value?: string | null): string {
  if (!value) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "";
  const pad = (part: number) => String(part).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

function initialValues(task: EmployerTaskApi) {
  const factor = task.currency_code === "IRR" ? 10 : 1;
  return {
    title: task.title,
    description: task.description,
    delivery_criteria: task.delivery_criteria,
    category_id: task.category_id,
    urgency: (task.urgency ?? "") as NonNullable<EmployerTaskApi["urgency"]> | "",
    estimated_duration_minutes: String(task.estimated_duration_minutes),
    wage_budget_amount: String(task.wage_budget_amount / factor),
    item_cost_cap_amount: task.item_cost_cap_amount == null ? "" : String(task.item_cost_cap_amount / factor),
    receipt_required: task.receipt_required ?? false,
    execution_window_start_at: localDate(task.execution_window_start_at),
    execution_window_end_at: localDate(task.execution_window_end_at),
    proposal_deadline_at: localDate(task.proposal_deadline_at),
    deadline_at: localDate(task.deadline_at),
  };
}

type Values = ReturnType<typeof initialValues>;
const inputClass = "w-full rounded-xl border border-[var(--vaka-border)] bg-[var(--vaka-surface)] px-3 py-2 text-sm text-[var(--vaka-text)]";
const labelClass = "grid gap-1 text-sm font-medium text-[var(--vaka-text)]";
const textFields = ["title", "description", "delivery_criteria"] as const;
const dateFields = [
  ["proposal_deadline_at", "مهلت دریافت پیشنهادها"],
  ["execution_window_start_at", "شروع بازه اجرا"],
  ["execution_window_end_at", "پایان بازه اجرا"],
  ["deadline_at", "مهلت نهایی (اختیاری)"],
] as const;

function amount(value: string, factor: number): number {
  const normalized = value.trim().replace(/[۰-۹]/g, (digit) => String("۰۱۲۳۴۵۶۷۸۹".indexOf(digit)))
    .replace(/[٠-٩]/g, (digit) => String("٠١٢٣٤٥٦٧٨٩".indexOf(digit)));
  const pattern = factor === 10 ? /^\d+(?:\.\d)?$/ : /^\d+$/;
  const result = Math.round(Number(normalized) * factor);
  if (!pattern.test(normalized) || !Number.isSafeInteger(result) || result < 0) {
    throw new Error("مبلغ واردشده معتبر نیست.");
  }
  return result;
}

function buildUpdate(task: EmployerTaskApi, original: Values, values: Values): EmployerTaskUpdate {
  const payload: EmployerTaskUpdate = {};
  for (const field of textFields) {
    if (values[field] === original[field]) continue;
    const value = values[field].trim();
    if (!value || (field === "title" && value.length > 180)) {
      throw new Error("عنوان، شرح و معیار تحویل باید معتبر باشند (عنوان حداکثر ۱۸۰ نویسه).");
    }
    payload[field] = value;
  }
  if (values.category_id !== original.category_id) {
    if (!values.category_id) throw new Error("دسته‌بندی را انتخاب کنید.");
    payload.category_id = values.category_id;
  }
  if (values.urgency !== original.urgency && values.urgency) payload.urgency = values.urgency;
  if (values.estimated_duration_minutes !== original.estimated_duration_minutes) {
    const duration = Number(values.estimated_duration_minutes);
    if (!Number.isInteger(duration) || duration < 1 || duration > 300) {
      throw new Error("مدت انجام کار باید بین ۱ تا ۳۰۰ دقیقه باشد.");
    }
    payload.estimated_duration_minutes = duration;
  }
  const factor = task.currency_code === "IRR" ? 10 : 1;
  if (values.wage_budget_amount !== original.wage_budget_amount) {
    payload.wage_budget_amount = amount(values.wage_budget_amount, factor);
  }
  if (values.item_cost_cap_amount !== original.item_cost_cap_amount) {
    payload.item_cost_cap_amount = values.item_cost_cap_amount.trim() === "" ? null : amount(values.item_cost_cap_amount, factor);
  }
  if (values.receipt_required !== original.receipt_required) payload.receipt_required = values.receipt_required;
  for (const [field] of dateFields) {
    if (values[field] === original[field]) continue;
    if (field === "deadline_at" && !values[field]) {
      payload.deadline_at = null;
      continue;
    }
    const date = new Date(values[field]);
    if (!values[field] || Number.isNaN(date.getTime())) throw new Error("تاریخ و ساعت را به‌درستی وارد کنید.");
    payload[field] = date.toISOString();
  }
  if (payload.execution_window_start_at !== undefined || payload.execution_window_end_at !== undefined) {
    const start = new Date(payload.execution_window_start_at ?? task.execution_window_start_at).getTime();
    const end = new Date(payload.execution_window_end_at ?? task.execution_window_end_at).getTime();
    if (!Number.isFinite(start) || !Number.isFinite(end) || end <= start) {
      throw new Error("پایان بازه اجرا باید بعد از شروع آن باشد.");
    }
  }
  return payload;
}

export default function TaskEditDialog({ task, busy, error, onClose, onSave }: Props) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [original] = useState(() => initialValues(task));
  const [values, setValues] = useState(original);
  const [changeLocation, setChangeLocation] = useState(false);
  const [locations, setLocations] = useState(() => initialLocations(task));
  const [categories, setCategories] = useState<TaskCategory[]>([]);
  const [categoryError, setCategoryError] = useState(false);
  const [validationError, setValidationError] = useState("");

  useEffect(() => {
    const element = dialog.current;
    if (element && !element.open) element.showModal();
    return () => { if (element?.open) element.close(); };
  }, []);

  useEffect(() => {
    let active = true;
    getTaskCategories().then((items) => {
      if (active) setCategories(items);
    }).catch(() => {
      if (active) setCategoryError(true);
    });
    return () => { active = false; };
  }, []);

  function change<K extends keyof Values>(field: K, value: Values[K]) {
    setValues((previous) => ({ ...previous, [field]: value }));
    setValidationError("");
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    setValidationError("");
    let payload: EmployerTaskUpdate;
    try {
      payload = buildUpdate(task, original, values);
      if (changeLocation) payload.locations = buildLocations(locations);
    } catch (problem) {
      setValidationError(problem instanceof Error ? problem.message : "اطلاعات واردشده معتبر نیست.");
      return;
    }
    if (Object.keys(payload).length === 0) {
      onClose();
      return;
    }
    await onSave(payload);
  }

  const currency = task.currency_code === "IRR" ? "تومان" : (task.currency_code ?? "واحد پول تسک");

  return (
    <dialog
      ref={dialog}
      dir="rtl"
      aria-labelledby="task-edit-title"
      onCancel={(event) => { event.preventDefault(); if (!busy) onClose(); }}
      className="fixed inset-0 m-auto max-h-[90vh] w-[min(94vw,640px)] overflow-y-auto rounded-3xl border border-[var(--vaka-border)] bg-[var(--vaka-surface)] p-5 text-[var(--vaka-text)] shadow-xl backdrop:bg-black/50 sm:p-7"
    >
      <h2 id="task-edit-title" className="mb-4 text-lg font-bold">ویرایش کار</h2>
      <form onSubmit={submit}>
        <fieldset disabled={busy} className="grid gap-4 disabled:opacity-70">
          <label className={labelClass}>
            عنوان کار
            <input autoFocus className={inputClass} value={values.title} maxLength={180} onChange={(event) => change("title", event.target.value)} />
          </label>
          <label className={labelClass}>
            شرح کار
            <textarea className={inputClass} rows={4} value={values.description} onChange={(event) => change("description", event.target.value)} />
          </label>
          <label className={labelClass}>
            معیارهای تحویل
            <textarea className={inputClass} rows={3} value={values.delivery_criteria} onChange={(event) => change("delivery_criteria", event.target.value)} />
          </label>
          <div className="grid gap-4 sm:grid-cols-2">
            <label className={labelClass}>
              دسته‌بندی
              <select className={inputClass} value={values.category_id} onChange={(event) => change("category_id", event.target.value)}>
                {!categories.some((category) => category.category_id === task.category_id) && (
                  <option value={task.category_id}>{task.category_name}</option>
                )}
                {categories.map((category) => <option key={category.category_id} value={category.category_id}>{category.name}</option>)}
              </select>
              {categoryError && <span className="text-xs">دریافت دسته‌بندی‌ها ناموفق بود؛ دسته‌بندی فعلی حفظ می‌شود.</span>}
            </label>
            <label className={labelClass}>
              فوریت
              <select className={inputClass} value={values.urgency} onChange={(event) => change("urgency", event.target.value as Values["urgency"])}>
                {!original.urgency && <option value="" disabled>انتخاب کنید</option>}
                <option value="LOW">کم</option>
                <option value="NORMAL">عادی</option>
                <option value="HIGH">زیاد</option>
                <option value="URGENT">فوری</option>
              </select>
            </label>
            <label className={labelClass}>
              مدت انجام (دقیقه)
              <input className={inputClass} type="number" min={1} max={300} step={1} value={values.estimated_duration_minutes} onChange={(event) => change("estimated_duration_minutes", event.target.value)} />
            </label>
            <label className={labelClass}>
              دستمزد ({currency})
              <input className={inputClass} inputMode="decimal" value={values.wage_budget_amount} onChange={(event) => change("wage_budget_amount", event.target.value)} />
            </label>
            <label className={labelClass}>
              سقف هزینه خرید ({currency}، اختیاری)
              <input className={inputClass} inputMode="decimal" value={values.item_cost_cap_amount} onChange={(event) => change("item_cost_cap_amount", event.target.value)} />
            </label>
            <label className="flex items-center gap-2 text-sm">
              <input type="checkbox" checked={values.receipt_required} onChange={(event) => change("receipt_required", event.target.checked)} />
              نیاز به فاکتور
            </label>
            {dateFields.map(([field, label]) => (
              <label className={labelClass} key={field}>
                {label}
                <input className={inputClass} type="datetime-local" dir="ltr" value={values[field]} onChange={(event) => change(field, event.target.value)} />
              </label>
            ))}
          </div>
          <TaskLocationEditor
            task={task}
            enabled={changeLocation}
            onEnabledChange={setChangeLocation}
            points={locations}
            onChange={setLocations}
            busy={busy}
          />
          <p className="text-xs text-[var(--vaka-text-muted)]">تاریخ‌ها بر اساس ساعت محلی دستگاه نمایش داده می‌شوند. مهارت‌های قبلی بدون تغییر باقی می‌مانند.</p>
        </fieldset>
        {(validationError || error) && <p role="alert" className="my-3 text-sm text-[var(--vaka-danger)]">{validationError || error}</p>}
        <div className={`${styles.modalActions} mt-5`}>
          <button type="button" className={styles.keepTaskButton} disabled={busy} onClick={onClose}>انصراف</button>
          <button type="submit" disabled={busy} className="flex-1 rounded-xl bg-[var(--vaka-primary)] px-4 py-3 text-sm font-semibold text-white disabled:opacity-50">{busy ? "در حال ذخیره..." : "ذخیره تغییرات"}</button>
        </div>
      </form>
    </dialog>
  );
}
