"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import ProfileSidebar from "@/components/layout/profile/ProfileSidebar";
import { WorkflowIcon, date, money, number } from "@/components/employer-workflow/shared";
import { createDispute, disputeHref, getCompletionFinance, getDispute, getDisputeFile, getEmployerDelivery, getTaskDisputes, type CompletionFinance, type Dispute } from "@/lib/completion-api";
import { Confirm, Evidence, Facts, Section, Upload, errorMessage } from "./CompletionParts";
import styles from "./Completion.module.css";
import TaskRating from "./TaskRating";

const reasons = {
  INCOMPLETE: "انجام ناقص کار",
  QUALITY: "کیفیت نامناسب",
  NOT_AS_DESCRIBED: "مغایرت با توافق اولیه",
  LATE_DELIVERY: "تأخیر در تحویل",
  COMMUNICATION: "مشکل در ارتباط",
  OTHER: "مشکل رسیدهای خرید یا سایر موارد",
};
const statuses: Record<string, string> = { OPEN: "ثبت‌شده", UNDER_REVIEW: "در حال بررسی", DECIDED: "رأی صادر شده", CLOSED: "بسته شده" };
const escrowStatuses: Record<string, string> = { DISPUTED: "قفل شده", HELD: "رزرو شده", RELEASED: "آزاد شده", REFUNDED: "بازپرداخت شده", PARTIALLY_SETTLED: "تسویه جزئی" };
const decisions: Record<string, string> = { FULL_RELEASE: "آزادسازی کامل برای مجری", FULL_REFUND: "بازگشت کامل به کارفرما", PARTIAL_SETTLEMENT: "تسویه جزئی" };

function DisputeLayout({ title, description, details = false, children }: { title: string; description: string; details?: boolean; children: ReactNode }) {
  return <div dir="rtl" className={`${styles.disputeWorkspace} ${details ? styles.disputeDetails : styles.disputeRaise}`}>
    <div className={styles.disputeInner}>
      <header className={styles.heading}><h1>{title}</h1><p>{description}</p></header>
      <div className={styles.disputeLayout}>
        <aside className={styles.disputeSidebar}><ProfileSidebar dispute/></aside>
        <main className={styles.stack}>{children}</main>
      </div>
    </div>
  </div>;
}

export function RaiseDisputePage({ taskId }: { taskId: string }) {
  const router = useRouter();
  const back = `/employer/tasks/${encodeURIComponent(taskId)}/review`;
  const [finance, setFinance] = useState<CompletionFinance | null>(null);
  const [existing, setExisting] = useState<Dispute | null>(null);
  const [subject, setSubject] = useState("");
  const [reason, setReason] = useState("");
  const [description, setDescription] = useState("");
  const [files, setFiles] = useState<File[]>([]);
  const [confirm, setConfirm] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const lock = useRef(false);

  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    void Promise.all([
      getCompletionFinance(taskId, "employer", signal),
      getTaskDisputes(taskId, signal),
      getEmployerDelivery(taskId, signal),
    ]).then(([data, disputes]) => {
      if (signal.aborted) return;
      setFinance(data);
      setExisting(disputes[0] ?? null);
      setError("");
    }).catch(error => {
      if (!signal.aborted) setError(errorMessage(error));
    });
    return () => controller.abort();
  }, [attempt, taskId]);

  const eligible = finance?.task_status === "SUBMITTED" && finance.pending === 0 && !existing;

  async function submit() {
    if (lock.current || !eligible || subject.trim().length < 3 || !reason || description.trim().length < 10) return;
    lock.current = true;
    setBusy(true);
    setError("");
    try {
      const dispute = await createDispute(taskId, { subject: subject.trim(), reason_code: reason, description: description.trim() }, files);
      router.replace(`${disputeHref(taskId, dispute.dispute_id)}?submitted=1`);
    } catch (error) {
      setError(errorMessage(error));
      setConfirm(false);
      setBusy(false);
      lock.current = false;
      try {
        const [dispute] = await getTaskDisputes(taskId);
        if (dispute) setExisting(dispute);
      } catch {
        // Keep the original error visible if the follow-up read also fails.
      }
    }
  }

  return <DisputeLayout title="ثبت شکایت" description="در صورت عدم رضایت از نتیجه کار، می‌توانید شکایت خود را ثبت کنید.">
      {error && <div role="alert" className={styles.danger}>{error} {!finance && <button className="vaka-secondary-button" type="button" onClick={() => setAttempt(value => value + 1)}>تلاش مجدد</button>}</div>}
      {!finance && !error && <p role="status">در حال دریافت اطلاعات تسک…</p>}
      {finance && <section className={`vaka-card ${styles.disputeOverview}`} aria-label="اطلاعات تسک و طرفین">
        <div><span className={styles.taskThumbnail}><WorkflowIcon name="report"/></span><span><strong>{finance.task_title}</strong><small>تسک مرتبط</small></span></div>
        <div><span className={styles.partyThumbnail}><WorkflowIcon name="user"/></span><span><small>کارفرما</small><strong>{finance.employer_name || "—"}</strong></span></div>
        <div><span className={styles.partyThumbnail}><WorkflowIcon name="user"/></span><span><small>مجری</small><strong>{finance.executor_name || "—"}</strong></span></div>
        <div><span><small>مبلغ رزروشده</small><strong>{finance.held === null ? "—" : money(finance.held, finance.currency_code)}</strong></span><WorkflowIcon name="wallet"/></div>
      </section>}
      {existing && <Link className="vaka-primary-button" href={disputeHref(taskId, existing.dispute_id)}>مشاهده شکایت ثبت‌شده</Link>}
      {finance && !eligible && !existing && <p className={styles.warning}>{finance.pending > 0 ? "ابتدا درخواست‌های هزینه در انتظار را بررسی کنید." : "در وضعیت فعلی ثبت شکایت برای این تسک امکان‌پذیر نیست."}</p>}
      {eligible && <form className={styles.stack} onSubmit={event => {
        event.preventDefault();
        if (subject.trim().length < 3 || description.trim().length < 10) {
          setError("موضوع باید حداقل ۳ و توضیحات حداقل ۱۰ نویسه داشته باشد.");
          return;
        }
        setConfirm(true);
      }}>
        <Section title="اطلاعات شکایت" icon="chat">
          <div className={styles.form}>
            <div className={styles.fields}>
              <label><span>موضوع شکایت <b className={styles.required}>*</b></span><select required value={reason} onChange={event => setReason(event.target.value)}><option value="">انتخاب موضوع شکایت</option>{Object.entries(reasons).map(([code, label]) => <option value={code} key={code}>{label}</option>)}</select></label>
              <label><span>دلیل شکایت <b className={styles.required}>*</b></span><input required minLength={3} maxLength={180} value={subject} placeholder="دلیل اصلی شکایت را بنویسید" onChange={event => setSubject(event.target.value)}/></label>
            </div>
            <label><span>توضیحات کامل <b className={styles.required}>*</b></span><span className={styles.countField}><textarea rows={4} required minLength={10} maxLength={10000} value={description} placeholder="لطفاً توضیحات کامل مشکل را اینجا وارد کنید..." onChange={event => setDescription(event.target.value)}/><small>{number(description.length)}/{number(10000)}</small></span></label>
          </div>
        </Section>
        <Section title="مدارک شکایت" icon="clip"><Upload label="برای آپلود فایل‌ها اینجا کلیک کنید" files={files} onChange={setFiles} disabled={busy}/></Section>
        <div className={styles.disputeButtons}><button type="submit" className="vaka-primary-button" disabled={busy}>{busy ? "در حال ثبت…" : "ثبت شکایت"}<WorkflowIcon name="arrow"/></button><Link className="vaka-secondary-button" href={back}>انصراف</Link></div>
      </form>}
      {!eligible && <Link className="vaka-secondary-button" href={back}>بازگشت به بررسی تحویل</Link>}
      {confirm && <Confirm title="تأیید ثبت شکایت" busy={busy} onCancel={() => setConfirm(false)} onConfirm={() => void submit()}>با ثبت شکایت، وجه امانی تا پایان رسیدگی قفل خواهد شد.</Confirm>}
  </DisputeLayout>;
}

export function DisputeDetailsPage({ taskId, disputeId, submitted }: { taskId: string; disputeId: string; submitted: boolean }) {
  const router = useRouter();
  const [data, setData] = useState<Dispute | null>(null);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const download = useCallback((id: string, signal: AbortSignal) => getDisputeFile(taskId, disputeId, id, signal), [taskId, disputeId]);

  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    void getDispute(taskId, disputeId, signal).then(dispute => {
      if (!signal.aborted) {
        setData(dispute);
        setError("");
      }
    }).catch(error => {
      if (!signal.aborted) setError(errorMessage(error));
    });
    return () => controller.abort();
  }, [attempt, taskId, disputeId]);

  return <DisputeLayout title="جزئیات شکایت" description="مشاهده کامل اطلاعات و مدارک ثبت‌شده برای این اختلاف." details>
      {submitted && data && <p className={styles.notice} role="status">شکایت با موفقیت ثبت شد.</p>}
      {error && <div role="alert" className={styles.danger}>{error} <button type="button" className="vaka-secondary-button" onClick={() => setAttempt(value => value + 1)}>تلاش مجدد</button></div>}
      {!data && !error && <p role="status">در حال دریافت جزئیات شکایت…</p>}
      {data && <>
        <Section title="اطلاعات کلی پرونده" className={styles.caseOverview}>
          <Facts rows={[
            ["شناسه شکایت", <bdi key="id" title={data.dispute_id}>{data.dispute_id}</bdi>],
            ["عنوان تسک", data.task_title], ["نام کارفرما", data.employer_name], ["نام مجری", data.executor_name],
          ]}/>
          <dl className={styles.caseMeta}>
            <div><dt>تاریخ ثبت شکایت</dt><dd>{date(data.created_at)}</dd></div>
            <div><dt>مبلغ قفل‌شده</dt><dd>{money(data.escrow_status === "DISPUTED" ? data.held_amount : 0, data.currency_code)}</dd></div>
            <div><dt>وضعیت شکایت</dt><dd><span className={styles.caseStatus}>{statuses[data.status] ?? data.status}</span></dd></div>
            <div><dt>صندوق امانی</dt><dd>{escrowStatuses[data.escrow_status] ?? data.escrow_status}</dd></div>
          </dl>
        </Section>
        <div className={styles.caseSplit}>
          <Section title="جزئیات شکایت" icon="chat" className={styles.caseNarrative}>
            <div><small>دلیل شکایت</small><strong>{reasons[data.reason_code as keyof typeof reasons] ?? data.reason_code}</strong></div>
            <div><small>توضیحات شکایت</small><strong>{data.subject}</strong><p className={styles.description}>{data.description}</p></div>
          </Section>
          <Section title="مدارک ثبت‌شده" icon="clip" className={styles.caseAttachments}><Evidence files={data.evidence} download={download}/></Section>
        </div>
        <Section title="نتیجه داوری" icon="wallet" className={styles.caseDecision}>
          {data.decision ? <>
            <Facts rows={[
              ["تصمیم نهایی", <span key="decision" className={styles.status} title={date(data.decided_at)}>{decisions[data.decision] ?? data.decision}</span>],
              ["دلیل تصمیم داور", data.decision_reason],
              ["مبلغ بازگشتی به کارفرما", money(data.settlement?.refunded_amount ?? data.refund_amount ?? 0, data.currency_code)],
              ["مبلغ آزادشده برای مجری", money(data.settlement?.worker_credit_amount ?? data.release_amount ?? 0, data.currency_code)],
            ]}/>
          </> : <p className={styles.notice}>رأی داور هنوز ثبت نشده است.</p>}
        </Section>
        {data.task_status === "COMPLETED" && <TaskRating taskId={taskId}/>}
        <div className={styles.caseBack}><button type="button" className="vaka-secondary-button" onClick={() => {
          if (document.referrer && new URL(document.referrer).origin === window.location.origin) router.back();
          else router.push("/user/tasks");
        }}>بازگشت به لیست</button></div>
      </>}
  </DisputeLayout>;
}
