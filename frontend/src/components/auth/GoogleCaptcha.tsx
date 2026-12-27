import Script from "next/script";
import { useCallback, useEffect, useRef, useState } from "react";

type Recaptcha = {
  ready: (callback: () => void) => void;
  render: (container: HTMLElement, options: {
    sitekey: string;
    size: "normal" | "compact";
    callback: (token: string) => void;
    "expired-callback": () => void;
    "error-callback": () => void;
  }) => number;
  reset: (id: number) => void;
};

export default function GoogleCaptcha({
  siteKey, onChange, onUnavailable,
}: {
  siteKey: string;
  onUnavailable?: () => void;
  onChange: (token: string, message?: string) => void;
}) {
  const host = useRef<HTMLDivElement>(null);
  const widget = useRef<number | undefined>(undefined);
  const [ready, setReady] = useState(false);
  const unavailable = useCallback(() => {
    if (!host.current) return;
    if (onUnavailable) onUnavailable();
    else onChange("", "کپچای گوگل در دسترس نیست. دوباره تلاش کنید.");
  }, [onChange, onUnavailable]);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      if (widget.current === undefined) unavailable();
    }, 15000);
    return () => {
      window.clearTimeout(timer);
      if (widget.current !== undefined) {
        (window as Window & { grecaptcha?: Recaptcha }).grecaptcha?.reset(widget.current);
        widget.current = undefined;
      }
    };
  }, [unavailable]);

  useEffect(() => {
    if (!ready) return;
    const api = (window as Window & { grecaptcha?: Recaptcha }).grecaptcha;
    if (!api?.ready) return unavailable();
    api.ready(() => {
      const element = host.current;
      if (!element || widget.current !== undefined) return;
      try {
        widget.current = api.render(element, {
          sitekey: siteKey,
          size: element.clientWidth < 304 ? "compact" : "normal",
          callback: (token) => { if (host.current) onChange(token); },
          "expired-callback": () => {
            if (host.current) onChange("", "زمان تأیید تمام شد. دوباره تأیید کنید.");
          },
          "error-callback": unavailable,
        });
      } catch {
        unavailable();
      }
    });
  }, [ready, siteKey, onChange, unavailable]);

  return (
    <>
      <Script
        src="https://www.google.com/recaptcha/api.js?render=explicit&hl=fa"
        onReady={() => setReady(true)}
        onError={unavailable}
      />
      <div ref={host} dir="ltr" />
    </>
  );
}
