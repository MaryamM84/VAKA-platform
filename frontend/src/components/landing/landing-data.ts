const persianNumbers = new Intl.NumberFormat("fa-IR");
export const formatNumber = (value: number) => persianNumbers.format(value);

export const audienceCopy = {
  candidate: {
    title: ["مهارتت رو پیدا کن،", "فرصتت رو بساز."],
    description:
      "واکا جاییه که توانایی‌های تو به فرصت‌های واقعی وصل می‌شن. مسیر مناسب خودت رو پیدا کن، با آدم‌های درست آشنا شو و قدم بعدی شغلیت رو هوشمندانه بردار.",
    primary: "فرصت مناسب من رو پیدا کن",
    primaryHref: "#match",
    secondary: "دیدن فرصت‌های شغلی",
    secondaryHref: "/marketplace",
    cards: [
      ["فرصت‌های تازه", "هر روز یک مسیر جدید"],
      ["مهارت‌های تو", "دیده می‌شن و رشد می‌کنن"],
      ["ارتباط مؤثر", "با آدم‌های درست"],
    ],
  },
  employer: {
    title: ["تیم بهتری بساز،", "متخصص درست رو پیدا کن."],
    description:
      "برای رشد کسب‌وکارت به آدم‌های درست نیاز داری. در واکا مهارت‌ها رو ببین، نیازت رو دقیق‌تر معرفی کن و مسیر همکاری حرفه‌ای رو کوتاه‌تر کن.",
    primary: "نیازم رو تعریف می‌کنم",
    primaryHref: "/employer/tasks/create",
    secondary: "مشاهده متخصص‌ها",
    secondaryHref: "#how",
    cards: [
      ["متخصص‌های توانمند", "مهارت، فراتر از عنوان"],
      ["نیاز تیم تو", "شفاف و هدفمند معرفی می‌شه"],
      ["همکاری مؤثر", "با انتخاب آگاهانه"],
    ],
  },
} as const;

export type Audience = keyof typeof audienceCopy;

export const orderFilters = [
  ["all", "همه سفارش‌ها"],
  ["design", "خرید"],
  ["tech", "نظافت"],
  ["marketing", "مراقبت"],
  ["support", "جابجایی"],
  ["finance", "امانت"],
  ["content", "درسی"],
] as const;

export type OrderFilter = (typeof orderFilters)[number][0];
export type Category = Exclude<OrderFilter, "all">;

export type SampleOrder = {
  id: number;
  title: string;
  company: string;
  category: Category;
  label: string;
  duration: string;
  mode: string;
  city: string;
  price: string;
  artwork: string;
  description: string;
};

const artworkPath = "/images/landing";

export function sampleOrderTaskId(orderId: SampleOrder["id"]) {
  return `sample-${orderId}`;
}

export const sampleOrders: readonly SampleOrder[] = [
  {
    id: 1,
    title: "خرید روزانه و سوپرمارکت",
    company: "سفارش فوری در محله",
    category: "design",
    label: "خرید",
    duration: "۱ تا ۲ ساعت",
    mode: "حضوری",
    city: "همه شهرها",
    price: "از ۲۵۰ هزار",
    artwork: `${artworkPath}/category-care.webp`,
    description:
      "خرید اقلام روزانه از سوپرمارکت یا داروخانه و تحویل سریع به سفارش‌دهنده.",
  },
  {
    id: 2,
    title: "شست‌وشوی خودرو در محل",
    company: "رسیدگی سبک در منزل",
    category: "tech",
    label: "نظافت",
    duration: "۲ تا ۳ ساعت",
    mode: "در محل شما",
    city: "همه شهرها",
    price: "از ۳۵۰ هزار",
    artwork: `${artworkPath}/category-cleaning.webp`,
    description:
      "شست‌وشوی خودرو، تمیزکاری اولیه و مرتب‌سازی سبک با هماهنگی قبلی در محل.",
  },
  {
    id: 3,
    title: "پت‌گردانی و مراقبت کوتاه",
    company: "همراهی چندساعته",
    category: "marketing",
    label: "مراقبت",
    duration: "۱ تا ۳ ساعت",
    mode: "حضوری",
    city: "داخل شهر",
    price: "از ۲۵۰ هزار",
    artwork: `${artworkPath}/category-shopping.webp`,
    description:
      "گرداندن حیوان خانگی، سرزدن کوتاه و مراقبت چندساعته با زمان‌بندی منعطف.",
  },
  {
    id: 4,
    title: "حمل سبک و جابه‌جایی داخل شهر",
    company: "برای وسایل کوچک",
    category: "support",
    label: "جابجایی",
    duration: "۲ تا ۴ ساعت",
    mode: "داخل شهر",
    city: "همه شهرها",
    price: "از ۴۰۰ هزار",
    artwork: `${artworkPath}/category-moving.webp`,
    description:
      "کمک برای انتقال وسایل کوچک، جابه‌جایی سبک و همراهی در مسیرهای شهری.",
  },
  {
    id: 5,
    title: "رساندن بسته و تحویل امانت",
    company: "تحویل سریع و امن",
    category: "finance",
    label: "امانت",
    duration: "کمتر از ۲ ساعت",
    mode: "حضوری",
    city: "داخل شهر",
    price: "از ۳۰۰ هزار",
    artwork: `${artworkPath}/category-parcel.webp`,
    description:
      "تحویل بسته، رساندن امانت یا همراهی کوتاه برای انجام یک کار فوری روزانه.",
  },
  {
    id: 6,
    title: "نوشتن جزوه و حل تمرین",
    company: "سفارش درسی و نوشتاری",
    category: "content",
    label: "درسی",
    duration: "پروژه‌ای",
    mode: "آنلاین",
    city: "همه شهرها",
    price: "از ۲۰۰ هزار",
    artwork: `${artworkPath}/category-study.webp`,
    description:
      "کمک در نوشتن جزوه، تایپ، تنظیم فایل و انجام کارهای درسی کوتاه به‌صورت آنلاین.",
  },
];

export const matchSteps = [
  {
    label: "نوع کار",
    question: "چه کاری می‌خوای بسپری؟",
    options: [
      ["design", "خرید و امور بیرون", "🛒"],
      ["tech", "رسیدگی و نظافت سبک", "🧼"],
      ["marketing", "همراهی و مراقبت کوتاه", "🐾"],
      ["support", "حمل سبک و جابه‌جایی", "📦"],
      ["finance", "تحویل، همراهی و امانت", "🛵"],
      ["content", "درسی و نوشتاری", "✍"],
    ],
  },
  {
    label: "زمان انجام",
    question: "سطح تجربه‌ات رو چطور توصیف می‌کنی؟",
    options: [
      ["junior", "همین امروز", "⚡"],
      ["mid", "تا ۲۴ ساعت آینده", "🕒"],
      ["senior", "تا چند روز آینده", "📅"],
      ["flexible", "زمانش منعطفه", "∞"],
    ],
  },
  {
    label: "شیوه انجام",
    question: "چه نوع همکاری برات مناسب‌تره؟",
    options: [
      ["remote", "در محل شما", "🏠"],
      ["onsite", "بیرون از منزل / داخل شهر", "🛣"],
      ["hybrid", "آنلاین / غیرحضوری", "💻"],
      ["any", "فرقی نداره", "◎"],
    ],
  },
] as const;

const categoryTags: Record<Category, readonly string[]> = {
  design: ["سوپرمارکت", "داروخانه"],
  tech: ["شستن ماشین", "مرتب‌سازی"],
  marketing: ["پت‌گردانی", "سرزدن کوتاه"],
  support: ["حمل سبک", "وسایل کوچک"],
  finance: ["رساندن بسته", "تحویل امانت"],
  content: ["جزوه", "حل تمرین"],
};
const urgencyScores = [93, 91, 89, 90];

export function getMatchResult(selections: readonly (string | null)[]) {
  const category = matchSteps[0].options.find(([id]) => id === selections[0]);
  const urgencyIndex = matchSteps[1].options.findIndex(
    ([id]) => id === selections[1],
  );
  const mode = matchSteps[2].options.find(([id]) => id === selections[2]);
  if (!category || urgencyIndex < 0 || !mode) return null;

  const urgency = matchSteps[1].options[urgencyIndex][1];
  return {
    score: formatNumber(urgencyScores[urgencyIndex]) + "٪",
    category: category[1],
    urgency,
    mode: mode[1],
    tags: [...categoryTags[category[0]], urgency],
  };
}
