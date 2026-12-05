"use client";

import Image from "next/image";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { createContext, useCallback, useContext, useLayoutEffect, useRef, type ReactNode } from "react";
import { AuthIcon, AuthLogo } from "./AuthIcon";
import AuthParticles from "./AuthParticles";
import styles from "./AuthScreen.module.css";

const tabs = [
  { href: "/login", icon: "user", label: "ورود به حساب کاربری" },
  { href: "/register", icon: "add", label: "ثبت‌نام در سامانه" },
] as const;

const AuthCardTransition = createContext<(body: HTMLElement | null) => void>(() => {});

export function useAuthCardTransition() {
  return useContext(AuthCardTransition);
}

export function AuthSelectionHighlight({
  options,
  secondSelected,
}: {
  options: readonly { label: string; icon: Parameters<typeof AuthIcon>[0]["name"] }[];
  secondSelected: boolean;
}) {
  return (
    <div className={styles.tabHighlight} data-second={secondSelected} aria-hidden="true">
      <div className={styles.tabHighlightTrack}>
        {options.map(({ icon, label }) => (
          <span key={label} className={styles.tabLabel}><AuthIcon name={icon} /> {label}</span>
        ))}
      </div>
    </div>
  );
}

export default function AuthScreen({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const illustration = useRef<HTMLDivElement>(null);
  const card = useRef<HTMLElement>(null);
  const content = useRef<HTMLDivElement>(null);
  const previousHeight = useRef(0);
  const contentAnimation = useRef<Animation | null>(null);
  const previousPath = useRef(pathname);
  const isRegister = pathname === "/register";

  useLayoutEffect(() => {
    const section = card.current;
    if (!section) return;

    const motion = window.matchMedia("(prefers-reduced-motion: reduce)");
    const measure = () => { previousHeight.current = section.getBoundingClientRect().height; };
    const observer = new ResizeObserver(measure);
    const cancelAnimations = () => {
      for (const animation of section.getAnimations()) animation.cancel();
      contentAnimation.current?.cancel();
    };

    measure();
    observer.observe(section);
    motion.addEventListener("change", cancelAnimations);

    return () => {
      observer.disconnect();
      motion.removeEventListener("change", cancelAnimations);
      cancelAnimations();
    };
  }, []);

  const animateCard = useCallback((body: HTMLElement | null) => {
    const section = card.current;
    if (!section) return;

    const [activeResize] = section.getAnimations();
    const from = activeResize ? section.getBoundingClientRect().height : previousHeight.current;
    activeResize?.cancel();
    contentAnimation.current?.cancel();
    const to = section.getBoundingClientRect().height;

    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;

    if (from && Math.abs(from - to) >= 1) {
      section.animate(
        [{ height: `${from}px`, overflow: "clip" }, { height: `${to}px`, overflow: "clip" }],
        { duration: 540, easing: "cubic-bezier(.36, 0, .23, 1.035)" },
      );
    }

    contentAnimation.current = body?.animate(
      [{ opacity: 0.3, transform: "translateY(7px)" }, { opacity: 1, transform: "translateY(0)" }],
      { duration: 330, easing: "cubic-bezier(.2, .65, .25, 1)" },
    ) ?? null;
  }, []);

  useLayoutEffect(() => {
    if (previousPath.current === pathname) return;
    previousPath.current = pathname;
    animateCard(content.current);
  }, [animateCard, pathname]);

  function goBack() {
    const navigation = (window as Window & { navigation?: { canGoBack: boolean } }).navigation;
    if (navigation?.canGoBack ?? window.history.length > 1) {
      router.back();
    } else {
      router.push("/");
    }
  }

  return (
    <main className={styles.screen} dir="rtl">
      <AuthParticles illustration={illustration} />
      <div className={styles.shell}>
        <header className={styles.top}>
          <div className={styles.brand}><AuthLogo /> واکا</div>
          <button type="button" className={styles.pageBack} onClick={goBack}>
            <AuthIcon name="back" /> بازگشت
          </button>
        </header>

        <div className={styles.layout}>
          <section
            ref={card}
            className={styles.card}
            data-route={isRegister ? "register" : "login"}
            aria-label={isRegister ? "ثبت‌نام در سامانه" : "ورود به حساب کاربری"}
          >
            <nav className={styles.tabs} aria-label="حساب کاربری">
              {tabs.map(({ href, icon, label }) => (
                <Link key={href} href={href} scroll={false} aria-current={pathname === href ? "page" : undefined}>
                  <AuthIcon name={icon} /> {label}
                </Link>
              ))}
              <AuthSelectionHighlight options={tabs} secondSelected={isRegister} />
            </nav>
            <div className={styles.content} ref={content}>
              <AuthCardTransition.Provider value={animateCard}>{children}</AuthCardTransition.Provider>
            </div>
            <div className={styles.bottom}>
              <span><AuthIcon name="lock" />حساب کاربری واکا</span>
              <Link href="/terms">قوانین و حریم خصوصی</Link>
            </div>
          </section>

          <figure className={styles.hero}>
            <div className={styles.art} ref={illustration}>
              <Image
                src="/images/auth-welcome.png"
                alt="تصویرسازی خانمی با لپ‌تاپ روی صندلی سبز، کنار گلدان و پنجره"
                width={1142}
                height={1377}
                sizes="(max-width: 680px) 174px, (max-width: 900px) 43vw, 500px"
                loading="eager"
              />
            </div>
            <figcaption className={styles.heroCaption}>خوشحالیم که دوباره می‌بینیمت</figcaption>
          </figure>
        </div>

        <footer className={styles.footer}>واکا · تجربه‌ای ساده و صمیمی برای ورود به حساب کاربری</footer>
      </div>
    </main>
  );
}

export function AuthHeading({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className={styles.welcome}>
      <div className={styles.welcomeLine}>
        <AuthLogo />
        <h1>{title}</h1>
      </div>
      <p>{children}</p>
    </div>
  );
}

export function AuthSubmit({ children, disabled }: { children: ReactNode; disabled: boolean }) {
  return (
    <button className={styles.primary} type="submit" disabled={disabled}>
      {children}
      <AuthIcon name="arrow" />
    </button>
  );
}