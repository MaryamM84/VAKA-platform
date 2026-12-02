"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import {
  Artwork,
  Categories,
  EverydayTasks,
  Faq,
  Footer,
  Hero,
  Journey,
  LandingOverlays,
  Match,
  Orders,
  Stats,
  Testimonials,
  Ticker,
} from "./LandingSections";
import {
  formatNumber,
  getMatchResult,
  sampleOrders,
  type Audience,
  type Category,
  type OrderFilter,
  type SampleOrder,
} from "./landing-data";
import { scrollToLandingSection, useLandingMotion } from "./useLandingMotion";
import "./landing.css";

const emptySelections = [null, null, null] as const;

export default function LandingPage() {
  const root = useRef<HTMLDivElement>(null);
  const toastTimer = useRef<ReturnType<typeof setTimeout> | undefined>(
    undefined,
  );
  const [audience, setAudience] = useState<Audience>("candidate");
  const [filter, setFilter] = useState<OrderFilter>("all");
  const [query, setQuery] = useState("");
  const [activeOrder, setActiveOrder] = useState<SampleOrder | null>(null);
  const [message, setMessage] = useState("");
  const [helpOpen, setHelpOpen] = useState(false);
  const [step, setStep] = useState(0);
  const [selections, setSelections] =
    useState<readonly (string | null)[]>(emptySelections);
  const [showResult, setShowResult] = useState(false);
  const result = showResult ? getMatchResult(selections) : null;
  useLandingMotion(root);

  const normalizedQuery = query.trim().toLowerCase();
  const orders = sampleOrders.filter(
    (order) =>
      (filter === "all" || order.category === filter) &&
      (!normalizedQuery ||
        [order.title, order.company, order.label, order.description, order.city]
          .join(" ")
          .toLowerCase()
          .includes(normalizedQuery)),
  );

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

  function selectCategory(category: Category) {
    setSelections((current) => [category, current[1], current[2]]);
    setStep(0);
    setShowResult(false);
    scrollTo("match");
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
    <div ref={root} className="vaka-landing">
      <main>
        <Hero audience={audience} onAudienceChange={changeAudience} />
        <Ticker />
        <Categories activeFilter={filter} onCategorySelect={selectCategory} />
        <Journey />
        <Orders
          activeFilter={filter}
          onFilterChange={setFilter}
          query={query}
          onQueryChange={setQuery}
          countLabel={`${formatNumber(orders.length)} سفارش از ${formatNumber(sampleOrders.length)} سفارش نمونه نمایش داده می‌شود`}
        >
          {orders.length ? (
            orders.map((order) => (
              <OrderCard
                key={order.id}
                order={order}
                onOpen={() => setActiveOrder(order)}
              />
            ))
          ) : (
            <div className="jobs-empty">
              سفارشی با این مشخصات پیدا نشد. فیلترها را تغییر بده یا عبارت دیگری
              جستجو کن.
            </div>
          )}
        </Orders>
        <Match
          step={step}
          selections={selections}
          onSelect={(choice) =>
            setSelections((current) =>
              current.map((value, i) => (i === step ? choice : value)),
            )
          }
          onNext={() => (step === 2 ? setShowResult(true) : setStep(step + 1))}
          onBack={() => setStep(step - 1)}
          result={
            result && (
              <div className="match-result active">
                <div className="match-score">
                  <strong>{result.score}</strong>
                </div>
                <h4>یک پیشنهاد مناسب پیدا شد!</h4>
                <p>{`برای دسته «${result.category}» با زمان‌بندی «${result.urgency}» و شیوه انجام «${result.mode}»، این پیشنهاد می‌تونه برای ثبت یک سفارش کوتاه و روزمره مناسب باشه. این نتیجه صرفاً نمایشی است.`}</p>
                <div className="result-tags">
                  {result.tags.map((tag) => (
                    <span key={tag}>{tag}</span>
                  ))}
                </div>
                <button
                  type="button"
                  className="btn btn-primary"
                  onClick={() => scrollTo("categories")}
                >
                  مرور دسته‌های سفارش <span>←</span>
                </button>
                <button
                  type="button"
                  className="btn btn-ghost"
                  style={{ marginRight: 7 }}
                  onClick={() => {
                    setSelections(emptySelections);
                    setStep(0);
                    setShowResult(false);
                  }}
                >
                  شروع دوباره
                </button>
              </div>
            )
          }
        />
        <Stats />
        <Testimonials onScroll={scrollTestimonials} />
        <EverydayTasks />
        <Faq />
      </main>
      <Footer />
      <LandingOverlays
        message={message}
        helpOpen={helpOpen}
        onHelpToggle={() => setHelpOpen(!helpOpen)}
      />
      {activeOrder && (
        <OrderPreview
          order={activeOrder}
          onClose={() => setActiveOrder(null)}
        />
      )}
    </div>
  );
}

function OrderCard({
  order,
  onOpen,
}: {
  order: SampleOrder;
  onOpen: () => void;
}) {
  return (
    <article className="job-card">
      <div className="job-card-top">
        <span className="job-avatar">
          <Artwork src={order.artwork} alt="" loading="lazy" />
        </span>
      </div>
      <h3>{order.title}</h3>
      <div className="job-company">{order.company}</div>
      <div className="job-meta">
        <span>{order.label}</span>
        <span>{order.duration}</span>
        <span>{order.mode}</span>
        <span>{order.city}</span>
      </div>
      <div className="job-card-bottom">
        <span className="job-salary">{order.price}</span>
        <button type="button" className="job-detail" onClick={onOpen}>
          جزئیات سفارش <b>←</b>
        </button>
      </div>
    </article>
  );
}

function OrderPreview({
  order,
  onClose,
}: {
  order: SampleOrder;
  onClose: () => void;
}) {
  const closeButton = useRef<HTMLButtonElement>(null);
  const applyLink = useRef<HTMLAnchorElement>(null);

  useEffect(() => {
    const previousFocus = document.activeElement;
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    closeButton.current?.focus();
    return () => {
      document.body.style.overflow = previousOverflow;
      if (previousFocus instanceof HTMLElement && previousFocus.isConnected)
        previousFocus.focus();
    };
  }, []);

  return (
    <div
      className="modal-backdrop open"
      onClick={(event) => {
        if (event.target === event.currentTarget) onClose();
      }}
    >
      <div
        className="modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="landing-order-title"
        onKeyDown={(event) => {
          if (event.key === "Escape") onClose();
          if (event.key !== "Tab") return;
          event.preventDefault();
          if (document.activeElement === closeButton.current)
            applyLink.current?.focus();
          else closeButton.current?.focus();
        }}
      >
        <button
          ref={closeButton}
          className="modal-close"
          type="button"
          aria-label="بستن"
          onClick={onClose}
        >
          ×
        </button>
        <span className="eyebrow">جزئیات فرصت شغلی</span>
        <h3 id="landing-order-title">{order.title}</h3>
        <p>{order.company}</p>
        <div className="modal-meta">
          <span>{order.label}</span>
          <span>{order.duration}</span>
          <span>{order.mode}</span>
          <span>{order.city}</span>
          <span>{order.price}</span>
        </div>
        <p>{order.description}</p>
        <Link
          ref={applyLink}
          className="btn btn-primary"
          href="/marketplace"
          onClick={onClose}
        >
          علاقه‌مندم به این فرصت <span>←</span>
        </Link>
      </div>
    </div>
  );
}
