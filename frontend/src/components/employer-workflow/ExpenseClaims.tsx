"use client";
import { useEffect, useRef, useState, type FormEvent, type ReactNode } from "react";
import { assertNewExpenseReceipts, createExpenseClaim, decideExpenseClaim, getExpenseClaims, getExpenseReceipt, type ExpenseClaim } from "@/lib/expense-api";
import { normalizeDigits } from "@/lib/task-payload";
import { StageHeading } from "@/components/completion/CompletionParts";
import completionStyles from "@/components/completion/Completion.module.css";
import { Card, WorkflowIcon, date, money, number } from "./shared";
import styles from "./Workflow.module.css";
import expense from "./EmployerExpenseClaims.module.css";

export default function ExpenseClaims({taskId,mode,canSubmit=true,canReview=true,checkDuplicates=false,onChange,completion}: {taskId:string;mode:"employer"|"worker";canSubmit?:boolean;canReview?:boolean;checkDuplicates?:boolean;onChange?:()=>void;completion?:{held:number|null;reserved:number|null;currency:string;footer:ReactNode}}) {
  const [claims,setClaims] = useState<ExpenseClaim[]|null>(null);
  const [loadError,setLoadError] = useState("");
  const [actionError,setActionError] = useState("");
  const [revision,setRevision] = useState(0);
  const [busy,setBusy] = useState(false);
  const [amount,setAmount] = useState("");
  const [description,setDescription] = useState("");
  const [files,setFiles] = useState<File[]>([]);
  const [preview,setPreview] = useState<string|null>(null);
  const [decision,setDecision] = useState<{claim:ExpenseClaim;kind:"approve"|"reject"}|null>(null);
  const [reason,setReason] = useState("");
  const input = useRef<HTMLInputElement>(null);
  const lock = useRef(false);
  useEffect(()=>{
    const controller = new AbortController(); let live = true; let running = false;
    async function load(){ if(running)return; running=true;try {const data=await getExpenseClaims(taskId,controller.signal);if(live){setClaims(data);setLoadError("");}}catch(e){if(live)setLoadError(e instanceof Error?e.message:"دریافت درخواست هزینه ناموفق بود.");}finally{running=false;} }
    void load(); const timer=window.setInterval(()=>void load(),30000);
    return()=>{live=false;controller.abort();window.clearInterval(timer);};
  },[taskId,revision]);
  useEffect(()=>()=>{if(preview)URL.revokeObjectURL(preview);},[preview]);
  function reload(){setRevision(n=>n+1);}
  async function run(action:()=>Promise<void>){if(lock.current)return;lock.current=true;setBusy(true);setActionError("");try{await action();reload();}catch(e){setActionError(e instanceof Error?e.message:"عملیات ناموفق بود.");reload();}finally{lock.current=false;setBusy(false);}}
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const digits = normalizeDigits(amount).replace(/[٬،,\s]/g, "");
    const irr = Number(digits) * 10;
    if (!/^\d+$/.test(digits) || !Number.isSafeInteger(irr) || irr <= 0 || !description.trim() || files.length < 1 || files.length > 3) {
      setActionError("مبلغ معتبر، توضیح و یک تا سه تصویر فاکتور الزامی است.");
      return;
    }
    void run(async () => {
      if (checkDuplicates) await assertNewExpenseReceipts(taskId, files);
      await createExpenseClaim(taskId, irr, description.trim(), files);
      setAmount("");
      setDescription("");
      setFiles([]);
      if (input.current) input.current.value = "";
      onChange?.();
    });
  }
  const pending=claims?.filter(c=>c.status==="PENDING").length;
  const isEmployer=mode==="employer";
  const total = (status: ExpenseClaim["status"]) => claims?.filter(claim => claim.status === status).reduce((sum, claim) => sum + claim.amount_irr, 0) ?? null;
  const openReceipt = (claimId: string, receiptId: string) => void run(async () => {
    const blob = await getExpenseReceipt(taskId, claimId, receiptId);
    if (!/^image\/(jpeg|png|webp)$/.test(blob.type)) throw new Error("فرمت تصویر فاکتور معتبر نیست.");
    setPreview(URL.createObjectURL(blob));
  });
  const review = (claim: ExpenseClaim) => isEmployer && canReview && claim.status === "PENDING" && <div className={completion ? completionStyles.claimReview : `${styles.actions} ${expense.decisions}`}>
    <button type="button" className="vaka-primary-button" disabled={busy || !!loadError} onClick={() => {setReason(""); setDecision({claim, kind:"approve"});}}>{completion ? "تأیید هزینه" : "تأیید هزینه و بازپرداخت"}</button>
    <button type="button" className="vaka-secondary-button" disabled={busy || !!loadError} onClick={() => {setReason(""); setDecision({claim, kind:"reject"});}}>رد درخواست</button>
  </div>;
  const claimForm = <form className={styles.claimForm} onSubmit={submit}><label>مبلغ درخواست (تومان)<input inputMode="numeric" dir="ltr" required value={amount} onChange={e => setAmount(normalizeDigits(e.target.value).replace(/\d/g, digit => "۰۱۲۳۴۵۶۷۸۹"[Number(digit)]))}/></label><label>توضیح هزینه<textarea required maxLength={2000} value={description} onChange={e=>setDescription(e.target.value)}/></label><label>تصاویر فاکتور (۱ تا ۳ فایل)<input ref={input} type="file" required accept="image/jpeg,image/png,image/webp" multiple onChange={e=>setFiles(Array.from(e.target.files||[]))}/></label><button type="submit" disabled={busy||!!loadError||!claims} className="vaka-primary-button">{busy?"در حال ارسال...":"ارسال درخواست آزادسازی هزینه"}</button></form>;

  return <Card className={completion ? completionStyles.stageCard : isEmployer ? expense.card : ""}>
    {completion ? <StageHeading
      title={isEmployer ? "سوابق آزادسازی وجه و مانده صندوق امن" : "وضعیت آزادسازی‌های قبلی و مانده وجه"}
      description={isEmployer ? "مبالغ پرداخت‌شده در مراحل قبل و مانده وجه در صندوق امن را بررسی کنید." : "بخشی از وجه در مراحل قبل آزاد شده و مانده آن در پایان کار تسویه می‌شود."}
      badge={!isEmployer ? "سقف ثابت صندوق امن" : undefined}
    /> : <>
    <div className={`${styles.header} ${isEmployer?expense.header:""}`}><h2 className={styles.iconHeading}><span><WorkflowIcon name="receipt"/></span>درخواست آزادسازی هزینه و فاکتور</h2>{pending!==undefined&&<span className={`${styles.badge} ${pending?styles.warning:styles.success}`}>{pending?`${number(pending)} در انتظار بررسی`:"بدون درخواست معلق"}</span>}</div>
    {isEmployer ? <div className={expense.toolbar}>
      <p className={styles.muted}>بازپرداخت هزینه خرید از سقف هزینه رزرو شده؛ جدا از دستمزد و تسویه نهایی.</p>
      <button type="button" className={`vaka-secondary-button ${expense.refresh}`} disabled={busy} onClick={reload}>
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M20 11a8 8 0 0 0-14-5L3 9m0 0V4m0 5h5M4 13a8 8 0 0 0 14 5l3-3m0 0v5m0-5h-5"/></svg>
        به‌روزرسانی
      </button>
    </div> : <p className={styles.muted}>بازپرداخت هزینه خرید از سقف هزینه رزرو شده؛ جدا از دستمزد و تسویه نهایی.</p>}
    </>}
    {loadError&&<p role="alert" className={styles.error}>{loadError}</p>}{actionError&&<p role="alert" className={styles.error}>{actionError}</p>}
    {!isEmployer&&!completion&&<button type="button" className="vaka-secondary-button" disabled={busy} onClick={reload}>به‌روزرسانی درخواست‌ها</button>}
    {!claims&&!loadError&&<p role="status">در حال دریافت درخواست‌ها...</p>}{claims?.length===0&&!loadError&&<p className={`vaka-panel ${styles.contact}`}>هنوز درخواست هزینه‌ای ثبت نشده است.</p>}
    {completion && <dl className={`${completionStyles.expenseTotals} ${isEmployer ? completionStyles.employerTotals : ""}`}>
      {(isEmployer ? [
        ["مجموع مبالغ قبلاً آزادشده", total("APPROVED"), "paid"],
        ["باقی‌مانده در صندوق امن (جهت تسویه)", completion.held, "pending"],
      ] as const : [
        ["کل مبلغ تسک", completion.reserved, "total"],
        ["قبلاً آزادشده (پرداخت‌شده)", total("APPROVED"), "paid"],
        ["باقی‌مانده جهت تسویه", completion.held, "balance"],
        ["درخواست ردشده قبلی", total("REJECTED"), "rejected"],
      ] as const).map(([label, amount, tone]) => <div key={label} data-tone={tone}><dt>{label}</dt><dd>{amount === null ? "—" : money(amount, completion.currency)}</dd></div>)}
    </dl>}
    {claims?.map(c => completion ? <article key={c.claim_id} className={completionStyles.claimRow} data-status={c.status}>
      <div>
        <div className={completionStyles.claimMeta}><bdi>#{c.claim_id.slice(0, 8).toUpperCase()}</bdi><span>{c.status === "APPROVED" ? "آزادشده و پرداخت‌شده" : c.status === "REJECTED" ? "ردشده در مراحل قبل" : "در انتظار بررسی"}</span></div>
        <strong>{c.description}</strong>
        {c.rejection_reason && <small>{c.rejection_reason}</small>}
      </div>
      <b className={completionStyles.claimAmount}>{money(c.amount_irr, c.currency_code)}</b>
      {c.receipts.length > 0 && <div className={completionStyles.claimReceipts}>
        {c.receipts.map((receipt, index) => <button key={receipt.receipt_id} type="button" className="vaka-secondary-button" disabled={busy} onClick={() => openReceipt(c.claim_id, receipt.receipt_id)}>
          {c.receipts.length === 1 ? "رسید" : `رسید ${number(index + 1)}`}
        </button>)}
      </div>}
      {review(c)}
    </article> : <article key={c.claim_id} className={isEmployer?expense.claim:`vaka-panel ${styles.report}`}>
      <div className={`${styles.row} ${isEmployer?expense.claimHeader:""}`}>
        {isEmployer?<div className={expense.amount}><span>مبلغ درخواست‌شده</span><strong>{money(c.amount_irr,c.currency_code)}</strong></div>:<strong>{money(c.amount_irr,c.currency_code)}</strong>}
        <span className={`${styles.badge} ${c.status==="PENDING"?styles.warning:c.status==="APPROVED"?styles.success:styles.danger}`}>{c.status==="PENDING"?"در انتظار بررسی":c.status==="APPROVED"?"تأیید و بازپرداخت شده":"رد شده"}</span>
      </div>
      {isEmployer?<div className={expense.details}>
        <div><span>توضیح هزینه</span><p>{c.description}</p></div>
        <div><span>تاریخ ثبت</span><p>{date(c.created_at)}</p></div>
      </div>:<><p>{c.description}</p><p className={styles.muted}>{date(c.created_at)}</p></>}
      {c.rejection_reason&&<p className={isEmployer?expense.rejection:""}>دلیل رد: {c.rejection_reason}</p>}
      <div className={`${styles.actions} ${isEmployer?expense.receipts:""}`}>
        {isEmployer&&<span className={expense.receiptsLabel}><WorkflowIcon name="receipt"/>فاکتورها ({number(c.receipts.length)})</span>}
        {c.receipts.map((r,i)=><button type="button" key={r.receipt_id} disabled={busy} className="vaka-secondary-button" onClick={()=>openReceipt(c.claim_id,r.receipt_id)}>مشاهده فاکتور {number(i+1)}</button>)}
        {isEmployer&&c.receipts.length===0&&<span className={styles.muted}>فاکتوری ثبت نشده است.</span>}
      </div>
      {review(c)}
    </article>)}
    {!isEmployer && canSubmit && (completion ? <details className={completionStyles.newClaim}><summary>ثبت هزینه جدید</summary>{claimForm}</details> : claimForm)}
    {!isEmployer && !canSubmit && !completion && <p className={styles.muted}>درخواست جدید فقط در وضعیت مجاز اجرای تسک ثبت می‌شود.</p>}
    {preview&&<div className={`vaka-panel ${styles.contact}`}>
      <div className={styles.row}><b>تصویر خصوصی فاکتور</b><button type="button" className="vaka-secondary-button" onClick={()=>setPreview(null)}>بستن</button></div>
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img src={preview} alt="تصویر فاکتور" className={styles.claimImage}/>
    </div>}
    {decision&&canReview&&<form className={`vaka-panel ${styles.contact} ${styles.claimForm}`} onSubmit={e=>{e.preventDefault();const d=decision;void run(async()=>{await decideExpenseClaim(taskId,d.claim.claim_id,d.kind,reason.trim());setDecision(null);onChange?.();});}}><strong>{decision.kind==="approve"?"تأیید بازپرداخت واقعی هزینه":"رد درخواست هزینه"} — {money(decision.claim.amount_irr,decision.claim.currency_code)}</strong>{decision.kind==="approve"?<p>با تأیید، مبلغ از وجه رزرو شده به کیف پول مجری منتقل می‌شود.</p>:<label>دلیل رد<textarea required maxLength={1000} value={reason} onChange={e=>setReason(e.target.value)}/></label>}<div className={styles.actions}><button type="submit" className="vaka-primary-button" disabled={busy||(decision.kind==="reject"&&!reason.trim())}>ثبت نهایی</button><button type="button" className="vaka-secondary-button" disabled={busy} onClick={()=>setDecision(null)}>انصراف</button></div></form>}
    {completion?.footer}
  </Card>;
}
