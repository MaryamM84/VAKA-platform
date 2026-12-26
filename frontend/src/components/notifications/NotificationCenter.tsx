"use client";

import Link from "next/link";
import { useEffect, useId, useRef, useState } from "react";
import { useAdminAccess } from "@/components/admin/AdminAccess";
import type { Notice } from "@/lib/notifications";
import { useNotifications } from "./NotificationProvider";
import s from "./Notifications.module.css";

const paths = {
  bell: "M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9M10 21h4",
  offer: "M21 11a9 9 0 0 1-13 8l-5 2 2-6A9 9 0 1 1 21 11ZM8 10h8m-8 4h5",
  task: "M9 5H5v16h14V5h-4M9 3h6v4H9zM8 14l3 3 5-6",
  admin: "M12 2l9 4v5q0 7-9 11-9-4-9-11V6zM12 8v5m0 3v.1",
  wallet: "M20 8H5a2 2 0 0 1 0-4h13v4M3 6v12a2 2 0 0 0 2 2h15V8m1 4h-5a2 2 0 0 0 0 4h5z",
  rating: "M12 2l3 6 7 1-5 5 1 7-6-3-6 3 1-7-5-5 7-1z",
  check: "M2 12l5 5L18 6M12 16l2 2 8-9",
  arrow: "M15 6l-6 6 6 6",
};

function Icon({ name }: { name: keyof typeof paths }) {
  return (
    <svg
      aria-hidden="true"
      width="19"
      height="19"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.7"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <path d={paths[name]} />
    </svg>
  );
}

const fa = (n: number) => n.toLocaleString("fa-IR");
const stamp = (at: string) =>
  new Date(at).toLocaleString("fa-IR", { dateStyle: "medium", timeStyle: "short" });
function relative(at: string, now: number) {
  const minutes = Math.floor((now - Date.parse(at)) / 60000);
  if (minutes < 1) return "همین حالا";
  if (minutes < 60) return fa(minutes) + " دقیقه پیش";
  if (minutes < 1440) return fa(Math.floor(minutes / 60)) + " ساعت پیش";
  return new Date(at).toLocaleDateString("fa-IR");
}

function Details({ item, back, leave }: { item: Notice; back: () => void; leave?: () => void }) {
  const ref = useRef<HTMLDialogElement>(null);
  const title = useId();
  useEffect(() => {
    const dialog = ref.current!;
    dialog.showModal();
    // A modal sits above every z-index. Put the landing cursor in the top layer last.
    const cursor = document.querySelector<HTMLElement>("[data-vaka-cursor]");
    if (cursor && "showPopover" in cursor) {
      cursor.popover = "manual";
      cursor.showPopover();
    }
    return () => {
      cursor?.removeAttribute("popover");
      dialog.close();
    };
  }, []);
  return (
    <dialog
      ref={ref}
      aria-labelledby={title}
      className={s.detail}
      onCancel={back}
      onClick={(e) => {
        if (e.target === e.currentTarget) back();
      }}
    >
      <div>
        <span className={s.tag}>{item.title}</span>
        <h2 id={title}>{item.subject}</h2>
        <dl>
          {item.facts?.map(([name, value]) => (
            <div key={name}>
              <dt>{name}</dt>
              <dd>{value}</dd>
            </div>
          ))}
          <div>
            <dt>زمان</dt>
            <dd>{stamp(item.at)}</dd>
          </div>
        </dl>
        {item.review && (
          <Link className={s.review} href={item.review} onClick={leave}>
            بررسی نتیجه و تأیید تحویل
          </Link>
        )}
        <div className={s.actions}>
          <Link href={item.href} onClick={leave}>
            {item.action}
            <Icon name="arrow" />
          </Link>
          <button type="button" onClick={back}>
            بازگشت به اعلان‌ها
          </button>
        </div>
      </div>
    </dialog>
  );
}

function List({ close }: { close?: () => void }) {
  const { items, read, now, mark, refresh, more, busy, loading, error } = useNotifications();
  const [unread, setUnread] = useState(false);
  const [selected, select] = useState<Notice>();
  const fresh = items.filter((item) => !read.has(item.id));
  const visible = unread ? fresh : items;
  const active = selected && items.find((n) => n.id === selected.id);
  const leave = () => {
    select(undefined);
    close?.();
  };
  return (
    <section className={s.list} aria-label="مرکز اعلان‌ها">
      <div className={s.top}>
        <strong>اعلان‌ها</strong>
        {!!fresh.length && (
          <>
            <span className={s.tag}>{fa(fresh.length)}</span>
            <button type="button" onClick={() => mark(fresh)}>
              <Icon name="check" />
              خواندن همه
            </button>
          </>
        )}
      </div>
      <div className={s.filters}>
        <button type="button" aria-pressed={!unread} onClick={() => setUnread(false)}>
          همه
        </button>
        <button type="button" aria-pressed={unread} onClick={() => setUnread(true)}>
          خوانده‌نشده
        </button>
      </div>
      {loading && <p role="status">در حال دریافت اعلان‌ها…</p>}
      {error && (
        <p role="status">
          دریافت برخی اعلان‌ها ممکن نشد.{" "}
          <button type="button" disabled={busy} onClick={() => refresh()}>
            تلاش مجدد
          </button>
        </p>
      )}
      {!loading && !error && !visible.length && (
        <p role="status">{unread ? "اعلان خوانده‌نشده‌ای ندارید." : "هنوز اعلانی ندارید."}</p>
      )}
      {(close ? visible.slice(0, 5) : visible).map((item) => (
        <button
          type="button"
          key={item.id}
          className={s.row}
          data-pending={item.pending}
          data-fresh={!read.has(item.id)}
          aria-haspopup="dialog"
          onClick={() => {
            mark([item]);
            select(item);
          }}
        >
          <span className={s.icon} data-kind={item.kind}>
            <Icon name={item.kind} />
          </span>
          <span className={s.copy}>
            <span>
              <strong>{item.title}</strong>
              <time dateTime={item.at} title={stamp(item.at)}>
                {close ? relative(item.at, now) : stamp(item.at)}
              </time>
            </span>
            <span>
              <span>{item.subject}</span>
              {item.pending && (
                <b>
                  بررسی <Icon name="arrow" />
                </b>
              )}
            </span>
          </span>
        </button>
      ))}
      {close ? (
        <Link className={s.more} href="/notifications" onClick={close}>
          مشاهده همه اعلان‌ها <Icon name="arrow" />
        </Link>
      ) : (
        more && (
          <button className={s.more} type="button" disabled={busy} onClick={() => refresh(true)}>
            نمایش بیشتر
          </button>
        )
      )}
      {active && <Details item={active} back={() => select(undefined)} leave={leave} />}
    </section>
  );
}

export function NotificationBell() {
  const { key, items, read } = useNotifications();
  const count = items.filter((n) => !read.has(n.id)).length;
  const [open, setOpen] = useState(false);
  const root = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const id = useId();
  useEffect(() => {
    if (!open) return;
    function outside(e: Event) {
      if (!root.current?.contains(e.target as Node)) setOpen(false);
    }
    function escape(e: KeyboardEvent) {
      if (e.key === "Escape" && !root.current?.querySelector("dialog[open]")) {
        setOpen(false);
        trigger.current?.focus();
      }
    }
    document.addEventListener("pointerdown", outside);
    document.addEventListener("focusin", outside);
    document.addEventListener("keydown", escape);
    return () => {
      document.removeEventListener("pointerdown", outside);
      document.removeEventListener("focusin", outside);
      document.removeEventListener("keydown", escape);
    };
  }, [open]);
  if (!key) return null;
  return (
    <div ref={root} className={s.wrap}>
      <button
        ref={trigger}
        className={s.bell}
        type="button"
        aria-expanded={open}
        aria-controls={open ? id : undefined}
        aria-label={count ? `اعلان‌ها، ${fa(count)} خوانده‌نشده` : "اعلان‌ها"}
        onClick={() => setOpen(!open)}
      >
        <Icon name="bell" />
        {!!count && <span dir="ltr">{count > 99 ? "۹۹+" : fa(count)}</span>}
      </button>
      {open && (
        <div id={id} className={s.popup}>
          <List key={key} close={() => setOpen(false)} />
        </div>
      )}
    </div>
  );
}

export function NotificationHistory() {
  const { access, retry } = useAdminAccess();
  const { key } = useNotifications();
  return (
    <main className={s.history}>
      {key ? (
        <List key={key} />
      ) : access === "guest" ? (
        <Link href="/login">برای مشاهده اعلان‌ها وارد شوید</Link>
      ) : access === "error" ? (
        <button onClick={retry}>تلاش دوباره برای دریافت حساب</button>
      ) : (
        <p>در حال بررسی حساب…</p>
      )}
    </main>
  );
}
