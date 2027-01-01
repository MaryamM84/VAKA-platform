"use client";

import { useEffect, useState } from "react";
import type { TaskFormData, SelectedTaskSkill } from "../types";
import { getSkillsCatalog, type SkillCatalogItem } from "@/lib/worker-skills-api";
import {
  getTaskCategories,
  type TaskCategory,
} from "@/lib/task-api";

interface Step1DetailsProps {
  data: TaskFormData;
  onSkillsChange: (skills: SelectedTaskSkill[]) => void;
  onChange: (field: Exclude<keyof TaskFormData, "requiredSkills">, value: string) => void;
}

const inputClassName =
  "w-full rounded-xl border border-[var(--vaka-border)] bg-[var(--vaka-surface)] px-4 py-3 text-sm text-[var(--vaka-text)] outline-none transition placeholder:text-[var(--vaka-text-muted)] focus:border-[var(--vaka-primary)] focus:ring-2 focus:ring-[var(--vaka-primary)]/10";

const labelClassName =
  "block text-sm font-bold text-[var(--vaka-primary)]";

export default function Step1Details({
  data,
  onChange,
  onSkillsChange,
}: Step1DetailsProps) {
  const [categories, setCategories] = useState<TaskCategory[]>([]);
  const [loadingCategories, setLoadingCategories] = useState(true);
  const [categoryError, setCategoryError] = useState("");
  const [expandedCategories, setExpandedCategories] = useState<string[] | null>(null);

  const [skills, setSkills] = useState<SkillCatalogItem[]>([]);
  const [skillsLoading, setSkillsLoading] = useState(true);
  const [skillsError, setSkillsError] = useState("");
  const [skillsRetry, setSkillsRetry] = useState(0);
  const [skillSearch, setSkillSearch] = useState("");
  useEffect(() => {
    let cancelled = false;
    getSkillsCatalog().then(result => {
      if (!cancelled) setSkills(result);
    }).catch(error => {
      if (!cancelled) setSkillsError(error instanceof Error ? error.message : "دریافت مهارت‌ها ناموفق بود.");
    }).finally(() => {
      if (!cancelled) setSkillsLoading(false);
    });
    return () => { cancelled = true; };
  }, [skillsRetry]);

  const availableSkills = skills.filter(skill => skill.category_id === null || skill.category_id === data.categoryId);
  const visibleSkills = availableSkills.filter(skill => skill.name.toLocaleLowerCase().includes(skillSearch.trim().toLocaleLowerCase()));

  useEffect(() => {
    let cancelled = false;

    async function loadCategories() {
      try {
        const result = await getTaskCategories();

        if (!cancelled) {
          setCategories(result);
        }
      } catch (error) {
        if (!cancelled) {
          setCategoryError(
            error instanceof Error
              ? error.message
              : "دریافت دسته‌بندی‌ها با خطا مواجه شد.",
          );
        }
      } finally {
        if (!cancelled) {
          setLoadingCategories(false);
        }
      }
    }

    loadCategories();

    return () => {
      cancelled = true;
    };
  }, []);

  function selectCategory(category: TaskCategory) {
    onChange("categoryId", category.category_id);
    onChange("categoryName", category.name);
  }

  // Reopen the ancestors of the selected category when returning to step one.
  const selectedAncestors: string[] = [];
  let ancestor = categories.find(item => item.category_id === data.categoryId)?.parent_category_id;
  while (ancestor && !selectedAncestors.includes(ancestor)) {
    selectedAncestors.push(ancestor);
    ancestor = categories.find(item => item.category_id === ancestor)?.parent_category_id;
  }
  const expanded = expandedCategories ?? selectedAncestors;
  const roots = categories.filter(item => !item.parent_category_id || !categories.some(parent => parent.category_id === item.parent_category_id));

  function renderCategory(category: TaskCategory, ancestors: string[] = []) {
    const id = category.category_id;
    if (ancestors.includes(id)) return null;
    const children = categories.filter(item => item.parent_category_id === id);
    const hasChildren = children.length > 0;
    const isOpen = expanded.includes(id);
    const isSelected = data.categoryId === id;
    const isActive = isSelected || selectedAncestors.includes(id);

    return (
      <li key={id} className="min-w-0 rounded-xl border border-[var(--vaka-border-soft)] bg-[var(--vaka-surface)]">
        <button
          type="button"
          aria-expanded={hasChildren ? isOpen : undefined}
          aria-pressed={!hasChildren ? isSelected : undefined}
          onClick={() => {
            if (hasChildren) {
              setExpandedCategories(isOpen ? expanded.filter(item => item !== id) : [...expanded, id]);
            } else {
              selectCategory(category);
            }
          }}
          className={`flex min-h-14 w-full items-center justify-between gap-3 rounded-xl px-3 py-3 text-right text-sm transition ${isActive || isOpen ? "bg-[var(--vaka-primary-soft)] font-bold text-[var(--vaka-primary)]" : "text-[var(--vaka-text)] hover:bg-[var(--vaka-primary-pale)]"}`}
        >
          <span className="flex min-w-0 items-center gap-2">
            <span aria-hidden="true" className="grid size-7 shrink-0 place-items-center rounded-lg bg-[var(--vaka-primary-pale)] text-[var(--vaka-primary)]">
              {hasChildren ? "▦" : isSelected ? "✓" : "◇"}
            </span>
            <span>{category.name}</span>
          </span>
          {hasChildren ? (
            <svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className={`size-4 shrink-0 transition-transform ${isOpen ? "rotate-180" : ""}`}><path d="m6 9 6 6 6-6" strokeLinecap="round" strokeLinejoin="round" /></svg>
          ) : null}
        </button>
        {hasChildren && isOpen && (
          <ul className="grid gap-2 p-2">
            {children.map(child => renderCategory(child, [...ancestors, id]))}
          </ul>
        )}
      </li>
    );
  }

  return (
    <div className="space-y-7">
      {/* عنوان کار */}
      <section className="rounded-2xl bg-[var(--vaka-primary-pale)] p-4 sm:p-5">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
          <label htmlFor="task-title" className={labelClassName}>
            <span className="ml-2 text-[var(--vaka-primary)]">●</span>
            عنوان دقیق کار چیست؟
            <span className="mr-1 text-[var(--vaka-danger)]">*</span>
          </label>

          <span className="rounded-full bg-[var(--vaka-surface)] px-3 py-1 text-[11px] text-[var(--vaka-text-muted)]">
            {new Intl.NumberFormat("fa-IR").format(data.title.length)} / ۱۸۰
            حرف
          </span>
        </div>

        <input
          id="task-title"
          type="text"
          value={data.title}
          onChange={(event) => onChange("title", event.target.value)}
          maxLength={180}
          required
          placeholder="مثلاً خرید گل و شیرینی از قنادی ناتالی"
          className={inputClassName}
        />

        <p className="mt-3 text-xs leading-6 text-[var(--vaka-text-muted)]">
          یک عنوان مختصر و صریح بنویسید تا متخصصان متوجه شوند دقیقاً چه کاری
          باید انجام شود.
        </p>
      </section>

      {/* دسته‌بندی کار */}
      <section>
        <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
          <h3 className={labelClassName}>
            <span className="ml-2 text-[var(--vaka-primary)]">♧</span>
            دسته‌بندی مرتبط با کار را انتخاب کنید:
            <span className="mr-1 text-[var(--vaka-danger)]">*</span>
          </h3>

          <span className="text-xs text-[var(--vaka-text-muted)]">
            {loadingCategories
              ? "در حال دریافت دسته‌بندی‌ها..."
              : `تعداد دسته‌ها: ${categories.length}`}
          </span>
        </div>

        {loadingCategories && (
          <p className="rounded-xl bg-[var(--vaka-primary-pale)] p-4 text-sm text-[var(--vaka-text-secondary)]">
            در حال دریافت دسته‌بندی‌ها...
          </p>
        )}

        {!loadingCategories && categoryError && (
          <div
            className="rounded-xl border border-[var(--vaka-danger)]/30 bg-[var(--vaka-danger)]/5 p-4"
            role="alert"
          >
            <p className="text-sm text-[var(--vaka-danger)]">
              {categoryError}
            </p>

            <button
              type="button"
              onClick={() => {
                setLoadingCategories(true);
                setCategoryError("");

                getTaskCategories()
                  .then(setCategories)
                  .catch((error) =>
                    setCategoryError(
                      error instanceof Error
                        ? error.message
                        : "دریافت دسته‌بندی‌ها با خطا مواجه شد.",
                    ),
                  )
                  .finally(() => setLoadingCategories(false));
              }}
              className="mt-3 text-xs font-bold text-[var(--vaka-primary)] underline"
            >
              تلاش مجدد
            </button>
          </div>
        )}

        {!loadingCategories &&
          !categoryError &&
          categories.length === 0 && (
            <p className="rounded-xl bg-[var(--vaka-primary-pale)] p-4 text-sm text-[var(--vaka-text-secondary)]">
              دسته‌بندی فعالی برای انتخاب وجود ندارد.
            </p>
          )}

        {!loadingCategories && !categoryError && categories.length > 0 && (
          <div className="rounded-2xl border border-[var(--vaka-border-soft)] bg-[var(--vaka-surface)] p-3 sm:p-4">
            <p className="mb-3 text-xs text-[var(--vaka-text-muted)]">ابتدا دسته‌بندی اصلی را باز کنید و سپس زیردسته مرتبط با کار را انتخاب کنید.</p>
            <ul className="grid gap-3 grid-cols-2 md:grid-cols-3">
              {roots.map(category => renderCategory(category))}
            </ul>
            {data.categoryId && (
              <p className="mt-3 rounded-xl bg-[var(--vaka-primary-pale)] px-4 py-3 text-sm text-[var(--vaka-primary)]" role="status">
                دسته‌بندی انتخاب‌شده: {data.categoryName}
              </p>
            )}
          </div>
        )}

        <p className="mt-3 text-xs leading-6 text-[var(--vaka-text-muted)]">
          دسته‌بندی مناسب به پیدا کردن مجری مرتبط با کار شما کمک می‌کند.
        </p>
      </section>

      {/* مهارت‌های مورد نیاز */}
      <section className="rounded-2xl bg-[var(--vaka-primary-pale)] p-4 sm:p-5">
        <h3 className={labelClassName}>مهارت‌های مورد نیاز (اختیاری)</h3>
        <p className="mt-2 text-xs leading-6 text-[var(--vaka-text-muted)]">مهارت‌هایی را که مجری برای انجام این کار باید داشته باشد انتخاب کنید. با تغییر دسته‌بندی، مهارت‌های نامرتبط حذف می‌شوند.</p>
        {data.requiredSkills.length > 0 && (
          <div className="mt-3 flex flex-wrap gap-2">
            {data.requiredSkills.map(skill => (
              <button key={skill.skill_id} type="button" aria-label={`حذف مهارت ${skill.name}`} onClick={() => onSkillsChange(data.requiredSkills.filter(item => item.skill_id !== skill.skill_id))} className="rounded-full bg-[var(--vaka-primary)] px-3 py-2 text-xs text-white">
                {skill.name} ×
              </button>
            ))}
          </div>
        )}
        {!data.categoryId ? <p className="mt-3 text-sm">ابتدا دسته‌بندی کار را انتخاب کنید.</p> : skillsLoading ? <p role="status" className="mt-3 text-sm">در حال دریافت مهارت‌ها...</p> : skillsError ? (
          <div role="alert" className="mt-3 text-sm text-[var(--vaka-danger)]">
            {skillsError}
            <button type="button" onClick={() => {
              setSkillsLoading(true);
              setSkillsError("");
              setSkillsRetry(n => n + 1);
            }} className="mr-3 underline">تلاش مجدد</button>
          </div>
        ) : (
          <>
            <label htmlFor="task-skill-search" className="sr-only">جستجوی مهارت</label>
            <input id="task-skill-search" type="search" value={skillSearch} onChange={event => setSkillSearch(event.target.value)} placeholder="جستجوی مهارت..." className={`${inputClassName} mt-3`} />
            <div className="mt-3 grid max-h-64 gap-2 overflow-y-auto sm:grid-cols-2">
              {visibleSkills.map(skill => {
                const selected = data.requiredSkills.some(item => item.skill_id === skill.skill_id);
                return (
                  <label key={skill.skill_id} className={`flex cursor-pointer items-center gap-3 rounded-xl border p-3 text-sm ${selected ? "border-[var(--vaka-primary)] bg-[var(--vaka-primary-soft)]" : "border-[var(--vaka-border-soft)] bg-[var(--vaka-surface)]"}`}>
                    <input type="checkbox" checked={selected} onChange={() => onSkillsChange(selected ? data.requiredSkills.filter(item => item.skill_id !== skill.skill_id) : [...data.requiredSkills, { skill_id: skill.skill_id, name: skill.name, category_id: skill.category_id }])} className="accent-[var(--vaka-primary)]" />
                    <span>{skill.name}</span>
                  </label>
                );
              })}
            </div>
            {visibleSkills.length === 0 && <p className="mt-3 text-sm text-[var(--vaka-text-muted)]">{availableSkills.length === 0 ? "مهارتی برای این دسته‌بندی ثبت نشده است." : "مهارتی مطابق جستجو پیدا نشد."}</p>}
          </>
        )}
      </section>

      {/* شرح کامل کار */}
      <section className="rounded-2xl bg-[var(--vaka-primary-pale)] p-4 sm:p-5">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
          <label htmlFor="task-description" className={labelClassName}>
            <span className="ml-2 text-[var(--vaka-primary)]">●</span>
            شرح کامل کار و انتظارات دقیق
            <span className="mr-1 text-[var(--vaka-danger)]">*</span>
          </label>
        </div>

        <textarea
          id="task-description"
          value={data.description}
          onChange={(event) => onChange("description", event.target.value)}
          rows={6}
          required
          placeholder="لطفاً شرح دهید چه کاری باید انجام شود، چه جزئیاتی اهمیت دارند و چه نتیجه‌ای انتظار دارید..."
          className={`${inputClassName} resize-none leading-7`}
        />

        <div className="mt-3 flex flex-wrap items-start justify-between gap-2">
          <p className="flex-1 text-xs leading-6 text-[var(--vaka-text-muted)]">
            <span className="ml-1 text-[var(--vaka-primary)]">ⓘ</span>
            ذکر جزئیات ابزار مورد نیاز و حساسیت کالا به قیمت‌گذاری بهتر کمک
            می‌کند.
          </p>
        </div>
      </section>

      {/* معیارهای تحویل کار */}
      <section className="rounded-2xl bg-[var(--vaka-primary-pale)] p-4 sm:p-5">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
          <label htmlFor="delivery-criteria" className={labelClassName}>
            <span className="ml-2 text-[var(--vaka-primary)]">●</span>
            معیارهای تحویل کار
            <span className="mr-1 text-[var(--vaka-danger)]">*</span>
          </label>
        </div>

        <textarea
          id="delivery-criteria"
          value={data.deliveryCriteria}
          onChange={(event) =>
            onChange("deliveryCriteria", event.target.value)
          }
          rows={3}
          required
          placeholder="مثلاً تحویل کالا به آدرس مشخص‌شده و ارائه رسید خرید"
          className={`${inputClassName} resize-none leading-7`}
        />

        <p className="mt-3 text-xs leading-6 text-[var(--vaka-text-muted)]">
          مشخص کنید پس از انجام چه مواردی، کار کامل و قابل تأیید محسوب می‌شود.
        </p>
      </section>
    </div>
  );
}