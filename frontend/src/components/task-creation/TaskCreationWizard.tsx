"use client";

import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { publishEmployerTask } from "@/lib/employer-api";
import Step1Details from "./steps/Step1Details";
import Step2Schedule from "./steps/Step2Schedule";
import Step3Location from "./steps/Step3Location";
import Step4Budget from "./steps/Step4Budget";
import Step5Review from "./steps/Step5Review";
import { createTask, apiRequest } from "@/lib/task-api";
import { publishEmployerTask } from "@/lib/employer-api";
import { buildTaskCreatePayload, isValidDateTime } from "@/lib/task-payload";
import { initialTaskFormData, type TaskFormData } from "./types";

const steps = [
  {
    title: "عنوان و مشخصات",
    description: "معرفی و توضیح کار",
    icon: "/icons/step1-clipboard-pen.svg",
  },
  {
    title: "زمان‌بندی و فوریت",
    description: "زمان انجام کار",
    icon: "/icons/step2-clock.svg",
  },
  {
    title: "محدوده مکانی",
    description: "محل انجام کار",
    icon: "/icons/step3-map-pin.svg",
  },
  {
    title: "بودجه و هزینه‌ها",
    description: "هزینه انجام کار",
    icon: "/icons/step4-wallet-cards.svg",
  },
  {
    title: "بررسی و تأیید نهایی",
    description: "مرور اطلاعات",
    icon: "/icons/step5-clipboard-check.svg",
  },
];

type ValidationResult = {
  valid: boolean;
  errors: string[];
};

function normalizeDigits(value: string): string {
  return value
    .replace(/[۰-۹]/g, (digit) => String("۰۱۲۳۴۵۶۷۸۹".indexOf(digit)))
    .replace(/[٠-٩]/g, (digit) => String("٠١٢٣٤٥٦٧٨٩".indexOf(digit)));
}

function isValidCoordinates(latitude: string, longitude: string): boolean {
  if (!latitude || !longitude) return false;

  const lat = Number(latitude);
  const lng = Number(longitude);

  return (
    Number.isFinite(lat) &&
    Number.isFinite(lng) &&
    lat >= -90 &&
    lat <= 90 &&
    lng >= -180 &&
    lng <= 180
  );
}

function isValidAmount(value: string): boolean {
  if (!value.trim()) return false;

  const normalized = normalizeDigits(value).replace(/,/g, "").trim();
  const amount = Number(normalized);

  return Number.isFinite(amount) && amount >= 0;
}

function validateStep(step: number, data: TaskFormData): ValidationResult {
  const errors: string[] = [];

  switch (step) {
    // گام اول: عنوان و مشخصات
    case 0: {
      if (!data.title.trim()) {
        errors.push("عنوان کار را وارد کنید.");
      }

      if (!data.categoryId.trim()) {
        errors.push("دسته‌بندی کار را انتخاب کنید.");
      }

      if (!data.description.trim()) {
        errors.push("شرح کامل کار را وارد کنید.");
      }

      if (!data.deliveryCriteria.trim()) {
        errors.push("معیارهای تحویل کار را مشخص کنید.");
      }

      break;
    }

    // گام دوم: زمان‌بندی
    case 1: {
      const duration = Number(normalizeDigits(data.estimatedDurationMinutes));

      if (
        !data.estimatedDurationMinutes.trim() ||
        !Number.isInteger(duration) ||
        duration < 1 ||
        duration > 300
      ) {
        errors.push("مدت انجام کار باید عددی بین ۱ تا ۳۰۰ دقیقه باشد.");
      }

      if (!["normal", "urgent"].includes(data.urgency)) {
        errors.push("میزان فوریت انجام کار را مشخص کنید.");
      }

      if (!isValidDateTime(data.proposalDeadlineAt)) {
        errors.push("تاریخ و ساعت مهلت دریافت پیشنهادها معتبر نیست.");
      }

      if (!isValidDateTime(data.executionStartTime)) {
        errors.push("تاریخ و ساعت شروع بازه اجرای کار معتبر نیست.");
      }

      if (!isValidDateTime(data.executionWindowEndAt)) {
        errors.push("تاریخ و ساعت پایان بازه انجام کار را مشخص کنید.");
      }

      if (
        isValidDateTime(data.executionStartTime) &&
        isValidDateTime(data.executionWindowEndAt)
      ) {
        const startTime = new Date(data.executionStartTime).getTime();
        const endTime = new Date(data.executionWindowEndAt).getTime();

        if (endTime <= startTime) {
          errors.push("زمان پایان بازه اجرای کار باید بعد از زمان شروع باشد.");
        }
      }

      if (
        isValidDateTime(data.proposalDeadlineAt) &&
        new Date(data.proposalDeadlineAt).getTime() <= Date.now()
      ) {
        errors.push("مهلت دریافت پیشنهادها باید در آینده باشد.");
      }
      if (
        isValidDateTime(data.executionWindowEndAt) &&
        new Date(data.executionWindowEndAt).getTime() <= Date.now()
      ) {
        errors.push("پایان بازه اجرا باید در آینده باشد.");
      }

      // مهلت نهایی انجام کار اختیاری است.
      if (data.deadlineAt.trim() && !isValidDateTime(data.deadlineAt)) {
        errors.push("تاریخ و ساعت مهلت نهایی انجام کار معتبر نیست.");
      }

      break;
    }

    // گام سوم: محدوده مکانی
    case 2: {
      const mode = data.locationMode || "fixed";

      if (mode === "fixed") {
        if (
          !isValidCoordinates(data.locationLatitude, data.locationLongitude)
        ) {
          errors.push(
            "لطفاً محل انجام کار را با انتخاب نقطه روی نقشه ثبت کنید.",
          );
        }

        if (!data.locationAddress.trim()) {
          errors.push("آدرس محل انجام کار ثبت نشده است.");
        }
      } else if (mode === "route") {
        if (!isValidCoordinates(data.originLatitude, data.originLongitude)) {
          errors.push("موقعیت مبدأ را روی نقشه انتخاب کنید.");
        }

        if (!data.originAddress.trim()) {
          errors.push("آدرس مبدأ را وارد کنید.");
        }

        if (
          !isValidCoordinates(
            data.destinationLatitude,
            data.destinationLongitude,
          )
        ) {
          errors.push("موقعیت مقصد را روی نقشه انتخاب کنید.");
        }

        if (!data.destinationAddress.trim()) {
          errors.push("آدرس مقصد را وارد کنید.");
        }
      } else {
        errors.push("نوع محدوده مکانی را به‌درستی انتخاب کنید.");
      }

      break;
    }

    // گام چهارم: بودجه
    case 3: {
      if (!isValidAmount(data.wageBudgetAmount)) {
        errors.push("مبلغ دستمزد را به‌درستی وارد کنید.");
      }

      if (
        data.goodsPurchaseRequired === "true" &&
        !isValidAmount(data.itemCostCapAmount)
      ) {
        errors.push(
          "با توجه به نیاز به خرید کالا، سقف هزینه خرید را مشخص کنید.",
        );
      }

      if (!["true", "false"].includes(data.goodsPurchaseRequired)) {
        errors.push("وضعیت نیاز به خرید کالا را مشخص کنید.");
      }

      if (!["true", "false"].includes(data.invoiceRequired)) {
        errors.push("وضعیت نیاز به فاکتور را مشخص کنید.");
      }

      break;
    }

    default:
      break;
  }

  return {
    valid: errors.length === 0,
    errors,
  };
}

export default function TaskCreationWizard() {
  const [currentStep, setCurrentStep] = useState(0);

  const [formData, setFormData] = useState<TaskFormData>(initialTaskFormData);

  const [validationErrors, setValidationErrors] = useState<string[]>([]);

  const [pending, setPending] = useState<"draft" | "publish" | null>(null);
  const [published, setPublished] = useState(false);
  const busy = useRef(false);
  const draft = useRef<{ id: string; payload: string } | null>(null);
  // کدام عملیات نهایی در حال انجام است: انتشار یا ذخیره پیش‌انتشار
  const [submittingAction, setSubmittingAction] = useState<
    "publish" | "draft" | null
  >(null);

  // اگر کار در بک‌اند ساخته شده اما انتشار شکست خورده باشد، شناسه نگه داشته
  // می‌شود تا تلاش مجدد، کار تکراری نسازد و فقط مرحلهٔ انتشار تکرار شود.
  const [createdTaskId, setCreatedTaskId] = useState<string | null>(null);
  const [createdStatus, setCreatedStatus] = useState("");
  const [isCompleted, setIsCompleted] = useState(false);

  const [submitError, setSubmitError] = useState("");

  const router = useRouter();
  const [success, setSuccess] = useState<"draft" | "publish" | null>(null);
  const successDialog = useRef<HTMLDialogElement>(null);
  const [leaving, setLeaving] = useState(false);

  useEffect(() => {
    if (!success) return;
    const dialog = successDialog.current;
    if (dialog && !dialog.open) dialog.showModal();
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.body.style.overflow = previousOverflow;
    };
  }, [success]);

  function handleFieldChange(
    field: Exclude<keyof TaskFormData, "requiredSkills">,
    value: string,
  ) {
    setFormData((previousData) => ({
      ...previousData,
      [field]: value,
      ...(field === "categoryId"
        ? {
            requiredSkills: previousData.requiredSkills.filter(
              (skill) =>
                skill.category_id === null || skill.category_id === value,
            ),
          }
        : {}),
    }));

    setValidationErrors([]);
    setSubmitError("");
  }

  const isFirstStep = currentStep === 0;
  const isLastStep = currentStep === steps.length - 1;

  function scrollToTop() {
    window.scrollTo({
      top: 0,
      behavior: "smooth",
    });
  }

  function goNext() {
    const result = validateStep(currentStep, formData);

    if (!result.valid) {
      setValidationErrors(result.errors);

      window.setTimeout(() => {
        document.getElementById("task-validation-errors")?.scrollIntoView({
          behavior: "smooth",
          block: "center",
        });
      }, 50);

      return;
    }

    setValidationErrors([]);

    setCurrentStep((step) => Math.min(step + 1, steps.length - 1));

    scrollToTop();
  }

  function goBack() {
    setValidationErrors([]);

    setCurrentStep((step) => Math.max(step - 1, 0));

    scrollToTop();
  }

  function notifyTaskAlreadyCreated() {
    setValidationErrors([
      "این کار قبلاً در سامانه ثبت شده است. برای ویرایش آن از صفحه «کارهای من» استفاده کنید.",
    ]);
  }

  function goToStep(index: number) {
    // اجازه رفتن به مراحل تکمیل‌نشده وجود ندارد.
    if (busy.current || published || success !== null || index > currentStep)
      return;
    if (index > currentStep) return;

    if (createdTaskId && index !== currentStep) {
      notifyTaskAlreadyCreated();
      return;
    }

    setValidationErrors([]);
    setCurrentStep(index);
    scrollToTop();
  }

  function editStep(index: number) {
    if (
      busy.current ||
      published ||
      success !== null ||
      index < 0 ||
      index >= currentStep
    )
      return;
    if (index < 0 || index >= currentStep) return;

    if (createdTaskId) {
      notifyTaskAlreadyCreated();
      return;
    }

    setValidationErrors([]);
    setCurrentStep(index);
    scrollToTop();
  }

  /**
   * ثبت کار در بک‌اند.
   * - draft: POST /api/tasks/ و ماندن در وضعیت DRAFT (پیش‌انتشار)
   * - publish: POST /api/tasks/ و سپس POST /api/tasks/{id}/publish/
   *   (همان endpoint که صفحهٔ «کارهای من» برای انتشار پیش‌نویس استفاده می‌کند)
   */
  async function handleSubmitTask(action: "publish" | "draft") {
    if (submittingAction || isCompleted) return;

    setSubmittingAction(action);
    setSubmitError("");
    setSubmitMessage("");

    let taskId = createdTaskId;
    let status = createdStatus;

    try {
      const payload = buildTaskCreatePayload(formData);
      const createdTask = await createTask(payload);

      setSubmitMessage(`تسک با موفقیت ثبت شد. شناسه: ${createdTask.task_id}`);
    } catch (error) {
      setSubmitError(
        error instanceof Error ? error.message : "انتشار تسک انجام نشد.",
      );
    } finally {
      setSubmittingAction(null);
    }
  }

  return (
    <main className="task-creation-page" dir="rtl">
      <div className="mx-auto w-full max-w-6xl">
        <nav aria-label="مراحل ایجاد کار" className="task-stepper mb-6">
          <ol className="flex min-w-[600px] items-center lg:min-w-0">
            {steps.map((step, index) => {
              const isActive = index === currentStep;
              const isCompleted = index < currentStep;
              const isDisabled =
                index > currentStep ||
                pending !== null ||
                published ||
                success !== null;

              const iconPath = isCompleted ? "/icons/check.svg" : step.icon;

              const iconColor =
                isActive || isCompleted
                  ? "var(--vaka-surface)"
                  : "var(--vaka-text-muted)";

              return (
                <li
                  key={step.title}
                  className="flex min-w-0 flex-1 items-center"
                  aria-current={isActive ? "step" : undefined}
                >
                  <button
                    type="button"
                    onClick={() => goToStep(index)}
                    disabled={isDisabled}
                    aria-label={`رفتن به مرحله ${index + 1}: ${step.title}`}
                    aria-disabled={isDisabled}
                    className={`flex min-w-0 items-center gap-2 text-right ${
                      isDisabled
                        ? "cursor-not-allowed opacity-50"
                        : "cursor-pointer"
                    }`}
                  >
                    <span
                      className={`flex size-10 shrink-0 items-center justify-center rounded-full transition-colors ${
                        isActive || isCompleted
                          ? "bg-[var(--vaka-primary)] text-white shadow-sm"
                          : "bg-[var(--vaka-primary-pale)]"
                      }`}
                    >
                      <span
                        aria-hidden="true"
                        className="block size-5"
                        style={{
                          backgroundColor: iconColor,
                          maskImage: `url("${iconPath}")`,
                          WebkitMaskImage: `url("${iconPath}")`,
                          maskRepeat: "no-repeat",
                          WebkitMaskRepeat: "no-repeat",
                          maskPosition: "center",
                          WebkitMaskPosition: "center",
                          maskSize: "contain",
                          WebkitMaskSize: "contain",
                        }}
                      />
                    </span>

                    <span className="min-w-0">
                      <span
                        className={`block whitespace-nowrap text-[10px] sm:text-xs ${
                          isActive
                            ? "font-semibold text-[var(--vaka-primary)]"
                            : "text-[var(--vaka-text-muted)]"
                        }`}
                      >
                        گام {index + 1}
                      </span>

                      <span
                        className={`mt-1 block whitespace-nowrap text-xs sm:text-sm ${
                          isActive
                            ? "font-bold text-[var(--vaka-text)]"
                            : "text-[var(--vaka-text-secondary)]"
                        }`}
                      >
                        {step.title}
                      </span>
                    </span>
                  </button>

                  {index < steps.length - 1 && (
                    <div
                      aria-hidden="true"
                      className={`mx-3 h-0.5 min-w-3 flex-1 ${
                        isCompleted
                          ? "bg-[var(--vaka-primary-soft)]"
                          : "bg-[var(--vaka-border-soft)]"
                      }`}
                    />
                  )}
                </li>
              );
            })}
          </ol>
        </nav>

        <section className="overflow-hidden rounded-3xl border border-[var(--vaka-border-soft)] bg-[var(--vaka-surface)] shadow-sm">
          <div className="min-h-80 px-5 py-8 sm:px-8 sm:py-10">
            {validationErrors.length > 0 && (
              <div
                id="task-validation-errors"
                role="alert"
                aria-live="assertive"
                className="mb-6 rounded-2xl border border-[var(--vaka-danger)]/30 bg-[var(--vaka-danger)]/5 p-4"
              >
                <div className="mb-3 flex items-center gap-2">
                  <span className="text-lg text-[var(--vaka-danger)]">⚠</span>

                  <h3 className="text-sm font-bold text-[var(--vaka-danger)]">
                    لطفاً موارد زیر را اصلاح کنید:
                  </h3>
                </div>

                <ul className="list-inside list-disc space-y-2 text-sm leading-7 text-[var(--vaka-text)]">
                  {validationErrors.map((error, index) => (
                    <li key={`${index}-${error}`}>{error}</li>
                  ))}
                </ul>
              </div>
            )}

            {currentStep === 0 ? (
              <Step1Details
                data={formData}
                onChange={handleFieldChange}
                onSkillsChange={(requiredSkills) => {
                  setFormData((previous) => ({ ...previous, requiredSkills }));
                  setSubmitError("");
                }}
              />
            ) : currentStep === 1 ? (
              <Step2Schedule data={formData} onChange={handleFieldChange} />
            ) : currentStep === 2 ? (
              <Step3Location data={formData} onChange={handleFieldChange} />
            ) : currentStep === 3 ? (
              <Step4Budget data={formData} onChange={handleFieldChange} />
            ) : (
              <Step5Review
                data={formData}
                onEditStep={editStep}
                onBack={() => editStep(3)}
                onPublish={() => void handleSubmitTask("publish")}
                onSaveDraft={() => void handleSubmitTask("draft")}
                isPublishing={submittingAction === "publish"}
                isSavingDraft={submittingAction === "draft"}
                isLocked={Boolean(createdTaskId)}
                isCompleted={isCompleted}
                submitError={submitError}
              />
            )}
          </div>

          {!isLastStep && (
            <footer className="flex flex-wrap items-center justify-between gap-3 border-t border-[var(--vaka-border-soft)] px-5 py-5 sm:px-8">
              <button
                type="button"
                onClick={goBack}
                disabled={isFirstStep}
                className="rounded-full border border-[var(--vaka-border)] px-5 py-3 text-sm font-semibold text-[var(--vaka-text-secondary)] transition hover:bg-[var(--vaka-primary-pale)] disabled:cursor-not-allowed disabled:opacity-40"
              >
                مرحله قبل
              </button>

              <button
                type="button"
                onClick={goNext}
                className="rounded-full bg-[var(--vaka-primary)] px-6 py-3 text-sm font-semibold text-white shadow-sm transition hover:bg-[var(--vaka-primary-hover)]"
              >
                مرحله بعد: {steps[currentStep + 1].title}
              </button>
            </footer>
          )}
        </section>
      </div>
      {success && (
        <dialog
          ref={successDialog}
          dir="rtl"
          aria-labelledby="task-success-title"
          aria-describedby="task-success-description"
          onCancel={(event) => event.preventDefault()}
          className="fixed inset-0 m-auto w-[calc(100%-2rem)] max-w-sm rounded-3xl border border-[var(--vaka-border-soft)] bg-[var(--vaka-surface)] p-6 text-center text-[var(--vaka-text)] shadow-2xl backdrop:bg-black/40 backdrop:backdrop-blur-sm sm:p-8"
        >
          <div
            className="mx-auto mb-5 flex size-16 items-center justify-center rounded-full bg-[var(--vaka-primary-soft)] text-[var(--vaka-primary)]"
            aria-hidden="true"
          >
            <svg
              width="34"
              height="34"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="2.5"
              strokeLinecap="round"
              strokeLinejoin="round"
            >
              <path d="m5 12 4 4L19 6" />
            </svg>
          </div>
          <h2 id="task-success-title" className="text-xl font-bold leading-9">
            {success === "publish"
              ? "کار شما با موفقیت منتشر شد!"
              : "پیش‌نویس با موفقیت ذخیره شد!"}
          </h2>
          <p
            id="task-success-description"
            className="mt-3 text-sm leading-7 text-[var(--vaka-text-secondary)]"
          >
            {success === "publish"
              ? "کار شما ثبت و منتشر شد. اکنون می‌توانید به صفحه خانه بازگردید."
              : "اطلاعات کار شما ذخیره شد و هنوز منتشر نشده است."}
          </p>
          <button
            type="button"
            autoFocus
            disabled={leaving}
            onClick={() => {
              setLeaving(true);
              router.replace("/");
            }}
            className="mt-6 w-full rounded-full bg-[var(--vaka-primary)] px-6 py-3 text-sm font-bold text-white transition hover:bg-[var(--vaka-primary-hover)] focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-[var(--vaka-primary)] disabled:opacity-60"
          >
            {leaving ? "در حال انتقال..." : "باشه، بازگشت به خانه"}
          </button>
        </dialog>
      )}
    </main>
  );
}
