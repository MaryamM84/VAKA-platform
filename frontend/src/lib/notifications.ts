import { listApplications } from "./admin-api";
import { getEmployerBids, getEmployerTasks } from "./employer-api";
import { getMyBids } from "./worker-api";
import { getMyProfile } from "./profile-api";
import { apiRequest, ApiRequestError } from "./task-api";
import { getWalletTransactions } from "./wallet-api";
import { getDisputes } from "./dispute-api";
import { getReviews } from "./ratings-api";

export type Notice = {
  id: string;
  at: string;
  kind: "offer" | "task" | "wallet" | "admin" | "rating";
  title: string;
  subject: string;
  href: string;
  action: string;
  pending?: boolean;
  review?: string;
  facts?: [string, string][];
};

type Batch = { items: Notice[]; more?: boolean };
export type Source = () => Promise<Batch>;
const encode = encodeURIComponent;
const money = (value: number, currency: string) =>
  currency === "IRR"
    ? Math.round(value / 10).toLocaleString("fa-IR") + " تومان"
    : Number(value).toLocaleString("fa-IR") + " " + currency;

const walletTitles: Record<string, string> = {
  DEPOSIT: "واریز به کیف پول",
  ESCROW_RESERVATION: "رزرو وجه مأموریت",
  ESCROW_RELEASE: "آزادسازی وجه امانی",
  ESCROW_REFUND: "بازگشت وجه امانی",
  TASK_EARNINGS: "واریز دستمزد",
  EXPENSE_REIMBURSEMENT: "بازپرداخت هزینه",
  PLATFORM_FEE: "کارمزد خدمات",
  ARBITRATION_RELEASE: "آزادسازی وجه پس از داوری",
  ARBITRATION_AWARD: "دریافت وجه پس از داوری",
  ARBITRATION_REFUND: "بازگشت وجه پس از داوری",
  WITHDRAWAL: "برداشت از کیف پول",
  WITHDRAWAL_FEE: "کارمزد برداشت",
};

async function offers(): Promise<Batch> {
  const bids = await getEmployerBids();
  return {
    items: bids
      .filter((b) => b.status === "ACTIVE")
      .map((b) => ({
        id: "offer:" + b.bid_id,
        at: b.created_at,
        kind: "offer",
        title: "پیشنهاد جدید",
        subject: b.task_title,
        href: `/employer/tasks/${encode(b.task_id)}/proposals`,
        action: "مشاهده پیشنهادها",
        facts: [
          ["مجری", b.executor_name],
          ["دستمزد پیشنهادی", money(b.proposed_wage_amount, b.task_currency_code)],
          ["زمان انجام", b.proposed_duration_minutes.toLocaleString("fa-IR") + " دقیقه"],
        ],
      })),
  };
}

const stages: Record<string, string> = {
  ASSIGNED: "مأموریت واگذار شد",
  IN_PROGRESS: "مأموریت شروع شد",
  SUBMITTED: "در انتظار تأیید",
  APPROVED: "تحویل تأیید شد",
  COMPLETED: "مأموریت تکمیل شد",
  DISPUTED: "اختلاف ثبت شد",
  CANCELLATION_REVIEW: "درخواست لغو در حال بررسی است",
};

async function tasks(): Promise<Batch> {
  const tasks = await getEmployerTasks();
  return {
    items: tasks
      .filter((t) => stages[t.status])
      .map((t) => {
        const base = `/employer/tasks/${encode(t.task_id)}`;
        const pending = t.status === "SUBMITTED";
        return {
          id: `task:${t.task_id}:${t.status}`,
          at: t.updated_at,
          kind: "task",
          title: stages[t.status],
          subject: t.title,
          pending,
          href: base + "/tracking",
          action: "رفتن به مأموریت",
          review: pending ? base + "/review" : undefined,
          facts: [
            ["دسته‌بندی", t.category_name],
            ["وضعیت", stages[t.status]],
          ],
        };
      }),
  };
}

async function workerBids(): Promise<Batch> {
  const bids = await getMyBids();
  return {
    items: bids
      .filter((b) => ["ACCEPTED", "REJECTED", "EXPIRED"].includes(b.status))
      .map((b) => {
        const accepted = b.status === "ACCEPTED";
        return {
          id: `bid:${b.bid_id}:${b.status}`,
          at: b.updated_at,
          kind: "offer",
          title: accepted
            ? "پیشنهاد شما پذیرفته شد"
            : b.status === "EXPIRED"
              ? "مهلت پیشنهاد پایان یافت"
              : "پیشنهاد شما رد شد",
          subject: b.task_title || "پیشنهاد ارسالی",
          href: accepted ? `/user/tasks/${encode(b.task_id)}` : "/worker/bids",
          action: accepted ? "رفتن به مأموریت" : "مشاهده پیشنهادها",
        };
      }),
  };
}

async function wallet(page: number): Promise<Batch> {
  const data = await getWalletTransactions(page, 25);
  return {
    more: !!data.next,
    items: data.results.map((t) => ({
      id: "wallet:" + t.transaction_id + ":" + t.status,
      at: t.created_at,
      kind: "wallet",
      title: walletTitles[t.type] || (t.direction === "CREDIT" ? "واریز به کیف پول" : "برداشت از کیف پول"),
      subject: money(t.amount, t.currency_code),
      href: "/profile/wallet",
      action: "رفتن به کیف پول",
      facts: [
        ["نوع تراکنش", t.direction === "CREDIT" ? "واریز" : "برداشت"],
        ["شناسه تراکنش", t.transaction_id],
      ],
    })),
  };
}

async function disputes(page: number): Promise<Batch> {
  const data = await getDisputes(page, "ALL", "");
  return {
    more: !!data.next,
    items: data.results.map((d) => ({
      id: `dispute:${d.dispute_id}:${d.status}`,
      at: d.updated_at || d.created_at,
      kind: "admin",
      title: {
        OPEN: "اختلاف جدید",
        UNDER_REVIEW: "اختلاف در حال بررسی",
        DECIDED: "رأی صادر شد",
        CLOSED: "اختلاف بسته شد",
      }[d.status],
      subject: d.task_title || d.subject,
      pending: ["OPEN", "UNDER_REVIEW"].includes(d.status),
      href: "/admin/disputes/" + encode(d.dispute_id),
      action: "مشاهده پرونده",
    })),
  };
}

async function applications(): Promise<Batch> {
  const data = await listApplications();
  return {
    items: data
      .filter((v) => v.verification_status === "PENDING" && v.application_submitted_at)
      .map((v) => ({
        id: `verification:${v.executor_profile_id}:${v.application_submitted_at}`,
        at: v.application_submitted_at!,
        kind: "admin",
        title: "درخواست احراز هویت",
        subject: v.applicant.full_name,
        pending: true,
        href: "/admin/worker-verifications/" + encode(v.executor_profile_id),
        action: "بررسی درخواست",
      })),
  };
}

type Matches = { is_demo: boolean; as_of: string; recommendations: { task_id: string; title: string }[] };

// This endpoint allows only 20 calls per hour. Never surface synthetic tasks.
async function matches(): Promise<Batch> {
  try {
    const data = await apiRequest<Matches>("/api/discovery/recommendations/");
    return {
      items: data.is_demo
        ? []
        : data.recommendations.map((t) => ({
            id: "match:" + t.task_id,
            at: data.as_of,
            kind: "task",
            title: "مأموریت پیشنهادی",
            subject: t.title,
            href: "/marketplace/tasks/" + encode(t.task_id),
            action: "رفتن به مأموریت",
          })),
    };
  } catch (error) {
    if (error instanceof ApiRequestError && [400, 403].includes(error.status)) return { items: [] };
    throw error;
  }
}

async function reviews(userId: string, page: number): Promise<Batch> {
  try {
    const data = await getReviews(userId, page);
    return {
      more: !!data.next,
      items: data.results
        .filter((r) => r.reviewee.user_id === userId)
        .map((r) => {
          const id = encode(r.task_id);
          const facts: [string, string][] = [
            [r.reviewer_role === "EMPLOYER" ? "کارفرما" : "مجری", r.reviewer.full_name],
            ["امتیاز", r.score.toLocaleString("fa-IR") + " از ۵"],
          ];
          if (r.comment.trim()) facts.push(["نظر", r.comment]);
          return {
            id: "rating:" + r.rating_id,
            at: r.created_at,
            kind: "rating",
            title: r.comment.trim() ? "امتیاز و نظر جدید" : "امتیاز جدید",
            subject: r.task_title,
            href:
              r.reviewer_role === "EMPLOYER"
                ? `/user/tasks/${id}/completion`
                : `/employer/tasks/${id}/review`,
            action: "رفتن به مأموریت",
            facts,
          };
        }),
    };
  } catch (error) {
    // Accounts without a public profile have no visible reviews.
    if (error instanceof ApiRequestError && error.status === 404) return { items: [] };
    throw error;
  }
}

export function sources(admin: boolean, userId: string) {
  const pages = admin ? disputes : wallet;
  const feeds: Record<string, Source> = admin
    ? { applications }
    : { offers: optional(offers), tasks: optional(tasks) };
  if (!admin) {
    let nextMatch = 0;
    let previous: Batch = { items: [] };
    // Share one in-flight request across role-dependent feeds.
    let request: ReturnType<typeof getMyProfile> | undefined;
    function profile() {
      return (request ??= getMyProfile().finally(() => {
        request = undefined;
      }));
    }
    feeds.bids = optional(async () =>
      (await profile()).verification_status === "APPROVED" ? workerBids() : { items: [] },
    );
    feeds.matches = async () => {
      if ((await profile()).verification_status !== "APPROVED") return { items: [] };
      if (Date.now() >= nextMatch) {
        nextMatch = Date.now() + 300_000;
        const batch = await matches();
        const known = new Map(previous.items.map((n) => [n.id, n.at]));
        previous = { items: batch.items.map((n) => ({ ...n, at: known.get(n.id) ?? n.at })) };
      }
      return previous;
    };
  }
  return { feeds, pages, reviewPages: admin ? undefined : (page: number) => reviews(userId, page) };
}

function optional(load: Source): Source {
  return async () => {
    try {
      return await load();
    } catch (error) {
      if (error instanceof ApiRequestError && error.status === 403) return { items: [] };
      throw error;
    }
  };
}

export function mergeNotices(batches: Batch[]) {
  const entries = new Map<string, Notice>();
  for (const batch of batches) {
    for (const item of batch.items) {
      if (Number.isFinite(Date.parse(item.at)) && !entries.has(item.id)) entries.set(item.id, item);
    }
  }
  return [...entries.values()].sort((a, b) => Date.parse(b.at) - Date.parse(a.at));
}
