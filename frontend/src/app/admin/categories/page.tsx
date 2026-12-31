"use client";

import {
  useEffect,
  useRef,
  useState,
  type FormEvent,
  type ReactNode,
} from "react";

import {
  listManagedCategories,
  getManagedCategory,
  saveManagedCategory,
  type ManagedCategory,
  type CategoryInput,
} from "@/lib/admin-api";

import { errorText } from "@/components/admin/shared";
import styles from "@/components/admin/Admin.module.css";

const emptyForm: CategoryInput = {
  name: "",
  description: null,
  parent_category_id: null,
  is_active: true,
};

type EditorState =
  | { mode: "create"; parentId: string | null }
  | { mode: "edit"; id: string }
  | null;

export default function Page() {
  const [items, setItems] = useState<ManagedCategory[] | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [retry, setRetry] = useState(0);

  const actionLock = useRef(false);

  const [editor, setEditor] = useState<EditorState>(null);
  const [form, setForm] = useState<CategoryInput>(emptyForm);

  useEffect(() => {
    const controller = new AbortController();

    listManagedCategories(controller.signal)
      .then((data) => {
        if (!controller.signal.aborted) {
          setItems(data);
        }
      })
      .catch((err) => {
        if (!controller.signal.aborted) {
          setError(errorText(err));
        }
      });

    return () => controller.abort();
  }, [retry]);

  async function run(action: () => Promise<void>) {
    if (actionLock.current) return;

    actionLock.current = true;
    setBusy(true);
    setError("");

    try {
      await action();
    } catch (err) {
      setError(errorText(err));
    } finally {
      actionLock.current = false;
      setBusy(false);
    }
  }

  function reload() {
    setItems(null);
    setRetry((value) => value + 1);
  }

  function openCreate(parentId: string | null = null) {
    if (actionLock.current) return;

    setError("");
    setForm({
      ...emptyForm,
      parent_category_id: parentId,
    });

    setEditor({ mode: "create", parentId });
  }

  async function openEdit(categoryId: string) {
    await run(async () => {
      const category = await getManagedCategory(categoryId);

      setForm({
        name: category.name,
        description: category.description,
        parent_category_id: category.parent_category_id,
        is_active: category.is_active,
      });

      setEditor({
        mode: "edit",
        id: categoryId,
      });
    });
  }

  function closeEditor() {
    setEditor(null);
    setForm(emptyForm);
  }

  async function submitForm(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();

    if (!form.name.trim()) return;

    await run(async () => {
      await saveManagedCategory(
        {
          ...form,
          name: form.name.trim(),
          description: form.description?.trim() || null,
        },
        editor?.mode === "edit" ? editor.id : undefined,
      );

      closeEditor();
      reload();
    });
  }

  function getDescendantIds(categoryId: string): Set<string> {
    const result = new Set<string>();

    function collect(parentId: string) {
      items
        ?.filter((item) => item.parent_category_id === parentId)
        .forEach((child) => {
          if (!result.has(child.category_id)) {
            result.add(child.category_id);
            collect(child.category_id);
          }
        });
    }

    collect(categoryId);
    return result;
  }

  function renderEditor(): ReactNode {
    if (!editor) return null;

    const excludedIds =
      editor.mode === "edit"
        ? new Set([
            editor.id,
            ...getDescendantIds(editor.id),
          ])
        : new Set<string>();

    const availableParents = items?.filter(
      (item) => !excludedIds.has(item.category_id),
    );

    return (
      <div className={styles.categoryFormCard}>
        <h3 className={styles.categoryFormHeading}>
          {editor.mode === "edit"
            ? "ویرایش دسته‌بندی"
            : editor.parentId
              ? "افزودن زیرمجموعه"
              : "افزودن دسته اصلی"}
        </h3>

        <form
          className={styles.categoryForm}
          onSubmit={submitForm}
        >
          <fieldset disabled={busy}>
            <label>
              نام دسته‌بندی

              <input
                required
                maxLength={120}
                value={form.name}
                onChange={(event) =>
                  setForm({
                    ...form,
                    name: event.target.value,
                  })
                }
              />
            </label>

            <label>
              توضیحات

              <textarea
                value={form.description ?? ""}
                onChange={(event) =>
                  setForm({
                    ...form,
                    description: event.target.value || null,
                  })
                }
              />
            </label>

            <label>
              دسته والد

              <select
                value={form.parent_category_id ?? ""}
                onChange={(event) =>
                  setForm({
                    ...form,
                    parent_category_id:
                      event.target.value || null,
                  })
                }
              >
                <option value="">
                  بدون والد (دسته اصلی)
                </option>

                {availableParents?.map((item) => (
                  <option
                    key={item.category_id}
                    value={item.category_id}
                  >
                    {item.name}
                  </option>
                ))}
              </select>
            </label>

            <div className={styles.categoryFormActions}>
              <button
                type="submit"
                className={styles.categoryButton}
                disabled={busy || !form.name.trim()}
              >
                {busy ? "در حال ذخیره..." : "ذخیره"}
              </button>

              <button
                type="button"
                className={styles.categoryButton}
                disabled={busy}
                onClick={closeEditor}
              >
                انصراف
              </button>
            </div>
          </fieldset>
        </form>
      </div>
    );
  }

  function renderTree(
    parentId: string | null,
    ancestors: Set<string> = new Set(),
  ): ReactNode {
    const children = items?.filter(
      (item) => item.parent_category_id === parentId,
    );

    if (!children?.length) return null;

    return children.map((item) => {
      if (ancestors.has(item.category_id)) return null;

      const nextAncestors = new Set(ancestors);
      nextAncestors.add(item.category_id);

      const isRoot = parentId === null;

      const isEditing =
        editor?.mode === "edit" &&
        editor.id === item.category_id;

      const isAddingChild =
        editor?.mode === "create" &&
        editor.parentId === item.category_id;

      return (
        <div
          key={item.category_id}
          className={
            isRoot
              ? styles.categoryRootCard
              : styles.categoryNestedItem
          }
        >
          <div
            className={`${styles.categoryRow} ${
              isRoot
                ? styles.categoryRoot
                : styles.categoryChild
            }`}
          >
            <div className={styles.categoryInfo}>
              <div className={styles.categoryNameBlock}>
                <strong>{item.name}</strong>

                {item.description && (
                  <p className={styles.categoryDescription}>
                    {item.description}
                  </p>
                )}
              </div>
            </div>

            <div className={styles.categoryActions}>
              <button
                type="button"
                className={styles.categoryButton}
                disabled={busy}
                onClick={() => void openEdit(item.category_id)}
              >
                {busy &&
                editor?.mode === "edit" &&
                editor.id === item.category_id
                  ? "در حال دریافت..."
                  : "ویرایش"}
              </button>

              <button
                type="button"
                className={styles.categoryButton}
                disabled={busy}
                onClick={() => openCreate(item.category_id)}
              >
                افزودن زیرمجموعه
              </button>
            </div>
          </div>

          {isEditing && renderEditor()}
          {isAddingChild && renderEditor()}

          <div className={styles.categoryChildren}>
            {renderTree(item.category_id, nextAncestors)}
          </div>
        </div>
      );
    });
  }

  const isAddingRoot =
    editor?.mode === "create" &&
    editor.parentId === null;

  return (
    <main className={`${styles.page} ${styles.categoryPage}`}>
      <div className={styles.container}>
        <div className={styles.categoryHeading}>
          <div className={styles.categoryTitleBlock}>
            <div className={styles.categoryTitleText}>
              <h1>مدیریت دسته‌بندی کارها</h1>

              <p>
                از این بخش می‌توانید دسته‌بندی‌های کارها را مدیریت کنید
              </p>
            </div>
          </div>

          <div className={styles.categoryHeaderActions}>
            <button
              type="button"
              className="vaka-primary-button"
              disabled={busy}
              onClick={() => openCreate(null)}
            >
              افزودن دسته‌بندی اصلی
            </button>

            <button
              type="button"
              className="vaka-primary-button"
              disabled={busy}
              onClick={() => {
                setError("");
                reload();
              }}
            >
              به‌روزرسانی
            </button>
          </div>
        </div>

        {error && (
          <p
            className={styles.categoryError}
            role="alert"
          >
            {error}
          </p>
        )}

        {isAddingRoot && renderEditor()}

        <div className={styles.categoryContentLayout}>
          <section className={styles.categoryTree}>
            {!items ? (
              <div className={styles.categoryListCard}>
                <p className={styles.categoryMessage}>
                  در حال دریافت دسته‌بندی‌ها...
                </p>
              </div>
            ) : items.length === 0 ? (
              <div className={styles.categoryListCard}>
                <p className={styles.categoryEmpty}>
                  هنوز دسته‌بندی‌ای ثبت نشده است.
                </p>
              </div>
            ) : (
              renderTree(null)
            )}
          </section>
        </div>
      </div>
    </main>
  );
}