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
    proof: "مسیرت رو با جامعه‌ای از متخصص‌ها شروع کن",
    cards: [
      ["فرصت‌های تازه", "هر روز یک مسیر جدید"],
      ["مهارت‌های تو", "دیده می‌شن و رشد می‌کنن"],
      ["ارتباط مؤثر", "با آدم‌های درست"],
    ],
  },
  employer: {
    title: ["یه کار کوچیک داری؟", "به مجری مناسب بسپارش."],
    description:
      "از خرید روزانه تا تحویل بسته، کارهای کوتاهت رو در واکا ثبت کن. پیشنهادهای مجری‌ها رو ببین، مجری مناسب رو انتخاب کن و انجام کار رو پیگیری کن.",
    primary: "ثبت سفارش جدید",
    primaryHref: "/employer/tasks/create",
    secondary: "روند سپردن کار",
    secondaryHref: "#how",
    proof: "کارهای چنددقیقه‌ای تا چندساعته رو راحت‌تر بسپار",
    cards: [
      ["کارهای کوچیک روزمره", "از خرید تا تحویل بسته"],
      ["ثبت سفارش", "شرح کار، زمان و بودجه"],
      ["انتخاب مجری", "بررسی پیشنهادها و پیگیری کار"],
    ],
  },
} as const;

export type Audience = keyof typeof audienceCopy;

export type SampleOrder = {
  id: number;
  title: string;
  company: string;
  category: "design" | "tech" | "marketing" | "support" | "finance" | "content";
  label: string;
  duration: string;
  mode: string;
  city: string;
  price: string;
  artwork: string;
  description: string;
};

export const categoryIconPath = "/images/landing/category-icons";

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
    artwork: `${categoryIconPath}/category-shopping.webp`,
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
    artwork: `${categoryIconPath}/category-cleaning.webp`,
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
    artwork: `${categoryIconPath}/category-care.webp`,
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
    artwork: `${categoryIconPath}/category-moving.webp`,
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
    artwork: `${categoryIconPath}/category-parcel.webp`,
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
    artwork: `${categoryIconPath}/category-study.webp`,
    description:
      "کمک در نوشتن جزوه، تایپ، تنظیم فایل و انجام کارهای درسی کوتاه به‌صورت آنلاین.",
  },
];

export const matchSteps = [
  {
    label: "مدت انجام",
    question: "حداکثر چقدر زمان برای انجام کار در نظر داری؟",
    options: [
      ["30", "۳۰ دقیقه", "⚡"],
      ["60", "۱ ساعت", "🕒"],
      ["120", "۲ ساعت", "🕒"],
      ["300", "۵ ساعت", "🕒"],
    ],
  },
  {
    label: "شیوه انجام",
    question: "چه شیوه‌ای برای انجام کار در نظر داری؟",
    options: [
      ["ANY", "فرقی نداره", "◎"],
      ["IN_PERSON", "حضوری", "🏠"],
      ["REMOTE", "آنلاین / غیرحضوری", "💻"],
    ],
  },
] as const;
