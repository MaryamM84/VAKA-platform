"use client";

import { useEffect, useState } from "react";
import { getAssignedTask } from "@/lib/assigned-tasks";
import styles from "./tasks.module.css";
import { TaskIcon, taskDate } from "./TaskVisuals";
import { taskCountdown, taskRemainingSeconds, type TaskTimerInput } from "@/lib/task-timer";

export default function DeadlineTimer({ taskId, deadline, remainingSeconds, serverTime, measuredAt }: TaskTimerInput & { taskId: string; measuredAt: number }) {
  const [countdown, setCountdown] = useState<{ value: string | null; deadline: string | null }>({ value: null, deadline });
  useEffect(() => {
    const controller = new AbortController();
    let initial = taskRemainingSeconds({ deadline, remainingSeconds, serverTime }, measuredAt);
    let currentDeadline = deadline;
    let synchronizedAt = measuredAt;
    let refreshing = false;
    const update = () => {
      setCountdown({ value: initial === null ? null : taskCountdown(initial, Date.now() - synchronizedAt), deadline: currentDeadline });
    };
    async function refreshDeadline() {
      if (refreshing) return;
      refreshing = true;
      try {
        const task = await getAssignedTask(taskId, controller.signal);
        if (controller.signal.aborted) return;
        synchronizedAt = Date.now();
        currentDeadline = task.deadline_at;
        initial = task.status === "IN_PROGRESS" ? taskRemainingSeconds({
          deadline: task.deadline_at,
          remainingSeconds: task.remaining_seconds,
          serverTime: task.server_time,
        }, synchronizedAt) : null;
        update();
      } catch {
        // Keep ticking from the last successful response during a temporary failure.
      } finally {
        refreshing = false;
      }
    }
    const first = window.setTimeout(update, 0);
    const interval = window.setInterval(update, 1000);
    const poll = window.setInterval(() => void refreshDeadline(), 30000);
    function onVisibilityChange() {
      if (document.visibilityState === "visible") {
        update();
        void refreshDeadline();
      }
    }
    document.addEventListener("visibilitychange", onVisibilityChange);
    return () => {
      controller.abort();
      document.removeEventListener("visibilitychange", onVisibilityChange);
      window.clearTimeout(first);
      window.clearInterval(interval);
      window.clearInterval(poll);
    };
  }, [taskId, deadline, remainingSeconds, serverTime, measuredAt]);
  const { value } = countdown;
  return <div className={styles.timer}>
    <span className={styles.timerIcon}><TaskIcon name="timer"/></span>
    <div className={styles.timerText}>
      <small>زمان‌سنج مهلت تحویل کار</small>
      <div className={styles.timerValue}>
        <strong dir="ltr" role="timer" aria-label="زمان باقی‌مانده">{value ?? "—"}</strong>
        <small>{value === null ? "زمان باقی‌مانده در دسترس نیست" : value === "۰۰:۰۰:۰۰" ? "مهلت تحویل پایان یافته است" : "فرصت باقی‌مانده تا تحویل نهایی"}</small>
      </div>
      {countdown.deadline && <span className={styles.timerDeadline}>مهلت تحویل {taskDate(countdown.deadline)}</span>}
    </div>
  </div>;
}
