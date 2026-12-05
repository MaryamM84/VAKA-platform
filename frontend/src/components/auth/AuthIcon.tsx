import styles from "./AuthScreen.module.css";

export const logoPaths = [
  "M10 31c7-7 15-6 22 1l17 17-11 20a8 8 0 0 1-10 0L9 49c-6-6-6-12 1-18Z",
  "M70 31c-7-7-15-6-22 1L32 48l11 20a8 8 0 0 0 10 0l17-19c6-6 6-12 0-18Z",
  "m40 40 14 14-9 13c-3 4-7 4-10 0l-9-13z",
] as const;

const icons = {
  user: <><circle cx="12" cy="7" r="4" /><path d="M4 21v-2a7 7 0 0 1 7-7h2a7 7 0 0 1 7 7v2z" /></>,
  add: <><circle cx="15" cy="7" r="3.5" /><path d="M8 21v-2a6 6 0 0 1 6-6h2a6 6 0 0 1 6 6v2H8ZM2 9h8M6 5v8" /></>,
  phone: <><rect x="6" y="2" width="12" height="20" rx="2" /><path d="M11 18h2" /></>,
  lock: <><rect x="4.5" y="10" width="15" height="12" rx="2.5" /><path d="M8 10V6a4 4 0 1 1 8 0v4M12 15v3" /></>,
  eye: <><path d="M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12Z" /><circle cx="12" cy="12" r="3" /></>,
  eyeOff: <path d="m3 3 18 18M10.5 5.2 12 5c6 0 10 7 10 7a17 17 0 0 1-3 3.6M6.5 6.5C3.6 8.6 2 12 2 12s4 7 10 7c1.7 0 3.2-.5 4.5-1.3" />,
  arrow: <path d="M20 12H4m7-7-7 7 7 7" />,
  back: <path d="M5 12h14M13 6l6 6-6 6" />,
  chat: <><path d="M3 4h18a1 1 0 0 1 1 1v12a1 1 0 0 1-1 1H10l-6 4v-4H3a1 1 0 0 1-1-1V5a1 1 0 0 1 1-1Z" /><path d="M7 11h.01M12 11h.01M17 11h.01" strokeWidth="3" /></>,
  id: <><rect x="2" y="4" width="20" height="16" rx="2" /><circle cx="8" cy="10" r="2.5" /><path d="M4.5 17a3.5 3.5 0 0 1 7 0M15 9h4m-4 4h4m-4 4h3" /></>,
  fingerprint: <path d="M3 13v-2a9 9 0 0 1 18 0v3M6 17v-6a6 6 0 0 1 12 0v6m-9 4V11a3 3 0 1 1 6 0v8m-3-7v9m-8-4-.5 2m17-2 .5 2" />,
  clock: <><circle cx="12" cy="12" r="9" /><path d="M12 7v5l3 2" /></>,
};

export function AuthLogo() {
  return (
    <svg aria-hidden="true" viewBox="0 0 80 80" className={styles.logo}>
      <circle cx="23" cy="15" r="11" fill="#19735b" />
      <circle cx="58" cy="15" r="11" fill="#ff982e" />
      <path d={logoPaths[0]} fill="#19735b" />
      <path d={logoPaths[1]} fill="#ff982e" />
      <path d={logoPaths[2]} fill="#58ac8c" />
      <path d="M9 49 28 69a8 8 0 0 0 10 0l2-3-14-12-10-12z" fill="#105b49" opacity=".55" />
    </svg>
  );
}

export function AuthIcon({ name }: { name: keyof typeof icons }) {
  return (
    <svg aria-hidden="true" viewBox="0 0 24 24" className={styles.icon}>
      {icons[name]}
    </svg>
  );
}