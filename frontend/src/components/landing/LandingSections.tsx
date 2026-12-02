import Link from "next/link";
import {
  useState,
  type CSSProperties,
  type ComponentPropsWithoutRef,
  type ReactNode,
} from "react";
import {
  audienceCopy,
  matchSteps,
  orderFilters,
  formatNumber,
  type Audience,
  type Category,
  type OrderFilter,
} from "./landing-data";

type HeroProps = {
  audience: Audience;
  onAudienceChange: (audience: Audience) => void;
};
type CategoryProps = {
  activeFilter: OrderFilter;
  onCategorySelect: (category: Category) => void;
};
type OrderProps = {
  activeFilter: OrderFilter;
  onFilterChange: (filter: OrderFilter) => void;
  query: string;
  onQueryChange: (query: string) => void;
  countLabel: string;
  children: ReactNode;
};
type MatchProps = {
  step: number;
  result: ReactNode;
  selections: readonly (string | null)[];
  onSelect: (choice: string) => void;
  onNext: () => void;
  onBack: () => void;
};
type OverlayProps = {
  message: string;
  helpOpen: boolean;
  onHelpToggle: () => void;
};

export function Artwork({
  alt,
  ...props
}: ComponentPropsWithoutRef<"img"> & { alt: string }) {
  // The reference images are already optimized, sized by their frames, and use transparency.
  // eslint-disable-next-line @next/next/no-img-element
  return <img alt={alt} {...props} />;
}

export function Hero({ audience, onAudienceChange }: HeroProps) {
  const copy = audienceCopy[audience];
  return (
    <section className="hero cinematic-frame" id="home">
      <div className="container hero-grid">
        <div className="hero-copy">
          <span className="eyebrow">یک مسیر تازه برای رشد حرفه‌ای</span>
          <div
            aria-label="انتخاب مسیر کاربر"
            className="audience-switch"
            role="group"
          >
            <button
              type="button"
              className={audience === "candidate" ? "active" : undefined}
              aria-pressed={audience === "candidate"}
              onClick={() => onAudienceChange("candidate")}
            >
              دنبال کارم
            </button>
            <button
              type="button"
              className={audience === "employer" ? "active" : undefined}
              aria-pressed={audience === "employer"}
              onClick={() => onAudienceChange("employer")}
            >
              نیروی کار می‌خوام
            </button>
          </div>
          <h1>
            <span className="line">{copy.title[0]}</span>
            <span className="line gradient-text">{copy.title[1]}</span>
          </h1>
          <p>{copy.description}</p>
          <div className="hero-actions">
            <Link className="btn btn-primary" href={copy.primaryHref}>
              {copy.primary} <span>←</span>
            </Link>
            <Link className="btn btn-light" href={copy.secondaryHref}>
              {copy.secondary} <span>⌕</span>
            </Link>
          </div>
          <div className="hero-proof">
            <div className="avatar-stack">
              <span>👩🏻</span>
              <span>👨🏻</span>
              <span>🧑🏻</span>
            </div>
            <span>
              <span className="proof-stars">★★★★★</span>
              <br />
              مسیرت رو با جامعه‌ای از متخصص‌ها شروع کن
            </span>
          </div>
        </div>
        <div
          aria-label="تصویرسازی سه‌بعدی واکا"
          className="hero-visual"
          id="heroVisual"
        >
          <div className="hero-glow"></div>
          <div className="hero-orbit"></div>
          <div className="float-card one">
            <span className="mini-icon">✦</span>
            <span>
              <strong>{copy.cards[0][0]}</strong>
              <small>{copy.cards[0][1]}</small>
            </span>
          </div>
          <div className="float-card two">
            <span className="mini-icon">⌘</span>
            <span>
              <strong>{copy.cards[1][0]}</strong>
              <small>{copy.cards[1][1]}</small>
            </span>
          </div>
          <div className="float-card three">
            <span className="mini-icon">↗</span>
            <span>
              <strong>{copy.cards[2][0]}</strong>
              <small>{copy.cards[2][1]}</small>
            </span>
          </div>
          <span className="hero-sticker a">✦</span>
          <span className="hero-sticker b">↗</span>
          <div
            aria-label="کاراکتر تعاملی واکا"
            className="hero-character-shell hero-mascot-shell"
            id="heroCharacterShell"
          >
            <div className="mascot-ground-shadow"></div>
            <Artwork
              alt="کاراکتر اصلی واکا با تبلت دارای لوگوی واکا"
              className="hero-character-image"
              fetchPriority="high"
              decoding="async"
              src="/images/landing/hero-mascot.webp"
            />
          </div>
          <span className="mascot-speech" id="mascotSpeech">
            سلام! دنبال چی می‌گردی؟
          </span>
        </div>
      </div>
      <div className="scroll-cue">
        <i></i>
        <span>برای کشف واکا اسکرول کن</span>
      </div>
      <div className="hero-bottom"></div>
    </section>
  );
}

export function Ticker() {
  return (
    <div aria-label="خدمات واکا" className="ticker">
      <div className="ticker-track">
        <span className="ticker-item">
          <b>✦</b> فرصت‌های شغلی تازه
        </span>
        <span className="ticker-item">
          <b>✳</b> کشف مهارت‌ها
        </span>
        <span className="ticker-item">
          <b>✦</b> ارتباط مستقیم با کارفرما
        </span>
        <span className="ticker-item">
          <b>✳</b> مسیر رشد حرفه‌ای
        </span>
        <span className="ticker-item">
          <b>✦</b> همکاری هوشمند
        </span>
        <span className="ticker-item">
          <b>✳</b> فرصت برای همه
        </span>
        <span className="ticker-item">
          <b>✦</b> فرصت‌های شغلی تازه
        </span>
        <span className="ticker-item">
          <b>✳</b> کشف مهارت‌ها
        </span>
        <span className="ticker-item">
          <b>✦</b> ارتباط مستقیم با کارفرما
        </span>
        <span className="ticker-item">
          <b>✳</b> مسیر رشد حرفه‌ای
        </span>
        <span className="ticker-item">
          <b>✦</b> همکاری هوشمند
        </span>
        <span className="ticker-item">
          <b>✳</b> فرصت برای همه
        </span>
      </div>
    </div>
  );
}

const categoryCards = [
  {
    category: "design",
    image: "category-shopping",
    title: "خرید و امور بیرون",
    description:
      "سوپرمارکت، داروخانه، خرید فوری و انجام کارهای روزانه خارج از خانه",
  },
  {
    category: "tech",
    image: "category-cleaning",
    title: "رسیدگی و نظافت سبک",
    description: "شستن ماشین، مرتب‌سازی، نظافت کوتاه و رسیدگی سبک منزل",
  },
  {
    category: "marketing",
    image: "category-care",
    title: "همراهی و مراقبت کوتاه‌مدت",
    description: "پت‌گردانی، رسیدگی کوتاه، همراهی چندساعته و سرزدن روزانه",
  },
  {
    category: "support",
    image: "category-moving",
    title: "حمل سبک و جابه‌جایی",
    description: "جابجایی وسایل کوچک، کمک در انتقال و حمل سبک داخل شهر",
  },
  {
    category: "finance",
    image: "category-parcel",
    title: "تحویل، همراهی و امانت",
    description: "رساندن بسته، همراهی مسیر، تحویل امانت و کارهای سبک بین‌راهی",
  },
  {
    category: "content",
    image: "category-study",
    title: "درسی و نوشتاری",
    description: "نوشتن جزوه، حل تمرین، تایپ، ثبت و تنظیم کارهای دانشجویی",
  },
] as const;

export function Categories({ activeFilter, onCategorySelect }: CategoryProps) {
  return (
    <section
      className="section category-section cinematic-frame"
      id="categories"
    >
      <div className="container">
        <div className="section-heading reveal">
          <span className="eyebrow">دسته‌بندی خدمات روزمره</span>
          <h2>
            همه کارهای کوچک روزمره،{" "}
            <span className="gradient-text">مرتب و دسته‌بندی‌شده</span>
          </h2>
          <p>
            این بخش از نو بازطراحی شده تا کاربر خیلی سریع نوع سفارش را پیدا کند؛
            از خرید و نظافت گرفته تا مراقبت کوتاه‌مدت، جابه‌جایی سبک و کارهای
            درسی.
          </p>
        </div>
        <div className="category-stage">
          <div className="category-center">
            <span className="brand-mark">
              <i></i>
              <i></i>
              <i></i>
              <i></i>
            </span>
            <strong>VaKa</strong>
            <small>۶ دسته اصلی برای سفارش‌های سبک، فوری و چندساعته</small>
          </div>
          {categoryCards.map(({ category, image, title, description }) => (
            <button
              key={category}
              data-category={category}
              data-filter-active={activeFilter === category}
              type="button"
              className="category-card reveal"
              onClick={() => onCategorySelect(category)}
            >
              <span className="category-avatar">
                <Artwork
                  alt=""
                  loading="lazy"
                  src={`/images/landing/${image}.webp`}
                />
              </span>
              <span>
                <strong>{title}</strong>
                <small>{description}</small>
              </span>
              <span className="arrow">←</span>
            </button>
          ))}
        </div>
        <p className="category-footnote reveal">
          روی هر دسته بزن تا نمونه سفارش‌های مرتبط رو ببینی؛{" "}
          <strong>انجام شدن از همین‌جا شروع می‌شه.</strong>
        </p>
      </div>
    </section>
  );
}

export function Journey() {
  return (
    <section
      aria-label="مسیر تعاملی واکا از مهارت تا همکاری"
      className="flow-journey"
      id="how"
    >
      <div className="flow-sticky" data-active="0" id="flowSticky">
        <div className="flow-backdrop-shape shape-one"></div>
        <div className="flow-backdrop-shape shape-two"></div>
        <div className="container flow-shell">
          <div className="flow-top">
            <span className="eyebrow flow-eyebrow">
              VAKA · FROM SKILL TO OPPORTUNITY
            </span>
            <h2>
              یک مسیر زنده، از <span>توانایی تا فرصت</span>
            </h2>
            <p>
              با اسکرول، داستان واکا را دنبال کن؛ هر مرحله صحنه و جزئیات تازه‌ای
              را پیش رویت می‌آورد.
            </p>
          </div>
          <div className="flow-body">
            <div className="flow-copy">
              <div className="flow-copy-stack">
                <article
                  className="flow-copy-step is-active"
                  data-flow-copy="0"
                >
                  <span className="flow-kicker">
                    <i></i> کشف توانایی
                  </span>
                  <h3>
                    اول، خودت رو <em>واضح‌تر</em> معرفی کن.
                  </h3>
                  <p>
                    مهارت‌ها، علاقه‌ها و تجربه‌هات رو کنار هم بچین تا دیگران
                    بهتر بشناسن چه چیزی برای ارائه داری.
                  </p>
                  <div className="flow-pills">
                    <span>پروفایل مهارت‌محور</span>
                    <span>معرفی توانایی‌ها</span>
                    <span>مسیر حرفه‌ای</span>
                  </div>
                </article>
                <article className="flow-copy-step" data-flow-copy="1">
                  <span className="flow-kicker">
                    <i></i> کشف فرصت
                  </span>
                  <h3>
                    بعد، فرصتی که <em>به تو میاد.</em>
                  </h3>
                  <p>
                    جستجو و فیلتر کن، پیشنهادهای مرتبط رو ببین و فرصت‌هایی رو
                    انتخاب کن که با مسیرت هماهنگ‌ترن.
                  </p>
                  <div className="flow-pills">
                    <span>جستجوی هدفمند</span>
                    <span>فیلترهای کاربردی</span>
                    <span>فرصت‌های ذخیره‌شده</span>
                  </div>
                </article>
                <article className="flow-copy-step" data-flow-copy="2">
                  <span className="flow-kicker">
                    <i></i> شروع همکاری
                  </span>
                  <h3>
                    و در نهایت، یک <em>ارتباط واقعی.</em>
                  </h3>
                  <p>
                    وقتی مهارت و نیاز درست کنار هم قرار بگیرن، مسیر یک همکاری
                    تازه شکل می‌گیره؛ این فقط شروع ماجراست.
                  </p>
                  <div className="flow-pills">
                    <span>ارتباط هدفمند</span>
                    <span>انتخاب آگاهانه</span>
                    <span>رشد دوطرفه</span>
                  </div>
                  <Link
                    className="btn btn-peach flow-final-link"
                    href="/register"
                  >
                    شروع مسیر با واکا <b>←</b>
                  </Link>
                </article>
              </div>
              <div aria-label="مراحل تجربه" className="flow-controls">
                <button
                  aria-label="مرحله کشف توانایی"
                  className="is-active"
                  data-flow-jump="0"
                  type="button"
                >
                  <span></span>شناخت
                </button>
                <button
                  aria-label="مرحله کشف فرصت"
                  data-flow-jump="1"
                  type="button"
                >
                  <span></span>فرصت
                </button>
                <button
                  aria-label="مرحله شروع همکاری"
                  data-flow-jump="2"
                  type="button"
                >
                  <span></span>همکاری
                </button>
              </div>
              <div className="flow-progress-track">
                <span id="flowProgressFill"></span>
              </div>
              <div className="flow-progress-meta">
                <span id="flowCurrentLabel">کشف توانایی</span>
                <span>
                  با اسکرول ادامه بده <b>↓</b>
                </span>
              </div>
            </div>
            <div aria-label="تصویر متحرک مراحل واکا" className="flow-stage">
              <svg
                aria-hidden="true"
                className="flow-path"
                preserveAspectRatio="none"
                viewBox="0 0 900 560"
              >
                <path
                  className="flow-path-base"
                  d="M65 450 C190 100 355 95 455 265 S700 475 835 120"
                ></path>
                <path
                  className="flow-path-live"
                  d="M65 450 C190 100 355 95 455 265 S700 475 835 120"
                  id="flowPathLive"
                ></path>
                <circle cx="65" cy="450" id="flowPathDot" r="10"></circle>
              </svg>
              <div
                className="flow-scene scene-profile is-active"
                data-flow-scene="0"
              >
                <div className="flow-orbit orbit-a"></div>
                <div className="flow-orbit orbit-b"></div>
                <Artwork
                  alt="متخصص واکا در حال معرفی مهارت‌ها"
                  className="flow-person person-profile"
                  loading="lazy"
                  src="/images/landing/journey-profile.webp"
                />
                <div className="flow-ui-card profile-ui">
                  <div className="flow-card-top">
                    <span className="flow-card-label">پروفایل حرفه‌ای</span>
                    <span className="flow-card-check">✓</span>
                  </div>
                  <div className="flow-profile-row">
                    <span className="flow-profile-avatar">
                      <Artwork
                        alt=""
                        loading="lazy"
                        src="/images/landing/category-study.webp"
                      />
                    </span>
                    <span>
                      <b>مریم احمدی</b>
                      <small>طراح محصول دیجیتال</small>
                    </span>
                    <span className="flow-online"></span>
                  </div>
                  <div className="flow-skill-label">مهارت‌های منتخب</div>
                  <div className="flow-skill-bars">
                    <i style={{ "--bar": "88%" } as CSSProperties}></i>
                    <i style={{ "--bar": "72%" } as CSSProperties}></i>
                    <i style={{ "--bar": "94%" } as CSSProperties}></i>
                  </div>
                  <div className="flow-skill-tags">
                    <span>UI / UX</span>
                    <span>Figma</span>
                    <span>تحقیق کاربر</span>
                  </div>
                </div>
                <span className="flow-float-note note-profile">
                  ✦ مهارت‌هات دیده می‌شن
                </span>
              </div>
              <div className="flow-scene scene-opportunity" data-flow-scene="1">
                <div className="flow-orbit orbit-a"></div>
                <div className="flow-orbit orbit-b"></div>
                <Artwork
                  alt="متخصص در حال بررسی فرصت شغلی"
                  className="flow-person person-opportunity"
                  loading="lazy"
                  src="/images/landing/category-care.webp"
                />
                <div className="flow-ui-card opportunity-ui">
                  <div className="flow-card-top">
                    <span className="flow-card-label">فرصت پیشنهادی</span>
                    <span className="flow-match-chip">تطبیق بالا</span>
                  </div>
                  <div className="flow-job-title">طراح رابط و تجربه کاربری</div>
                  <div className="flow-job-company">
                    استودیو مسیر <span>·</span> تهران
                  </div>
                  <div className="flow-job-tags">
                    <span>دورکاری</span>
                    <span>تمام‌وقت</span>
                  </div>
                  <div className="flow-match-meter">
                    <span style={{ width: "92%" }}></span>
                  </div>
                  <div className="flow-match-foot">
                    <b>۹۲٪</b>
                    <small>هماهنگی با مهارت‌ها</small>
                  </div>
                </div>
                <span className="flow-float-note note-job">
                  ↗ فرصت مناسب نزدیکه
                </span>
              </div>
              <div className="flow-scene scene-connection" data-flow-scene="2">
                <div className="flow-orbit orbit-a"></div>
                <div className="flow-orbit orbit-b"></div>
                <Artwork
                  alt="متخصص آماده همکاری"
                  className="flow-person person-connect-one"
                  loading="lazy"
                  src="/images/landing/journey-worker.webp"
                />
                <Artwork
                  alt="کارفرما در واکا"
                  className="flow-person person-connect-two"
                  loading="lazy"
                  src="/images/landing/category-parcel.webp"
                />
                <div className="flow-ui-card success-ui">
                  <span className="success-check">✓</span>
                  <b>اتصال موفق!</b>
                  <small>یک همکاری تازه شروع شد</small>
                  <span className="success-spark">✦</span>
                </div>
                <span className="flow-float-note note-connect">
                  با هم، رو به جلو
                </span>
              </div>
              <div className="flow-stage-glow"></div>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}

export function Orders({
  activeFilter,
  onFilterChange,
  query,
  onQueryChange,
  countLabel,
  children,
}: OrderProps) {
  return (
    <section className="section jobs-section cinematic-frame" id="jobs">
      <div className="container">
        <div className="section-heading reveal">
          <span className="eyebrow">نمونه سفارش‌های روزمره</span>
          <h2>
            چند سفارش واقعی برای{" "}
            <span className="gradient-text">کارهای کوچک روزانه</span>
          </h2>
          <p>
            عناوین و متن‌های این بخش برای کاربری اصلی سایت بازنویسی شده‌اند تا
            نمونه سفارش‌های روزمره، ساده و قابل‌فهم نمایش داده شوند.
          </p>
        </div>
        <div className="jobs-toolbar reveal">
          <div className="jobs-filters">
            {orderFilters.map(([value, label]) => (
              <button
                key={value}
                type="button"
                className={
                  activeFilter === value ? "filter-chip active" : "filter-chip"
                }
                aria-pressed={activeFilter === value}
                onClick={() => onFilterChange(value)}
              >
                {label}
              </button>
            ))}
          </div>
          <label className="jobs-search">
            <svg
              fill="none"
              stroke="currentColor"
              strokeWidth="1.8"
              viewBox="0 0 24 24"
            >
              <circle cx="10.8" cy="10.8" r="6.8"></circle>
              <path d="m16 16 5 5"></path>
            </svg>
            <input
              autoComplete="off"
              placeholder="نوع سفارش، خدمت یا شهر..."
              aria-label="جست‌وجوی سفارش‌های نمونه"
              value={query}
              onChange={(event) => onQueryChange(event.currentTarget.value)}
            />
          </label>
        </div>
        <div aria-live="polite" className="jobs-grid">
          {children}
        </div>
        <div className="jobs-bottom reveal">
          <span>{countLabel}</span>
          <a className="btn btn-ghost" href="#match">
            پیدا کردن سفارش مناسب من <span>←</span>
          </a>
        </div>
      </div>
    </section>
  );
}

export function Match({
  step,
  result,
  selections,
  onSelect,
  onNext,
  onBack,
}: MatchProps) {
  const stepLabel = `مرحله ${formatNumber(step + 1)} از ۳ · ${matchSteps[step].label}`;
  const progress = `${((step + 1) / 3) * 100}%`;
  const selection = selections[step];
  return (
    <section className="section match-section cinematic-frame" id="match">
      <div className="container match-grid">
        <div className="match-copy reveal">
          <span className="eyebrow">پیشنهاد سریع واکا</span>
          <h2>
            بذار ببینیم چه کاری{" "}
            <span style={{ color: "var(--peach)" }}>می‌خوای بسپری!</span>
          </h2>
          <p>
            با چند انتخاب کوتاه، دسته مناسب کارت رو پیدا کن. این ابزار نمایشی
            بهت کمک می‌کنه سریع‌تر نوع کار روزمره‌ات رو مشخص کنی.
          </p>
          <div className="match-benefits">
            <div>
              <span>✓</span> انتخاب بر اساس نوع کار و زمان
            </div>
            <div>
              <span>✓</span> پیشنهاد دسته‌های قابل سفارش
            </div>
            <div>
              <span>✓</span> مناسب کارهای کوتاه و چندساعته
            </div>
          </div>
        </div>
        <div className="match-panel reveal">
          <Artwork
            alt="همراه واکا برای پیدا کردن دسته مناسب"
            className="match-mascot"
            loading="lazy"
            src="/images/landing/match-mascot.webp"
          />
          <div className="match-panel-head">
            <div>
              <h3>پروفایل سفارش تو</h3>
              <small>{stepLabel}</small>
            </div>
            <span className="icon-box">✦</span>
          </div>
          <div className="match-progress">
            <span style={{ width: progress }}></span>
          </div>
          {matchSteps.map(({ question, options }, index) => (
            <div
              key={question}
              className={
                step === index && !result ? "match-step active" : "match-step"
              }
              data-match-step={index + 1}
            >
              <h4>{question}</h4>
              <div className="match-options">
                {options.map(([value, label, icon]) => (
                  <button
                    key={value}
                    type="button"
                    className={
                      selections[index] === value
                        ? "match-option selected"
                        : "match-option"
                    }
                    data-value={value}
                    aria-pressed={selections[index] === value}
                    onClick={() => onSelect(value)}
                  >
                    <span className="opt-ico">{icon}</span>
                    {label}
                  </button>
                ))}
              </div>
            </div>
          ))}

          {result}
          <div
            className="match-controls"
            style={{ display: result ? "none" : undefined }}
          >
            <button
              type="button"
              className="btn btn-ghost"
              disabled={step === 0}
              onClick={onBack}
            >
              مرحله قبل
            </button>
            <button
              type="button"
              className="btn btn-primary"
              disabled={!selection}
              onClick={onNext}
            >
              {step === 2 ? "مشاهده نتیجه" : "ادامه ←"}
            </button>
          </div>
        </div>
      </div>
    </section>
  );
}

export function Stats() {
  return (
    <section
      aria-label="واکا در یک نگاه"
      className="stats-section cinematic-frame"
    >
      <div className="container">
        <div className="stats-grid">
          <div className="stat-card reveal">
            <span className="stat-icon">♙</span>
            <div className="stat-value" data-count="12000" data-suffix="+">
              ۰
            </div>
            <div className="stat-label">متخصص و جویای فرصت</div>
          </div>
          <div className="stat-card reveal">
            <span className="stat-icon">▣</span>
            <div className="stat-value" data-count="8500" data-suffix="+">
              ۰
            </div>
            <div className="stat-label">فرصت شغلی منتشرشده</div>
          </div>
          <div className="stat-card reveal">
            <span className="stat-icon">✦</span>
            <div className="stat-value" data-count="92" data-suffix="٪">
              ۰
            </div>
            <div className="stat-label">رضایت کاربران در نمونه نمایشی</div>
          </div>
          <div className="stat-card reveal">
            <span className="stat-icon">↗</span>
            <div className="stat-value" data-count="6400" data-suffix="+">
              ۰
            </div>
            <div className="stat-label">ارتباط و همکاری شکل‌گرفته</div>
          </div>
        </div>
        <p
          style={{
            textAlign: "center",
            color: "#92A19B",
            fontSize: "10px",
            margin: "15px 0 0",
          }}
        >
          اعداد بالا صرفاً نمونه نمایشی هستند و باید با آمار واقعی سامانه جایگزین
          شوند.
        </p>
      </div>
    </section>
  );
}

export function Testimonials({
  onScroll,
}: {
  onScroll: (direction: number) => void;
}) {
  return (
    <section className="section testimonials-section cinematic-frame">
      <div className="container">
        <div className="testimonial-head">
          <div className="section-heading reveal">
            <span className="eyebrow">صدای جامعه واکا</span>
            <h2>
              هر همکاری، <span className="gradient-text">یک داستان تازه</span>
            </h2>
            <p>تجربه‌های نمونه برای نمایش ساختار بخش نظرات کاربران.</p>
          </div>
          <div className="carousel-controls">
            <button
              aria-label="نظر قبلی"
              type="button"
              onClick={() => onScroll(1)}
            >
              →
            </button>
            <button
              aria-label="نظر بعدی"
              type="button"
              onClick={() => onScroll(-1)}
            >
              ←
            </button>
          </div>
        </div>
        <div className="testimonial-track" id="testimonialTrack">
          <article className="testimonial-card">
            <div className="testimonial-top">
              <span className="testimonial-avatar">
                <Artwork
                  alt="تصویر کاربر متخصص طراحی"
                  loading="lazy"
                  src="/images/landing/category-shopping.webp"
                />
              </span>
              <span>
                <strong>مریم احمدی</strong>
                <small>طراح رابط کاربری</small>
              </span>
              <span className="testimonial-stars">★★★★★</span>
            </div>
            <p>
              «وقتی مسیر و مهارت‌هام رو شفاف کردم، پیدا کردن فرصت‌های مرتبط برام
              خیلی ساده‌تر شد. تجربه‌ای که دوست دارم ادامه پیدا کنه.»
            </p>
            <div className="quote-mark">“</div>
          </article>
          <article className="testimonial-card">
            <div className="testimonial-top">
              <span className="testimonial-avatar">
                <Artwork
                  alt="تصویر کارفرما"
                  loading="lazy"
                  src="/images/landing/testimonial-ali.webp"
                />
              </span>
              <span>
                <strong>علی رضایی</strong>
                <small>مدیر یک تیم محصول</small>
              </span>
              <span className="testimonial-stars">★★★★★</span>
            </div>
            <p>
              «برای ما مهم بود فردی رو پیدا کنیم که با نیاز تیم هماهنگ باشه.
              دسته‌بندی روشن و معرفی مهارت‌ها، شروع خوبی برای این مسیر بود.»
            </p>
            <div className="quote-mark">“</div>
          </article>
          <article className="testimonial-card">
            <div className="testimonial-top">
              <span className="testimonial-avatar">
                <Artwork
                  alt="تصویر تولیدکننده محتوا"
                  loading="lazy"
                  src="/images/landing/category-study.webp"
                />
              </span>
              <span>
                <strong>نگار محمدی</strong>
                <small>تولیدکننده محتوا</small>
              </span>
              <span className="testimonial-stars">★★★★★</span>
            </div>
            <p>
              «اینکه بتونم فرصت‌ها رو بر اساس نوع همکاری و حوزه موردعلاقه‌ام
              ببینم، کمک کرد هدفمندتر تصمیم بگیرم.»
            </p>
            <div className="quote-mark">“</div>
          </article>
          <article className="testimonial-card">
            <div className="testimonial-top">
              <span className="testimonial-avatar">
                <Artwork
                  alt="تصویر توسعه‌دهنده"
                  loading="lazy"
                  src="/images/landing/category-cleaning.webp"
                />
              </span>
              <span>
                <strong>سامان کریمی</strong>
                <small>توسعه‌دهنده فرانت‌اند</small>
              </span>
              <span className="testimonial-stars">★★★★★</span>
            </div>
            <p>
              «پروفایل مهارت‌محور باعث می‌شه فقط عنوان شغلی دیده نشه؛ توانایی
              واقعی آدم‌ها هم فرصت دیده شدن پیدا می‌کنه.»
            </p>
            <div className="quote-mark">“</div>
          </article>
        </div>
      </div>
    </section>
  );
}

export function EverydayTasks() {
  return (
    <section className="app-section cinematic-frame">
      <div className="container">
        <div className="app-card reveal">
          <div className="app-copy">
            <span className="eyebrow">برای کارهای روزمره</span>
            <h2>
              کارهات رو <span className="gradient-text">سریع بسپار</span>
            </h2>
            <p>
              هر کاری که بشه در چند ساعت انجامش داد، می‌تونه در واکا ثبت بشه؛ از
              خرید و جابه‌جایی تا کارهای درسی و رسیدگی کوتاه‌مدت.
            </p>
            <div className="app-actions">
              <Link className="btn btn-primary" href="/employer/tasks/create">
                ثبت کار جدید <span>←</span>
              </Link>
              <a className="btn btn-light" href="#categories">
                مرور دسته‌ها
              </a>
            </div>
          </div>
          <div className="app-visual">
            <Artwork
              alt="کاراکتر پشتیبان واکا"
              className="app-mascot"
              loading="lazy"
              src="/images/landing/category-moving.webp"
            />
            <div className="phone-orbit"></div>
            <div className="phone-mock">
              <div className="phone-notch"></div>
              <div className="phone-logo">
                <span
                  className="brand-mark"
                  style={{
                    transform: "scale(.55)",
                    transformOrigin: "right center",
                    width: "22px",
                    height: "25px",
                  }}
                >
                  <i></i>
                  <i></i>
                  <i></i>
                  <i></i>
                </span>
                واکا
              </div>
              <div className="phone-banner">
                سلام! آماده‌ای یک کار کوچک رو بسپری؟
              </div>
              <div className="phone-line" style={{ width: "70%" }}></div>
              <div className="phone-line" style={{ width: "48%" }}></div>
              <div className="phone-job">
                خرید روزانه <span>امروز · حضوری</span>
              </div>
              <div className="phone-job">
                نوشتن جزوه <span>آنلاین · چندساعته</span>
              </div>
              <div
                className="phone-line"
                style={{ width: "60%", marginTop: "15px" }}
              ></div>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}

export function Faq() {
  const [openIndex, setOpenIndex] = useState<number | null>(0);
  const [height, setHeight] = useState(130);
  function toggle(index: number, button: HTMLButtonElement) {
    setOpenIndex(openIndex === index ? null : index);
    setHeight(button.nextElementSibling?.scrollHeight ?? 0);
  }
  return (
    <section className="section faq-section cinematic-frame" id="faq">
      <div className="container faq-layout">
        <div className="faq-intro reveal">
          <span className="eyebrow">پرسش‌های پرتکرار</span>
          <h2>
            قبل از شروع،
            <br />
            <span className="gradient-text">هرچی می‌خوای بدون</span>
          </h2>
          <p>
            اگر درباره مسیر استفاده از واکا سؤالی داری، جواب چند پرسش رایج رو
            اینجا پیدا می‌کنی.
          </p>
          <a className="btn btn-ghost" href="#join">
            شروع مسیر <span>←</span>
          </a>
        </div>
        <div className="faq-list reveal">
          <div className={openIndex === 0 ? "faq-item open" : "faq-item"}>
            <button
              aria-expanded={openIndex === 0}
              aria-controls="landing-answer-0"
              onClick={(event) => toggle(0, event.currentTarget)}
              className="faq-question"
              type="button"
            >
              <span>واکا برای چه کسانی مناسبه؟</span>
              <span>＋</span>
            </button>
            <div
              className="faq-answer"
              id="landing-answer-0"
              aria-hidden={openIndex !== 0}
              style={{ maxHeight: openIndex === 0 ? height : 0 }}
            >
              <p>
                واکا برای افرادیه که دنبال فرصت شغلی یا همکاری حرفه‌ای هستن و
                همین‌طور کارفرماهایی که می‌خوان متخصص مناسب رو پیدا کنن.
              </p>
            </div>
          </div>
          <div className={openIndex === 1 ? "faq-item open" : "faq-item"}>
            <button
              aria-expanded={openIndex === 1}
              aria-controls="landing-answer-1"
              onClick={(event) => toggle(1, event.currentTarget)}
              className="faq-question"
              type="button"
            >
              <span>چطور می‌تونم فرصت مناسب خودم رو پیدا کنم؟</span>
              <span>＋</span>
            </button>
            <div
              className="faq-answer"
              id="landing-answer-1"
              aria-hidden={openIndex !== 1}
              style={{ maxHeight: openIndex === 1 ? height : 0 }}
            >
              <p>
                با معرفی حوزه علاقه، مهارت‌ها و نوع همکاری موردنظرت می‌تونی
                جستجو رو هدفمندتر کنی و فرصت‌های مرتبط رو بررسی کنی.
              </p>
            </div>
          </div>
          <div className={openIndex === 2 ? "faq-item open" : "faq-item"}>
            <button
              aria-expanded={openIndex === 2}
              aria-controls="landing-answer-2"
              onClick={(event) => toggle(2, event.currentTarget)}
              className="faq-question"
              type="button"
            >
              <span>آیا کارفرماها هم می‌تونن در واکا ثبت‌نام کنن؟</span>
              <span>＋</span>
            </button>
            <div
              className="faq-answer"
              id="landing-answer-2"
              aria-hidden={openIndex !== 2}
              style={{ maxHeight: openIndex === 2 ? height : 0 }}
            >
              <p>
                بله. کارفرماها می‌تونن نیازهای همکاری خودشون رو معرفی کنن و به
                دنبال متخصص‌های متناسب با موقعیت موردنظرشون بگردن.
              </p>
            </div>
          </div>
          <div className={openIndex === 3 ? "faq-item open" : "faq-item"}>
            <button
              aria-expanded={openIndex === 3}
              aria-controls="landing-answer-3"
              onClick={(event) => toggle(3, event.currentTarget)}
              className="faq-question"
              type="button"
            >
              <span>استفاده از ابزار تطبیق هوشمند چطور کار می‌کنه؟</span>
              <span>＋</span>
            </button>
            <div
              className="faq-answer"
              id="landing-answer-3"
              aria-hidden={openIndex !== 3}
              style={{ maxHeight: openIndex === 3 ? height : 0 }}
            >
              <p>
                در این پیش‌نمایش، ابزار با چند انتخاب ساده و داده‌های نمونه کار
                می‌کنه. نسخه نهایی می‌تونه به پروفایل و فرصت‌های واقعی سامانه
                متصل بشه.
              </p>
            </div>
          </div>
          <div className={openIndex === 4 ? "faq-item open" : "faq-item"}>
            <button
              aria-expanded={openIndex === 4}
              aria-controls="landing-answer-4"
              onClick={(event) => toggle(4, event.currentTarget)}
              className="faq-question"
              type="button"
            >
              <span>آیا اطلاعات و فرصت‌های این صفحه واقعی هستند؟</span>
              <span>＋</span>
            </button>
            <div
              className="faq-answer"
              id="landing-answer-4"
              aria-hidden={openIndex !== 4}
              style={{ maxHeight: openIndex === 4 ? height : 0 }}
            >
              <p>
                این صفحه یک نمونه تعاملی محلیه؛ آمار، آگهی‌ها و تجربه‌های
                کاربران نمایشی هستن و برای انتشار باید به داده‌های واقعی واکا
                متصل بشن.
              </p>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}

export function Join() {
  return (
    <section className="final-cta cinematic-frame" id="join">
      <div className="container">
        <div className="cta-panel reveal">
          <div className="cta-copy">
            <span className="eyebrow">قدم بعدی از همین‌جا شروع می‌شه</span>
            <h2>
              آماده‌ای مسیرت رو
              <br />
              <span style={{ color: "var(--peach)" }}>با واکا بسازی؟</span>
            </h2>
            <p>
              چه دنبال یک فرصت تازه باشی، چه بخوای تیم بهتری بسازی؛ جای تو در
              دنیای واکا خالیه.
            </p>
            <div className="cta-actions">
              <a className="btn btn-peach" href="#match">
                پیدا کردن مسیر من <span>←</span>
              </a>
              <a className="btn btn-light" href="#categories">
                مرور دسته‌ها
              </a>
            </div>
          </div>
          <div className="cta-art">
            <Artwork
              alt="متخصص واکا آماده شروع یک مسیر تازه"
              loading="lazy"
              src="/images/landing/category-parcel.webp"
            />
          </div>
        </div>
      </div>
    </section>
  );
}

export function Footer() {
  return (
    <footer className="footer cinematic-frame">
      <div className="container">
        <div className="footer-v11-shell">
          <div className="footer-v11-brand">
            <a className="brand" href="#home">
              <span className="brand-mark">
                <i></i>
                <i></i>
                <i></i>
                <i></i>
              </span>
              واکا
            </a>
            <p>
              واکا پلی میان مهارت‌ها و فرصت‌هاست؛ برای ساختن ارتباط‌های حرفه‌ای
              و شروع مسیرهای تازه.
            </p>
            <div className="footer-v11-socials">
              <a aria-label="Instagram" aria-disabled="true">
                ◎
              </a>
              <a aria-label="LinkedIn" aria-disabled="true">
                in
              </a>
              <a aria-label="More" aria-disabled="true">
                ✦
              </a>
            </div>
          </div>
          <nav className="footer-v11-links" aria-label="پیوندهای پایین صفحه">
            <div className="footer-v11-col">
              <h4>دسترسی سریع</h4>
              <a href="#categories">دسته‌بندی‌ها</a>
              <Link href="/marketplace">فرصت‌های شغلی</Link>
              <a href="#how">چطور کار می‌کند؟</a>
            </div>
            <div className="footer-v11-col">
              <h4>همراهی با واکا</h4>
              <a href="#match">پیشنهاد هوشمند</a>
              <a href="#faq">سوالات متداول</a>
              <Link href="/register">عضویت در واکا</Link>
            </div>
            <div className="footer-v11-col">
              <h4>ارتباط با ما</h4>
              <a href="#faq">تماس با ما</a>
              <a href="#how">همکاری با واکا</a>
              <a href="#faq">قوانین و حریم خصوصی</a>
            </div>
          </nav>
          <div className="footer-v11-visual">
            <div className="footer-v11-ring"></div>
            <div className="footer-v11-tag top">
              <span>
                <small>یک اعلان تازه</small>
                <strong>فرصت جدید پیدا شد!</strong>
              </span>
              <b className="ok">✓</b>
            </div>
            <div className="footer-v11-tag bottom">
              <span className="typing">
                <i></i>
                <i></i>
                <i></i>
              </span>
              <small>در حال ساختن آینده...</small>
            </div>
            <span className="footer-v11-spark one">✦</span>
            <span className="footer-v11-spark two">✧</span>
            <Artwork
              alt="کاراکتر واکا در حال کار با لپ‌تاپ"
              className="footer-v11-mascot"
              loading="lazy"
              src="/images/landing/footer-mascot.gif"
            />
          </div>
          <div className="footer-v11-bottom">
            <a
              className="footer-v11-top"
              aria-label="بازگشت به بالای صفحه"
              href="#home"
            >
              ↑
            </a>
            <p>© تمامی حقوق این طرح برای واکا محفوظ است.</p>
            <p>
              طراحی‌شده با <span style={{ color: "var(--peach)" }}>♥</span> برای
              مسیرهای تازه
            </p>
          </div>
        </div>
      </div>
    </footer>
  );
}

export function LandingOverlays({
  helpOpen,
  onHelpToggle,
  message,
}: OverlayProps) {
  return (
    <>
      <div className="scroll-progress">
        <span></span>
      </div>
      <button
        aria-label="راهنمای واکا"
        className="floating-help"
        type="button"
        aria-expanded={helpOpen}
        aria-controls="landing-help"
        onClick={onHelpToggle}
        data-help-button=""
      >
        ?
      </button>
      <div
        className={helpOpen ? "help-pop open" : "help-pop"}
        id="landing-help"
      >
        <strong>به راهنمای واکا خوش اومدی!</strong>
        <p>از کجا شروع کنیم؟ یکی از مسیرها رو انتخاب کن.</p>
        <a href="#match">✦ پیدا کردن فرصت مناسب</a>
        <Link href="/marketplace">⌕ دیدن فرصت‌های شغلی</Link>
        <a href="#how">↗ آشنایی با مسیر واکا</a>
      </div>
      <div
        aria-live="polite"
        role="status"
        className={message ? "toast show" : "toast"}
      >
        {message}
      </div>
      <div aria-hidden="true" className="vaka-cursor" data-vaka-cursor="">
        <svg
          xmlns="http://www.w3.org/2000/svg"
          viewBox="0 0 64 64"
          role="img"
          aria-label="VaKa cursor"
        >
          <defs>
            <linearGradient id="dropFill" x1="0" y1="0" x2="1" y2="1">
              <stop offset="0" stopColor="#49DCCB"></stop>
              <stop offset=".48" stopColor="#28BDAA"></stop>
              <stop offset="1" stopColor="#1F6F62"></stop>
            </linearGradient>
            <linearGradient id="shine" x1="0" y1="0" x2="1" y2="1">
              <stop offset="0" stopColor="#FFFFFF" stopOpacity=".46"></stop>
              <stop offset="1" stopColor="#FFFFFF" stopOpacity="0"></stop>
            </linearGradient>
            <filter id="shadow" x="-30%" y="-30%" width="160%" height="170%">
              <feDropShadow
                dx="0"
                dy="2"
                stdDeviation="2"
                floodColor="#123F3A"
                floodOpacity=".32"
              ></feDropShadow>
            </filter>
          </defs>
          <g filter="url(#shadow)">
            <path
              d="M8 4.5 C5.3 3.4 2.8 5.5 3.8 8.5 L16.5 46.8 C21.2 61 38.4 65.2 51.2 54.4 C63.1 44.4 64.1 27.4 54.1 17.7 C45.4 9.2 22.2 8.2 8 4.5Z"
              fill="url(#dropFill)"
              stroke="#104E45"
              strokeWidth="3.2"
              strokeLinejoin="round"
            ></path>
            <path
              d="M10 9.5 C8 8.7 7.2 9.8 8.1 12.1 L16.2 35.4 C19.2 43.8 24.4 48.4 31.1 50.3"
              fill="none"
              stroke="url(#shine)"
              strokeWidth="3.2"
              strokeLinecap="round"
            ></path>

            <circle cx="26.3" cy="25.2" r="4.5" fill="#FF9B45"></circle>
            <circle cx="40.7" cy="25.2" r="4.5" fill="#0D4D43"></circle>
            <rect
              x="21.7"
              y="30"
              width="9.5"
              height="22"
              rx="4.75"
              transform="rotate(-43 26.45 41)"
              fill="#FF9B45"
            ></rect>
            <rect
              x="35.8"
              y="30"
              width="9.5"
              height="22"
              rx="4.75"
              transform="rotate(43 40.55 41)"
              fill="#0D4D43"
            ></rect>
            <path
              d="M30.8 39.8 L36.1 45.1 L32.3 49 L27.1 43.7Z"
              fill="#9DD4C6"
              opacity=".92"
            ></path>
          </g>
        </svg>
      </div>
    </>
  );
}
