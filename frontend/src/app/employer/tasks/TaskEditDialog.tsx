"use client";

import PersianDateTimeField from "@/components/task-creation/steps/PersianDateTimeField";
import { isValidDateTime } from "@/lib/task-payload";
import TaskConsistency from "@/components/task-creation/TaskConsistency";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { getTaskCategories, type TaskCategory } from "@/lib/task-api";
import type { EmployerTaskApi, EmployerTaskUpdate } from "@/lib/employer-api";
import styles from "./TaskEditDialog.module.css";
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
const inputClass = styles.input;
const labelClass = styles.label;
const textFields = ["title", "description", "delivery_criteria"] as const;
const dateFields = [
  ["proposal_deadline_at", "مهلت دریافت پیشنهادها"],
  ["execution_window_start_at", "شروع بازه اجرا"],
  ["execution_window_end_at", "پایان بازه اجرا"],
  ["deadline_at", "مهلت نهایی"],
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
    if (!isValidDateTime(values[field])) throw new Error("تاریخ و ساعت را به‌درستی وارد کنید.");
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
      className={styles.dialog}
    >
      <header className={styles.header}>
        <div className={styles.heading}>
          <span className={styles.headingIcon} aria-hidden="true">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round"><path d="m16 4 4 4M4 20l4.5-1 12-12a2.8 2.8 0 0 0-4-4l-12 12L4 20Z" /></svg>
          </span>
          <div>
            <h2 id="task-edit-title">ویرایش کار</h2>
            <p>اطلاعات کار را بررسی و تغییرات را ذخیره کنید.</p>
          </div>
        </div>
        <button type="button" className={styles.close} aria-label="بستن پنجره ویرایش" onClick={onClose} disabled={busy}>×</button>
      </header>
      <form onSubmit={submit} className={styles.form}>
        <div className={styles.body}>
          <fieldset disabled={busy} className={styles.fields}>
            <section className={styles.section} aria-labelledby="edit-basic-heading">
              <h3 id="edit-basic-heading">اطلاعات کار</h3>
              <div className={styles.grid}>
                <label className={`${labelClass} ${styles.full}`}>
                  عنوان کار
                  <input autoFocus className={inputClass} value={values.title} maxLength={180} onChange={(event) => change("title", event.target.value)} />
                </label>
                <label className={`${labelClass} ${styles.full}`}>
                  شرح کار
                  <textarea className={inputClass} rows={3} value={values.description} onChange={(event) => change("description", event.target.value)} />
                </label>
                <label className={`${labelClass} ${styles.full}`}>
                  معیارهای تحویل
                  <textarea className={inputClass} rows={2} value={values.delivery_criteria} onChange={(event) => change("delivery_criteria", event.target.value)} />
                </label>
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
              </div>
            </section>
            <section className={styles.section} aria-labelledby="edit-budget-heading">
              <h3 id="edit-budget-heading">دستمزد و هزینه‌ها</h3>
              <div className={styles.grid}>
                <label className={labelClass}>
                  دستمزد ({currency})
                  <input className={inputClass} inputMode="decimal" value={values.wage_budget_amount} onChange={(event) => change("wage_budget_amount", event.target.value)} />
                </label>
                <label className={labelClass}>
                  سقف هزینه خرید ({currency}، اختیاری)
                  <input className={inputClass} inputMode="decimal" value={values.item_cost_cap_amount} onChange={(event) => change("item_cost_cap_amount", event.target.value)} />
                </label>
                <label className={`${styles.receipt} ${styles.full}`}>
                  <input type="checkbox" checked={values.receipt_required} onChange={(event) => change("receipt_required", event.target.checked)} />
                  نیاز به فاکتور
                </label>
              </div>
            </section>
            <section className={styles.section} aria-labelledby="edit-schedule-heading">
              <h3 id="edit-schedule-heading">زمان‌بندی</h3>
              <div className={styles.grid}>
                {dateFields.map(([field, label]) => (
                  <PersianDateTimeField key={field} id={`edit-${field}`} label={label}
                    optional={field === "deadline_at"} value={values[field]}
                    onChange={value => change(field, value)} />
                ))}
              </div>
              <p className={styles.hint}>تاریخ‌ها بر اساس ساعت محلی دستگاه نمایش داده می‌شوند.</p>
            </section>
            <div className={styles.location}>
              <TaskLocationEditor
                task={task}
                enabled={changeLocation}
                onEnabledChange={setChangeLocation}
                points={locations}
                onChange={setLocations}
                busy={busy}
              />
            </div>
            <TaskConsistency key={JSON.stringify([values.title, values.description, values.estimated_duration_minutes])}
              title={values.title} description={values.description} duration={values.estimated_duration_minutes} disabled={busy}/>
            <p className={styles.hint}>مهارت‌های قبلی بدون تغییر باقی می‌مانند.</p>
          </fieldset>
        </div>
        <footer className={styles.footer}>
          {(validationError || error) && <p role="alert" className={styles.error}>{validationError || error}</p>}
          <div className={styles.actions}>
            <button type="button" className={styles.cancel} disabled={busy} onClick={onClose}>انصراف</button>
            <button type="submit" disabled={busy} className={styles.save}>{busy ? "در حال ذخیره..." : "ذخیره تغییرات"}</button>
          </div>
        </footer>
      </form>
    </dialog>
  );
}
