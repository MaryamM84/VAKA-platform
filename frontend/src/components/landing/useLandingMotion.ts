import { useEffect, type RefObject } from "react";
import { formatNumber } from "./landing-data";

const flowLabels = ["کشف توانایی", "کشف فرصت", "شروع همکاری"];
const interactive = 'a, button, summary, [role="button"], .job-card';
const clamp = (value: number) => Math.max(0, Math.min(1, value));

export function scrollToLandingSection(element: Element | null) {
  element?.scrollIntoView({
    behavior: matchMedia("(prefers-reduced-motion: reduce)").matches
      ? "instant"
      : "smooth",
  });
}

export function useLandingMotion(ref: RefObject<HTMLDivElement | null>) {
  useEffect(() => {
    const root = ref.current;
    if (!root) return;

    document.documentElement.classList.add("vaka-landing-active");
    const controller = new AbortController();
    const { signal } = controller;
    const reveal = observeReveal(root);
    const stopStats = animateStats(root);
    const stopScene = animateScroll(root, signal);
    const stopPointer = setupPointerMotion(root, signal);

    return () => {
      document.documentElement.classList.remove("vaka-landing-active");
      controller.abort();
      reveal?.disconnect();
      stopStats();
      stopScene();
      stopPointer?.();
    };
  }, [ref]);
}

function observeReveal(root: HTMLElement) {
  const elements = root.querySelectorAll(".reveal");
  if (!("IntersectionObserver" in window)) {
    elements.forEach((element) => element.classList.add("visible"));
    return;
  }
  const observer = new IntersectionObserver(
    (entries) => {
      for (const entry of entries) {
        if (!entry.isIntersecting) continue;
        entry.target.classList.add("visible");
        observer.unobserve(entry.target);
      }
    },
    { threshold: 0.12 },
  );
  elements.forEach((element) => observer.observe(element));
  return observer;
}

function animateStats(root: HTMLElement) {
  const elements = root.querySelectorAll<HTMLElement>("[data-count]");
  const paint = (element: HTMLElement, progress: number) => {
    const displayed = Math.floor(
      Number(element.dataset.count) * (1 - (1 - progress) ** 3),
    );
    const { prefix = "", suffix = "" } = element.dataset;
    element.textContent = `${prefix}${formatNumber(displayed)}${suffix}`;
  };
  if (
    !("IntersectionObserver" in window) ||
    matchMedia("(prefers-reduced-motion: reduce)").matches
  ) {
    elements.forEach((element) => paint(element, 1));
    return () => {};
  }

  const frames = new Map<HTMLElement, number>();
  const observer = new IntersectionObserver(
    (entries) => {
      for (const entry of entries) {
        if (!entry.isIntersecting) continue;
        const element = entry.target as HTMLElement;
        const start = performance.now();
        function tick(now: number) {
          const progress = clamp((now - start) / 1500);
          paint(element, progress);
          if (progress < 1) frames.set(element, requestAnimationFrame(tick));
          else frames.delete(element);
        }
        frames.set(element, requestAnimationFrame(tick));
        observer.unobserve(element);
      }
    },
    { threshold: 0.55 },
  );
  elements.forEach((element) => observer.observe(element));
  return () => {
    observer.disconnect();
    frames.forEach((frame) => cancelAnimationFrame(frame));
  };
}

function animateScroll(root: HTMLElement, signal: AbortSignal) {
  const bar = root.querySelector<HTMLElement>(".scroll-progress span");
  const journey = root.querySelector<HTMLElement>("#how");
  const sticky = root.querySelector<HTMLElement>("#flowSticky");
  const fill = root.querySelector<HTMLElement>("#flowProgressFill");
  const label = root.querySelector<HTMLElement>("#flowCurrentLabel");
  const path = root.querySelector<SVGPathElement>("#flowPathLive");
  const dot = root.querySelector<SVGCircleElement>("#flowPathDot");
  const controls = root.querySelectorAll<HTMLButtonElement>("[data-flow-jump]");
  const scenes = root.querySelectorAll<HTMLElement>(
    "[data-flow-copy], [data-flow-scene]",
  );
  const length = path?.getTotalLength() ?? 0;
  let frame = 0;
  let lastProgress = -1;

  const travel = () => Math.max(1, (journey?.offsetHeight ?? 0) - innerHeight);
  function update() {
    frame = 0;
    const pageTravel = document.documentElement.scrollHeight - innerHeight;
    if (bar)
      bar.style.width = `${pageTravel > 0 ? clamp(scrollY / pageTravel) * 100 : 0}%`;
    if (!journey || !sticky) return;
    const rect = journey.getBoundingClientRect();
    if (rect.bottom < 0 || rect.top > innerHeight) return;

    const progress = clamp(-rect.top / travel());
    const index = Math.min(2, Math.floor(progress * 3));
    if (
      sticky.dataset.active === String(index) &&
      Math.abs(progress - lastProgress) < 0.0015
    )
      return;
    lastProgress = progress;
    if (sticky.dataset.active !== String(index)) {
      sticky.dataset.active = String(index);
      for (const scene of scenes) {
        scene.classList.toggle(
          "is-active",
          Number(scene.dataset.flowCopy ?? scene.dataset.flowScene) === index,
        );
      }
      controls.forEach((button, buttonIndex) => {
        button.classList.toggle("is-active", buttonIndex === index);
        button.setAttribute("aria-pressed", String(buttonIndex === index));
      });
      if (label) label.textContent = flowLabels[index];
    }
    if (fill) fill.style.transform = `scaleX(${progress})`;
    if (path && dot && length) {
      const point = path.getPointAtLength(length * progress);
      dot.setAttribute("cx", point.x.toFixed(2));
      dot.setAttribute("cy", point.y.toFixed(2));
      path.style.strokeDasharray = String(length);
      path.style.strokeDashoffset = (length * (1 - progress)).toFixed(2);
    }
    sticky.style.setProperty("--flow-progress", progress.toFixed(4));
  }
  function schedule() {
    if (!frame) frame = requestAnimationFrame(update);
  }
  window.addEventListener("scroll", schedule, { passive: true, signal });
  window.addEventListener("resize", schedule, { passive: true, signal });
  controls.forEach((button, index) => {
    button.setAttribute("aria-pressed", String(index === 0));
    button.addEventListener(
      "click",
      () => {
        if (!journey) return;
        const top =
          journey.getBoundingClientRect().top +
          scrollY +
          (travel() * index) / 3;
        window.scrollTo({
          top: Math.ceil(top),
          behavior: matchMedia("(prefers-reduced-motion: reduce)").matches
            ? "instant"
            : "smooth",
        });
      },
      { signal },
    );
  });
  schedule();
  return () => cancelAnimationFrame(frame);
}

function setupPointerMotion(root: HTMLElement, signal: AbortSignal) {
  if (
    !matchMedia("(hover: hover) and (pointer: fine)").matches ||
    matchMedia("(prefers-reduced-motion: reduce)").matches
  )
    return;

  const hero = root.querySelector("#heroVisual");
  const mascot = root.querySelector<HTMLElement>("#heroCharacterShell");
  const speech = root.querySelector("#mascotSpeech");
  const cursor = root.querySelector<HTMLElement>("[data-vaka-cursor]");
  let frame = 0;
  let targetX = innerWidth / 2;
  let targetY = innerHeight / 2;
  let cursorX = targetX;
  let cursorY = targetY;
  const options = { signal, passive: true };

  hero?.addEventListener(
    "pointerenter",
    () => {
      if (!mascot) return;
      hero.classList.add("is-watching");
      mascot.classList.remove("is-greeting");
      void mascot.offsetWidth;
      mascot.classList.add("is-greeting");
      if (speech) speech.textContent = "سلام! خوش اومدی 👋";
    },
    options,
  );
  hero?.addEventListener(
    "pointerleave",
    () => {
      hero.classList.remove("is-watching");
      mascot?.classList.remove("is-greeting");
      if (speech) speech.textContent = "سلام! دنبال چی می‌گردی؟";
    },
    options,
  );
  mascot?.addEventListener(
    "animationend",
    (event) => {
      if (event.animationName === "vaka-landing-heroWelcome")
        mascot.classList.remove("is-greeting");
    },
    options,
  );

  root.addEventListener(
    "pointermove",
    (event) => {
      if (!(event.target instanceof Element)) return;
      const button = event.target.closest<HTMLElement>(".btn");
      const card = event.target.closest<HTMLElement>(".job-card");
      for (const element of [button, card]) {
        if (!element) continue;
        const rect = element.getBoundingClientRect();
        const x = event.clientX - rect.left - rect.width / 2;
        const y = event.clientY - rect.top - rect.height / 2;
        element.style.transform =
          element === button
            ? `translate(${x * 0.07}px, ${y * 0.07 - 2}px)`
            : `perspective(900px) rotateY(${(x / rect.width) * 5}deg) rotateX(${(-y / rect.height) * 5}deg) translateY(-4px)`;
      }
    },
    options,
  );
  root.addEventListener(
    "pointerout",
    (event) => {
      if (!(event.target instanceof Element)) return;
      const into =
        event.relatedTarget instanceof Element ? event.relatedTarget : null;
      for (const selector of [".btn", ".job-card"]) {
        const target = event.target.closest<HTMLElement>(selector);
        if (target && !target.contains(into)) target.style.transform = "";
      }
    },
    options,
  );

  function moveCursor() {
    if (!cursor) return;
    cursorX += (targetX - cursorX) * 0.38;
    cursorY += (targetY - cursorY) * 0.38;
    cursor.style.transform = `translate3d(${cursorX - 4}px, ${cursorY - 5}px, 0)`;
    frame =
      Math.abs(targetX - cursorX) + Math.abs(targetY - cursorY) > 0.12
        ? requestAnimationFrame(moveCursor)
        : 0;
  }
  window.addEventListener(
    "pointermove",
    (event) => {
      if (event.pointerType !== "mouse") return;
      targetX = event.clientX;
      targetY = event.clientY;
      root.classList.add("has-vaka-cursor");
      cursor?.classList.add("is-visible");
      cursor?.classList.toggle(
        "is-link",
        event.target instanceof Element && !!event.target.closest(interactive),
      );
      if (!frame) frame = requestAnimationFrame(moveCursor);
    },
    options,
  );
  const hideCursor = () => {
    root.classList.remove("has-vaka-cursor");
    cursor?.classList.remove("is-visible", "is-link", "is-pressed");
  };
  document.documentElement.addEventListener(
    "pointerleave",
    hideCursor,
    options,
  );
  window.addEventListener("blur", hideCursor, { signal });
  window.addEventListener(
    "pointerdown",
    () => cursor?.classList.add("is-pressed"),
    options,
  );
  window.addEventListener(
    "pointerup",
    () => cursor?.classList.remove("is-pressed"),
    options,
  );
  window.addEventListener("pointercancel", hideCursor, options);
  return () => {
    cancelAnimationFrame(frame);
    hideCursor();
  };
}
