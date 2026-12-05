"use client";

import Link from "next/link";
import { useEffect, useRef, useState, type MouseEvent as ReactMouseEvent } from "react";
import { flushSync } from "react-dom";
import {
  getLandingCategories,
  getLandingStats,
  getLandingTasks,
  recommendLandingTasks,
  type LandingRecommendations,
  type LandingStats,
  type LandingTask,
  type RecommendationMode,
} from "@/lib/landing-api";
import type { TaskCategory } from "@/lib/task-api";
import {
  Artwork,
  Categories,
  EverydayTasks,
  Faq,
  Footer,
  getOrderArtwork,
  Hero,
  Journey,
  LandingOverlays,
  Match,
  Orders,
  Stats,
  Testimonials,
  Ticker,
} from "./LandingSections";
import { formatNumber, matchSteps, type Audience } from "./landing-data";
import { scrollToLandingSection, useLandingMotion } from "./useLandingMotion";
import "./landing.css";

const emptySelections = [null, null, null] as const;

function isMainCategory(category: TaskCategory) {
  // The catalog stores this catch-all at the top level alongside the service categories.
  return category.parent_category_id === null && category.name !== "سایر خرده‌کارها";
}

function mainCategoryName(categoryId: string, categories: Map<string, TaskCategory>) {
  const visited = new Set<string>();
  let category = categories.get(categoryId);
  while (category && !visited.has(category.category_id)) {
    if (isMainCategory(category)) return category.name;
    if (category.parent_category_id === null) return undefined;
    visited.add(category.category_id);
    category = categories.get(category.parent_category_id);
  }
  return undefined;
}

type RemoteData<T> =
  | { status: "loading" | "error" }
  | { status: "success"; data: T };

export default function LandingPage() {
  const root = useRef<HTMLDivElement>(null);
  const toastTimer = useRef<ReturnType<typeof setTimeout> | undefined>(
    undefined,
  );
  const [audience, setAudience] = useState<Audience>("candidate");
  const isCandidate = audience === "candidate";
  const [categoriesResult, setCategoriesResult] = useState<RemoteData<TaskCategory[]>>({ status: "loading" });
  const categories = categoriesResult.status === "success" ? categoriesResult.data : [];
  const mainCategories = categories.filter(isMainCategory);
  const categoriesById = new Map(categories.map((category) => [category.category_id, category]));
  const categoryStatus = categoriesResult.status === "loading"
    ? "در حال دریافت دسته‌ها..."
    : categoriesResult.status === "error"
      ? "دریافت دسته‌های فعال ممکن نشد. صفحه را دوباره بارگذاری کن."
      : mainCategories.length ? "" : "هنوز دستهٔ فعالی ثبت نشده است.";
  const [statsResult, setStatsResult] = useState<RemoteData<LandingStats>>({ status: "loading" });
  const stats = statsResult.status === "success" ? statsResult.data : null;
  const [filter, setFilter] = useState("all");
  const [query, setQuery] = useState("");
  const [message, setMessage] = useState("");
  const [helpOpen, setHelpOpen] = useState(false);
  const [step, setStep] = useState(0);
  const [selections, setSelections] =
    useState<readonly (string | null)[]>(emptySelections);
  const recommendationRequest = useRef<AbortController | null>(null);
  const [recommendation, setRecommendation] = useState<RemoteData<LandingRecommendations> | null>(null);
  const [ordersRetry, setOrdersRetry] = useState(0);
  const [ordersResult, setOrdersResult] = useState<{
    key: string;
    result: RemoteData<{ count: number; results: LandingTask[] }>;
  } | null>(null);
  useLandingMotion(root, stats);

  const search = query.trim();
  const ordersKey = JSON.stringify([filter, search, ordersRetry]);
  const orders = ordersResult?.key === ordersKey ? ordersResult.result : null;

  useEffect(() => {
    const request = new AbortController();
    getLandingCategories(request.signal).then(
      (data) => { if (!request.signal.aborted) setCategoriesResult({ status: "success", data }); },
      () => { if (!request.signal.aborted) setCategoriesResult({ status: "error" }); },
    );
    getLandingStats(request.signal).then(
      (data) => { if (!request.signal.aborted) setStatsResult({ status: "success", data }); },
      () => { if (!request.signal.aborted) setStatsResult({ status: "error" }); },
    );
    return () => {
      request.abort();
      recommendationRequest.current?.abort();
    };
  }, []);

  useEffect(() => {
    const request = new AbortController();
    const timer = setTimeout(() => {
      getLandingTasks(filter, search, request.signal).then(
        (data) => { if (!request.signal.aborted) setOrdersResult({ key: ordersKey, result: { status: "success", data } }); },
        () => { if (!request.signal.aborted) setOrdersResult({ key: ordersKey, result: { status: "error" } }); },
      );
    }, search ? 250 : 0);
    return () => {
      clearTimeout(timer);
      request.abort();
    };
  }, [filter, search, ordersKey]);

  function scrollTo(id: string) {
    scrollToLandingSection(root.current?.querySelector(`#${id}`) ?? null);
  }

  function announce(text: string) {
    clearTimeout(toastTimer.current);
    setMessage(text);
    toastTimer.current = setTimeout(() => setMessage(""), 2600);
  }

  function changeAudience(choice: Audience) {
    setAudience(choice);
    announce(
      choice === "candidate"
        ? "مسیر جویای فرصت انتخاب شد"
        : "مسیر کارفرما انتخاب شد",
    );
  }

  function resetRecommendation() {
    recommendationRequest.current?.abort();
    setRecommendation(null);
  }

  function selectCategory(categoryId: string) {
    if (!isCandidate) {
      setFilter(categoryId);
      scrollTo("jobs");
      return;
    }

    setSelections((current) => [categoryId, current[1], current[2]]);
    setStep(0);
    resetRecommendation();
    scrollTo("match");
  }

  function followFooterRecommendation(event: ReactMouseEvent<HTMLDivElement>) {
    if (
      !isCandidate &&
      !event.defaultPrevented &&
      !event.metaKey && !event.ctrlKey && !event.shiftKey && !event.altKey &&
      event.target instanceof Element &&
      event.target.closest('footer a[href="#match"]')
    ) {
      flushSync(() => changeAudience("candidate"));
    }
  }

  function requestRecommendations(mode?: RecommendationMode) {
    const [categoryId, duration, selection] = selections;
    const selectedMode = mode ?? matchSteps[1].options.find(([value]) => value === selection)?.[0];
    if (!categoryId || !duration || !selectedMode) return;

    const request = new AbortController();
    recommendationRequest.current?.abort();
    recommendationRequest.current = request;
    if (mode) setSelections([categoryId, duration, mode]);
    setRecommendation({ status: "loading" });
    recommendLandingTasks(categoryId, Number(duration), selectedMode, request.signal).then(
      (data) => { if (!request.signal.aborted) setRecommendation({ status: "success", data }); },
      () => { if (!request.signal.aborted) setRecommendation({ status: "error" }); },
    );
  }

  useEffect(() => {
    const handleSearch = (event: Event) => {
      if (!(event instanceof CustomEvent) || typeof event.detail !== "string")
        return;
      setQuery(event.detail);
      scrollToLandingSection(root.current?.querySelector("#jobs") ?? null);
    };
    window.addEventListener("vaka:landing-search", handleSearch);
    return () => {
      window.removeEventListener("vaka:landing-search", handleSearch);
      clearTimeout(toastTimer.current);
    };
  }, []);

  useEffect(() => {
    if (!helpOpen) return;
    function dismissOnOutsideClick(event: MouseEvent) {
      if (
        event.target instanceof Element &&
        !event.target.closest("[data-help-button], #landing-help")
      ) {
        setHelpOpen(false);
      }
    }
    function dismissOnEscape(event: KeyboardEvent) {
      if (event.key === "Escape") setHelpOpen(false);
    }
    document.addEventListener("click", dismissOnOutsideClick);
    document.addEventListener("keydown", dismissOnEscape);
    return () => {
      document.removeEventListener("click", dismissOnOutsideClick);
      document.removeEventListener("keydown", dismissOnEscape);
    };
  }, [helpOpen]);

  function scrollTestimonials(direction: number) {
    const track = root.current?.querySelector("#testimonialTrack");
    track?.scrollBy({
      left: (direction * track.scrollWidth) / 3,
      behavior: matchMedia("(prefers-reduced-motion: reduce)").matches
        ? "instant"
        : "smooth",
    });
  }

  return (
    <div ref={root} className="vaka-landing" onClick={followFooterRecommendation}>
      <main>
        <Hero audience={audience} onAudienceChange={changeAudience} />
        <Ticker />
        <Categories categories={mainCategories} activeCategory={isCandidate ? selections[0] : filter} categoryStatus={categoryStatus} onCategorySelect={selectCategory} />
        <Journey audience={audience} />
        <Orders
          audience={audience}
          categories={mainCategories}
          activeFilter={filter}
          onFilterChange={setFilter}
          query={query}
          onQueryChange={setQuery}
          countLabel={orders?.status === "success"
            ? `${formatNumber(orders.data.results.length)} از ${formatNumber(orders.data.count)} سفارش نمایش داده می‌شود`
            : ""}
        >
          {orders?.status === "success" && orders.data.results.map((order) => (
            <OrderCard key={order.task_id} order={order} categoryName={mainCategoryName(order.category_id, categoriesById)} />
          ))}
          {orders?.status === "success" && !orders.data.results.length && (
            <div className="jobs-empty">{search || filter !== "all"
              ? "سفارش بازی با این فیلترها پیدا نشد."
              : "فعلاً سفارش بازی برای نمایش وجود ندارد."}</div>
          )}
          {!orders && <div className="jobs-empty" role="status">در حال دریافت سفارش‌ها...</div>}
          {orders?.status === "error" && (
            <div className="jobs-empty">
              <p>دریافت سفارش‌ها ممکن نشد.</p>
              <button className="btn btn-ghost" type="button" onClick={() => setOrdersRetry(ordersRetry + 1)}>تلاش دوباره</button>
            </div>
          )}
        </Orders>
        <Match
          hidden={!isCandidate}
          categories={mainCategories}
          categoryStatus={categoryStatus}
          step={step}
          selections={selections}
          onSelect={(choice) =>
            setSelections((current) =>
              current.map((value, i) => (i === step ? choice : value)),
            )
          }
          onNext={() => (step === 2 ? requestRecommendations() : setStep(step + 1))}
          onBack={() => setStep(step - 1)}
          result={
            recommendation && (
              <div className="match-result active">
                <div aria-live="polite">
                  {recommendation.status === "loading" && <p>در حال پیدا کردن سفارش‌های مرتبط...</p>}
                  {recommendation.status === "error" && <p>دریافت پیشنهادها ممکن نشد.</p>}
                  {recommendation.status === "success" && (
                    <>
                      <h4>{`پیشنهادها برای «${recommendation.data.category.name}»`}</h4>
                      {!recommendation.data.mode_supported ? (
                        <p>فیلتر شیوهٔ انجام فعلاً در دسترس نیست. می‌تونی بدون این فیلتر جست‌وجو کنی.</p>
                      ) : recommendation.data.tasks.length ? (
                        <ul>
                          {recommendation.data.tasks.map((task) => (
                            <li key={task.task_id}><Link className="job-detail" href={taskHref(task.task_id)}>{task.title} ←</Link></li>
                          ))}
                        </ul>
                      ) : <p>در این دسته و مدت‌زمان، سفارش بازی پیدا نشد.</p>}
                    </>
                  )}
                </div>
                {recommendation.status === "error" && (
                  <button type="button" className="btn btn-primary" onClick={() => requestRecommendations()}>تلاش دوباره</button>
                )}
                {recommendation.status === "success" && !recommendation.data.mode_supported && (
                  <button type="button" className="btn btn-primary" onClick={() => requestRecommendations("ANY")}>جست‌وجو بدون فیلتر شیوه</button>
                )}
                <button type="button" className="btn btn-ghost" onClick={resetRecommendation}>ویرایش انتخاب‌ها</button>
                <button
                  type="button"
                  className="btn btn-ghost"
                  style={{ marginRight: 7 }}
                  onClick={() => {
                    setSelections(emptySelections);
                    setStep(0);
                    resetRecommendation();
                  }}
                >
                  شروع دوباره
                </button>
              </div>
            )
          }
        />
        <Stats stats={stats} status={statsResult.status === "loading" ? "در حال دریافت آمار..." : statsResult.status === "error" ? "آمار واکا فعلاً در دسترس نیست." : ""} />
        <Testimonials onScroll={scrollTestimonials} />
        <EverydayTasks hidden={isCandidate} />
        <Faq />
      </main>
      <Footer />
      <LandingOverlays
        audience={audience}
        message={message}
        helpOpen={helpOpen}
        onHelpToggle={() => setHelpOpen(!helpOpen)}
      />
    </div>
  );
}

function taskHref(taskId: string) {
  return `/marketplace/tasks/${encodeURIComponent(taskId)}`;
}

function OrderCard({ order, categoryName }: { order: LandingTask; categoryName?: string }) {
  const city = [...new Set(order.locations.map((location) => location.city).filter(Boolean))].join("، ");
  const isRial = order.currency_code.toUpperCase() === "IRR";
  const budget = isRial ? order.wage_budget_amount / 10 : order.wage_budget_amount;
  return (
    <article className="job-card">
      <div className="job-card-top">
        <span className="job-avatar">
          <Artwork src={getOrderArtwork(categoryName ?? order.category_name)} alt="" loading="lazy" />
        </span>
      </div>
      <h3>{order.title}</h3>
      <div className="job-company">{order.description}</div>
      <div className="job-meta">
        {categoryName && <span>{categoryName}</span>}
        <span>{formatNumber(order.estimated_duration_minutes)} دقیقه</span>
        {city && <span>{city}</span>}
      </div>
      <div className="job-card-bottom">
        <span className="job-salary">{formatNumber(budget)} {isRial ? "تومان" : order.currency_code}</span>
        <Link
          className="job-detail"
          href={taskHref(order.task_id)}
        >
          جزئیات سفارش <b>←</b>
        </Link>
      </div>
    </article>
  );
}
