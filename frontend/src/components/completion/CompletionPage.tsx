"use client";

import Link from "next/link";
import TaskRating from "./TaskRating";
import { useCallback, useEffect, useRef, useState } from "react";
import ExpenseClaims from "@/components/employer-workflow/ExpenseClaims";
import { Card, WorkflowIcon, date, money, number, statusLabels } from "@/components/employer-workflow/shared";
import { approveDelivery, disputeHref, getCompletionFinance, getEmployerDelivery, getTaskDisputes, type CompletionFinance, type Dispute } from "@/lib/completion-api";
import { getDelivery, submitDelivery, type Delivery } from "@/lib/executor-api";
import { ApiRequestError } from "@/lib/task-api";
import { Confirm, Facts, Finance, Section, StageHeading, errorMessage } from "./CompletionParts";
import { CompletionDocuments } from "./CompletionDocuments";
import styles from "./Completion.module.css";

type Props = { taskId: string; mode: "worker" | "employer" };
const workerSteps = ["گزارش و مدارک", "آزادسازی‌های قبلی", "خلاصه مالی و ارسال"];
const employerSteps = ["بررسی نتیجه کار", "آزادسازی‌های قبلی", "تسویه نهایی و تأیید"];
export default function CompletionPage({ taskId, mode }: Props) {
  const employer = mode === "employer";
  const encoded = encodeURIComponent(taskId);
  const [finance, setFinance] = useState<CompletionFinance | null>(null);
  const [delivery, setDelivery] = useState<Delivery | null>(null);
  const [dispute, setDispute] = useState<Dispute | null>(null);
  const [step, setStep] = useState(0);
  const [summary, setSummary] = useState("");
  const [links, setLinks] = useState<string[]>([]);
  const [confirmed, setConfirmed] = useState(false);
  const [confirm, setConfirm] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [loadError, setLoadError] = useState("");
  const [notice, setNotice] = useState("");
  const [revision, setRevision] = useState(0);
  const locked = useRef(false);
  const reload = useCallback(() => setRevision(value => value + 1), []);

  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    async function load() {
      try {
        const [financial, report] = await Promise.all([
          getCompletionFinance(taskId, mode, signal),
          (employer ? getEmployerDelivery : getDelivery)(taskId, signal).catch(error => {
            if (error instanceof ApiRequestError && error.status === 404) return null;
            throw error;
          }),
        ]);
        if (signal.aborted) return;
        setFinance(current => current?.task_status === "COMPLETED" && financial.task_status === "COMPLETED"
          ? {
            ...financial,
            worker_net_wage: financial.worker_net_wage ?? current.worker_net_wage,
            employer_refund: financial.employer_refund ?? current.employer_refund,
          }
          : financial);
        setDelivery(report);
        setLoadError("");
        if (["DISPUTED", "COMPLETED", "CANCELLED"].includes(financial.task_status)) {
          const cases = await getTaskDisputes(taskId, signal);
          if (!signal.aborted) {
            const dispute = cases[0] ?? null;
            setDispute(dispute);
            if (dispute?.escrow_status === "DISPUTED") setFinance(current => current ? {...current, held: dispute.held_amount} : current);
          }
        }
      } catch (error) {
        if (!signal.aborted) setLoadError(errorMessage(error));
      }
    }
    void load();
    return () => controller.abort();
  }, [employer, mode, revision, taskId]);

  const state = finance?.task_status;
  const back = employer ? `/employer/tasks/${encoded}/tracking`
    : state === "IN_PROGRESS" || state === "ASSIGNED" ? `/user/tasks/${encoded}` : "/user/tasks";
  const canSubmit = !employer && state === "IN_PROGRESS" && !delivery;
  const canReview = employer && (state === "SUBMITTED" || state === "APPROVED") && !!delivery;
  const pending = finance?.pending ?? 0;
  const name = employer ? finance?.executor_name : finance?.employer_name;
  const avatar = finance?.counterparty_avatar;
  const amount = (value: number | null) => value === null || !finance ? "—" : money(value, finance.currency_code);
  const escrowTotal = finance?.held == null ? null : finance.held + finance.reimbursed;
  const statusLabel = statusLabels[delivery?.status === "SUBMITTED" && state === "IN_PROGRESS" ? "SUBMITTED" : state ?? ""] ?? state;

  async function complete() {
    if (locked.current || !confirmed || (employer ? !canReview || pending > 0 : !canSubmit || !summary.trim())) return;
    locked.current = true;
    setBusy(true);
    setError("");
    try {
      if (employer) {
        const result = await approveDelivery(taskId);
        setFinance(current => current ? {
          ...current, task_status: result.task_status, held: 0,
          worker_net_wage: result.worker_labor_paid, employer_refund: result.unused_expenses_refunded,
        } : current);
        setNotice("تحویل تأیید شد و تسویه در کیف پول‌ها انجام شد.");
      } else {
        setDelivery(await submitDelivery(taskId, { summary: summary.trim(), evidence_urls: links }));
        setSummary("");
        setLinks([]);
        setNotice("گزارش پایان کار ارسال شد و در انتظار تأیید کارفرماست.");
      }
    } catch (error) {
      setError(errorMessage(error));
    } finally {
      setConfirm(false);
      setBusy(false);
      locked.current = false;
      reload();
    }
  }

  const title = employer ? "بررسی نتیجه نهایی و تأیید تحویل" : "پایان کار و ارسال نتیجه";
  return <div dir="rtl" className={`${styles.workspace} ${styles.completionWorkspace}`}><div className={styles.inner}>
    <h1 className="sr-only">{title}{finance && `، ${finance.task_title}`}</h1>
    {!finance && <Section title={loadError ? "دریافت اطلاعات ناموفق بود" : "در حال دریافت اطلاعات"}>
      {loadError && <p role="alert" className={styles.danger}>{loadError}</p>}
      <div className={styles.actions}><Link className="vaka-secondary-button" href={back}>بازگشت به تسک</Link>{loadError && <button type="button" className="vaka-primary-button" onClick={reload}>تلاش مجدد</button>}</div>
    </Section>}
    {finance && <div className={styles.layout}>
      <aside className={`${styles.stack} ${styles.completionAside}`}>
        <Card className={`${styles.portrait} ${employer ? styles.executorPortrait : ""}`}>
          <div className={styles.avatarFrame}>
          {/* The profile API can return an uploaded avatar from the backend. */}
          {/* eslint-disable-next-line @next/next/no-img-element */}
            {avatar ? <img src={avatar} alt=""/> : <span className={styles.placeholder}><WorkflowIcon name="user"/></span>}
            {finance.counterparty_verified && <span className={styles.avatarCheck}><WorkflowIcon name="check"/></span>}
          </div>
          <h2>{name || (employer ? "مجری" : "کارفرما")}</h2>
          <div className={styles.profileBadges}>
            <span className={styles.status}>{employer ? "مجری" : finance.counterparty_verified ? "کارفرما تأیید شده" : "کارفرما"}</span>
            {finance.counterparty_verified && <span>{employer ? "احراز هویت شده" : "عضو واکا"}</span>}
          </div>
          <dl className={styles.profileStats}>
            <div><dt>{employer ? "امتیاز کارفرمایی" : "امتیاز کاربران"}</dt><dd>{finance.counterparty_rating != null ? <><span>★</span> {number(finance.counterparty_rating)}</> : "—"}</dd></div>
            <div><dt>{employer ? "پروژه‌های موفق" : "انجام موفق"}</dt><dd>{finance.counterparty_completed != null ? `${number(finance.counterparty_completed)} تسک` : "—"}</dd></div>
          </dl>
          <div className={styles.profileActions}>
            {finance.conversation_url ? <a href={finance.conversation_url}><WorkflowIcon name="chat"/>گفتگوی آنلاین</a> : <button type="button" disabled><WorkflowIcon name="chat"/>گفتگوی آنلاین</button>}
            {finance.counterparty_profile ? <Link href={finance.counterparty_profile}><WorkflowIcon name="user"/>پروفایل {employer ? "مجری" : "کارفرما"}</Link> : <button type="button" disabled><WorkflowIcon name="user"/>پروفایل {employer ? "مجری" : "کارفرما"}</button>}
          </div>
        </Card>
        <Finance finance={finance} employer={employer}/>
      </aside>
      <main className={styles.stack}>
        {state === "COMPLETED" && <TaskRating key={taskId} taskId={taskId} onRated={reload} />}
        <nav className={styles.tabs} aria-label="مراحل پایان کار">{(employer ? employerSteps : workerSteps).map((label, index) => <button key={label} type="button" aria-current={index === step ? "step" : undefined} onClick={() => setStep(index)}><WorkflowIcon name={index === 0 ? employer ? "check" : "report" : index === 1 ? "receipt" : "wallet"}/>{number(index + 1)}. {label}</button>)}</nav>
        {loadError && <div className={styles.danger} role="alert">{loadError} <button type="button" className="vaka-secondary-button" onClick={reload}>به‌روزرسانی</button></div>}
        {error && <p className={styles.danger} role="alert">{error}</p>}
        {notice && <p className={styles.notice} role="status">{notice}</p>}
        {step === 0 && <Card className={styles.stageCard}>
          <StageHeading
            title={employer ? "گزارش و نتیجه نهایی کار مجری" : "گزارش نهایی انجام کار"}
            description={employer ? "جزئیات اجرا، تصاویر و مدارک تحویل را بررسی کنید." : "توضیحات اجرا، تصاویر نتیجه نهایی و مدارک تحویل را ثبت کنید."}
            badge={delivery ? `تاریخ ثبت پایان کار: ${date(delivery.created_at)}` : finance.started_at ? `تاریخ شروع: ${date(finance.started_at)}` : undefined}
          />
          {delivery ? <>
            <div className={styles.summaryPanel}><strong>توضیحات پایان کار مجری</strong><p className={styles.description}>{delivery.summary}</p></div>
            <CompletionDocuments links={delivery.evidence_urls}/>
          </> : canSubmit ? <>
            <div className={`${styles.form} ${styles.reportForm}`}><label><span>توضیحات کار انجام‌شده <b>*</b></span>
              <textarea value={summary} onChange={event => setSummary(event.target.value)} rows={3} maxLength={10000} placeholder="خلاصه نتیجه کار را وارد کنید."/>
            </label></div>
            <CompletionDocuments links={links} onChange={setLinks}/>
          </> : <p className={styles.muted}>گزارش پایان کار هنوز ثبت نشده است.</p>}
          <footer className={`${styles.stageFooter} ${styles.forwardOnly}`}>
            <button type="button" className="vaka-primary-button" onClick={() => setStep(1)}>{employer ? "ادامه به بررسی هزینه‌ها" : "ادامه به هزینه‌های خرید"}<WorkflowIcon name="arrow"/></button>
          </footer>
        </Card>}
        <div hidden={step !== 1}>
          <ExpenseClaims taskId={taskId} mode={mode} canSubmit={canSubmit && finance.purchase_budget > 0 && finance.currency_code === "IRR"} canReview={canReview} checkDuplicates onChange={reload}
            completion={{ held: finance.held, reserved: escrowTotal, currency: finance.currency_code,
              footer: <footer className={styles.stageFooter}>
                <button type="button" className="vaka-secondary-button" onClick={() => setStep(0)}>مرحله قبل</button>
                <button type="button" className="vaka-primary-button" onClick={() => setStep(2)}>{employer ? "ادامه به تسویه نهایی و تأیید" : "ادامه به خلاصه مالی و ارسال"}<WorkflowIcon name="arrow"/></button>
              </footer>,
            }}
          />
        </div>
        {step === 2 && <Card className={styles.stageCard}>
          <StageHeading title={employer ? "مرور کلی، تسویه نهایی و تأیید تحویل کار" : "مرور کلی و ارسال نهایی پایان کار"} description={employer ? "گزارش ارسالی مجری، مدارک تحویل و ارقام تسویه را پیش از آزادسازی وجه بررسی کنید." : "اطلاعات گزارش، هزینه‌های خرید و ارقام نهایی تسویه را پیش از ارسال بررسی کنید."} badge="گام پایانی"/>
          <section className={styles.summaryPanel}>
            <div className={styles.summaryHeading}><h3><WorkflowIcon name={employer ? "check" : "report"}/>خلاصه گزارش و مدارک تحویل</h3><button type="button" onClick={() => setStep(0)}>{employer || delivery ? "مرور نتیجه کار" : "ویرایش گزارش"}</button></div>
            <p className={styles.description}>{delivery?.summary || summary.trim() || "توضیحات گزارش هنوز وارد نشده است."}</p>
            <CompletionDocuments links={delivery?.evidence_urls ?? links} compact/>
          </section>
          <section className={styles.summaryPanel}>
            <div className={styles.summaryHeading}><h3><WorkflowIcon name="receipt"/>خلاصه وضعیت آزادسازی وجه {finance.claims_count != null && `(${number(finance.claims_count)} درخواست)`}</h3><button type="button" onClick={() => setStep(1)}>مرور آزادسازی‌ها</button></div>
            <Facts rows={[
              ["کل مبلغ صندوق امن", amount(escrowTotal)],
              ["قبلاً آزادشده", amount(finance.reimbursed)],
              ["باقی‌مانده جهت تسویه", amount(finance.held)],
            ]}/>
          </section>
          <section className={`${styles.summaryPanel} ${styles.settlementAmounts}`} aria-label="خلاصه مالی نهایی">
            <dl>
              <div><dt>کل مبلغ توافق‌شده در صندوق امن</dt><dd>{amount(escrowTotal)}</dd></div>
              <div><dt>خرید بازپرداخت‌شده در مراحل قبل</dt><dd>{amount(finance.reimbursed)}</dd></div>
              {pending > 0 && <div><dt>هزینه در انتظار بررسی</dt><dd>{amount(pending)}</dd></div>}
              <div><dt>{finance.employer_refund !== null ? "بازگشت به کارفرما" : "بودجه استفاده‌نشده خرید"}</dt><dd>{amount(finance.employer_refund ?? finance.unused_purchase_budget)}</dd></div>
              {state !== "IN_PROGRESS" && state !== "SUBMITTED" && <div><dt>وضعیت تسک</dt><dd>{statusLabel}</dd></div>}
              <div><dt>{state === "COMPLETED" ? "دستمزد خالص پرداخت‌شده" : employer && finance.worker_net_wage === null ? "باقی‌مانده در صندوق امن" : "مبلغ قابل دریافت پس از تأیید پایان کار"}</dt><dd>{amount(employer ? finance.worker_net_wage ?? finance.held : finance.worker_net_wage)}</dd></div>
            </dl>
          </section>
          {employer && pending > 0 && <p className={styles.warning}>برای تأیید تحویل یا ثبت شکایت، درخواست‌های هزینه در انتظار را بررسی کنید.</p>}
          {!employer && canSubmit && !summary.trim() && <p className={styles.warning}>ابتدا توضیحات گزارش پایان کار را وارد کنید.</p>}
          {delivery && !employer && (state === "SUBMITTED" || state === "IN_PROGRESS") && <p className={styles.notice}>در انتظار تأیید کارفرما</p>}
          {state === "COMPLETED" && <p className={styles.notice}>تسک تکمیل شده است.</p>}
          {(canSubmit || canReview) && <label className={styles.acknowledgment}>
            <input type="checkbox" checked={confirmed} onChange={event => setConfirmed(event.target.checked)}/>
            {employer ? "نتیجه نهایی کار، مدارک تحویل و ارقام تسویه فوق را بررسی و تأیید می‌کنم." : "صحت گزارش کار، مدارک تحویل و ارقام مالی فوق را تأیید می‌کنم."}
          </label>}
          <footer className={styles.stageFooter}>
            <button type="button" className="vaka-secondary-button" onClick={() => setStep(1)}>مرحله قبل</button>
            <div>
              {canReview && state === "SUBMITTED" && pending === 0 && !loadError && <Link className={`vaka-secondary-button ${styles.disputeAction}`} href={`/employer/tasks/${encoded}/dispute`}>ثبت شکایت</Link>}
              {dispute && <Link className="vaka-secondary-button" href={disputeHref(taskId, dispute.dispute_id)}>جزئیات شکایت</Link>}
              {canSubmit && <button className="vaka-primary-button" disabled={busy || !confirmed || !!loadError || !summary.trim()} onClick={() => setConfirm(true)}><WorkflowIcon name="check"/>ارسال پایان کار</button>}
              {canReview && <button className="vaka-primary-button" disabled={busy || !confirmed || !!loadError || pending > 0} onClick={() => setConfirm(true)}><WorkflowIcon name="check"/>تأیید پایان کار و آزادسازی وجه</button>}
              {!canSubmit && !canReview && <Link className="vaka-secondary-button" href={back}>بازگشت به تسک</Link>}
            </div>
          </footer>
        </Card>}
      </main>
    </div>}
    {confirm && <Confirm title={employer ? "تأیید تحویل و تسویه" : "تأیید ارسال پایان کار"} busy={busy} onCancel={() => setConfirm(false)} onConfirm={() => void complete()}>
      {employer ? "با تأیید، دستمزد خالص به کیف پول مجری منتقل می‌شود و بودجه خرید استفاده‌نشده به کیف پول کارفرما بازمی‌گردد." : "گزارش و مدارک برای کارفرما ارسال می‌شوند و گزارش ارسالی قابل ویرایش نیست."}
    </Confirm>}
  </div></div>;
}
