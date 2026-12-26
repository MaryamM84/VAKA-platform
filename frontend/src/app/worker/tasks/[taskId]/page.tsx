"use client";
import { Suspense, useEffect, useState } from "react";
import DeadlineTimer from "@/app/user/tasks/DeadlineTimer";
import Link from "next/link";
import {useParams} from "next/navigation";
import DashboardLayout from "@/components/layout/dashboard/DashboardLayout";
import {Card,date,money,statusLabels} from "@/components/employer-workflow/shared";
import ExpenseClaims from "@/components/employer-workflow/ExpenseClaims";
import styles from "@/components/employer-workflow/Workflow.module.css";
import {getExecutorTask,getPrivateDetails,getExecutorReports,startTask,reportProgress,type ExecutorTask,type PrivateDetails} from "@/lib/executor-api";
import type {ProgressReport} from "@/lib/employer-api";
export default function Page() {
  return (
    <Suspense fallback={<p>در حال بارگذاری...</p>}>
      <PageContent />
    </Suspense>
  );
}

function PageContent() {
  const { taskId } = useParams<{ taskId: string }>();
  return <Workspace key={taskId} id={taskId} />;
}
const msg=(e:unknown)=>e instanceof Error?e.message:"درخواست ناموفق بود.";
function Workspace({id}:{id:string}){
 const [measuredAt, setMeasuredAt] = useState(0);
 const [task,setTask]=useState<ExecutorTask|null>(null),[reports,setReports]=useState<ProgressReport[]|null>(null),[privateInfo,setPrivate]=useState<PrivateDetails|null>(null),[error,setError]=useState(""),[busy,setBusy]=useState(false),[retry,setRetry]=useState(0),[percent,setPercent]=useState<25|50|75|100>(25),[description,setDescription]=useState(""),[onSchedule,setOnSchedule]=useState(true);
 useEffect(()=>{const c=new AbortController();async function load(){try{const t=await getExecutorTask(id,c.signal);if(c.signal.aborted)return;setMeasuredAt(Date.now());setTask(t);if(!t.can_view_private_details)setPrivate(null);const [r,p]=await Promise.allSettled([getExecutorReports(id,c.signal),t.can_view_private_details?getPrivateDetails(id,c.signal):Promise.resolve(null)]);if(c.signal.aborted)return;setReports(r.status==="fulfilled"?r.value:null);setPrivate(p.status==="fulfilled"?p.value:null);setError([r,p].map(v=>v.status==="rejected"?msg(v.reason):"").filter(Boolean).join(" | "));}catch(e){if(!c.signal.aborted){setTask(null);setPrivate(null);setError(msg(e));}}}void load();return()=>c.abort();},[id,retry]);
 async function run(action:()=>Promise<unknown>){if(busy)return;setBusy(true);setError("");try{await action();setRetry(n=>n+1);}catch(e){setError(msg(e));}finally{setBusy(false);}}
 return <DashboardLayout title="اجرای مأموریت" description="شروع کار، گزارش پیشرفت و تحویل" variant="workflow"><div className={styles.stack}>{task?.status === "IN_PROGRESS" && <Card className={styles.timer}><DeadlineTimer taskId={id} deadline={task.due_at} remainingSeconds={task.remaining_seconds ?? null} serverTime={task.server_time ?? null} measuredAt={measuredAt}/></Card>}<Card><Link href="/worker/tasks">بازگشت به مأموریت‌ها</Link><button disabled={busy} onClick={()=>setRetry(n=>n+1)}>به‌روزرسانی</button>{error&&<p role="alert" className={styles.error}>{error}</p>}{!task&&!error&&<p>در حال دریافت...</p>}{task&&<><h2>{task.title}</h2><p>{task.description}</p><p>{statusLabels[task.status]||task.status} — {money(task.agreed_wage_amount,task.currency_code)}</p><p>مهلت: {date(task.due_at)}</p><p>شرایط تحویل: {task.delivery_criteria}</p><button className="vaka-primary-button" disabled={busy||!task.can_start} onClick={()=>void run(()=>startTask(id))}>شروع کار</button></>}</Card>{task&&<><Card><h2>اطلاعات خصوصی کارفرما</h2>{privateInfo?<><p>{privateInfo.employer_name}</p><a href={`tel:${privateInfo.employer_phone}`}>{privateInfo.employer_phone}</a>{privateInfo.locations.map(l=><p key={l.task_location_id}>{l.city}، {l.region} {l.exact_address||""} {l.location_notes||""} {l.latitude!==null&&l.longitude!==null?`${l.latitude}, ${l.longitude}`:""}</p>)}</>:<p>اطلاعات خصوصی در دسترس نیست.</p>}</Card><Card><h2>گزارش پیشرفت</h2><progress max={100} value={task.progress_percent}/>{reports?.map(r=><p key={r.report_id}>{r.progress_percent}٪ — {r.description} — {date(r.created_at)}</p>)}{reports?.length===0&&<p>هنوز گزارشی ثبت نشده است.</p>}<form onSubmit={e=>{e.preventDefault();void run(async()=>{await reportProgress(id,{progress_percent:percent,description:description.trim(),on_schedule:onSchedule});setDescription("");});}}><fieldset disabled={busy||!task.can_report_progress}><select aria-label="درصد پیشرفت" value={percent} onChange={e=>setPercent(Number(e.target.value) as 25|50|75|100)}>{([25,50,75,100] as const).map(v=><option key={v} value={v} disabled={v<task.progress_percent}>{v}٪</option>)}</select><textarea aria-label="شرح گزارش" required maxLength={4000} value={description} onChange={e=>setDescription(e.target.value)}/><label><input type="checkbox" checked={onSchedule} onChange={e=>setOnSchedule(e.target.checked)}/>طبق برنامه</label><button disabled={!description.trim()||percent<task.progress_percent}>ثبت گزارش</button></fieldset></form></Card><Card><h2>تحویل نهایی</h2>{["IN_PROGRESS","SUBMITTED","APPROVED","DISPUTED","COMPLETED"].includes(task.status) ? <Link className="vaka-primary-button" href={`/user/tasks/${encodeURIComponent(id)}/completion`}>گزارش پایان کار</Link> : <p>پس از شروع کار، بخش تحویل فعال می‌شود.</p>}</Card><ExpenseClaims taskId={id} mode="worker" canSubmit={["ASSIGNED","IN_PROGRESS"].includes(task.status)}/></>}</div></DashboardLayout>;
}
