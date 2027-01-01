"use client";

import DatePicker from "react-multi-date-picker";
import persian from "react-date-object/calendars/persian";
import persian_fa from "react-date-object/locales/persian_fa";
import { normalizeDigits } from "@/lib/task-payload";

const inputClass = "w-full min-w-0 rounded-xl border border-[var(--vaka-border)] bg-[var(--vaka-surface)] px-3 py-2 text-sm text-[var(--vaka-text)] focus-visible:outline-2 focus-visible:outline-[var(--vaka-primary)]";

export default function PersianDateTimeField({ id, label, value, onChange, optional }: {
  id: string;
  label: string;
  value: string;
  onChange: (value: string) => void;
  optional?: boolean;
}) {
  const [date = "", time = ""] = value.split("T");
  const [hour = "", minute = ""] = time.split(":");
  const pickerDate = /^\d{4}-\d{2}-\d{2}$/.test(date) ? new Date(`${date}T12:00:00`) : null;

  function updateTime(hours: string, minutes: string) {
    onChange(date || hours || minutes ? `${date}T${hours}:${minutes}` : "");
  }

  return <fieldset className="min-w-0 rounded-2xl border border-[var(--vaka-border-soft)] bg-[var(--vaka-primary-pale)] p-3 sm:p-4">
    <legend className="px-2 text-sm font-bold text-[var(--vaka-primary)]">{label}{optional && " (اختیاری)"}</legend>
    <div className="grid min-w-0 gap-3">
      <div>
        <label htmlFor={`${id}-date`} className="mb-1 block text-xs">تاریخ شمسی</label>
        <DatePicker id={`${id}-date`} calendar={persian} locale={persian_fa} value={pickerDate}
          format="YYYY/MM/DD" editable={false} calendarPosition="auto" placeholder="انتخاب تاریخ"
          containerClassName="w-full" inputClass={`${inputClass} text-center`}
          onChange={selected => {
            if (!selected) return;
            const day = selected.toDate();
            const parts = [day.getFullYear(), day.getMonth() + 1, day.getDate()].map(part => String(part).padStart(2, "0"));
            onChange(`${parts.join("-")}T${hour}:${minute}`);
          }}
        />
      </div>
      <div className="grid grid-cols-[minmax(0,1fr)_auto_minmax(0,1fr)] items-end gap-2" dir="ltr">
        <label className="grid min-w-0 gap-1 text-center text-xs">ساعت
          <input className={`${inputClass} text-center`} dir="ltr" inputMode="numeric" maxLength={2}
            placeholder="۱۴" value={hour.replace(/\d/g, digit => "۰۱۲۳۴۵۶۷۸۹"[Number(digit)])}
            onChange={event => updateTime(normalizeDigits(event.target.value).replace(/\D/g, ""), minute)}
            aria-invalid={hour ? !/^([01]\d|2[0-3])$/.test(hour) : undefined}
          />
        </label>
        <span className="pb-2" aria-hidden="true">:</span>
        <label className="grid min-w-0 gap-1 text-center text-xs">دقیقه
          <input className={`${inputClass} text-center`} dir="ltr" inputMode="numeric" maxLength={2}
            placeholder="۳۰" value={minute.replace(/\d/g, digit => "۰۱۲۳۴۵۶۷۸۹"[Number(digit)])}
            onChange={event => updateTime(hour, normalizeDigits(event.target.value).replace(/\D/g, ""))}
            aria-invalid={minute ? !/^[0-5]\d$/.test(minute) : undefined}
          />
        </label>
      </div>
    </div>
    {optional && value && <button type="button" className="mt-3 text-xs font-bold text-[var(--vaka-primary)] underline" onClick={() => onChange("")}>
      پاک کردن تاریخ و ساعت
    </button>}
  </fieldset>;
}
