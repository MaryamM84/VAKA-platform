export interface TaskTimerInput {
  remainingSeconds: number | null;
  deadline: string | null;
  serverTime: string | null;
}

export function taskRemainingSeconds(input: TaskTimerInput, measuredAt: number): number | null {
  const server = input.serverTime ? Date.parse(input.serverTime) : NaN;
  const reference = Number.isFinite(server) ? server : measuredAt;
  const end = input.deadline ? Date.parse(input.deadline) : NaN;
  if (Number.isFinite(end)) return Math.max(0, (end - reference) / 1000);
  if (typeof input.remainingSeconds === "number" && Number.isFinite(input.remainingSeconds)) {
    return Math.max(0, input.remainingSeconds);
  }
  return null;
}

export function taskCountdown(initialSeconds: number, elapsedMilliseconds: number): string {
  const seconds = Math.max(0, Math.floor(initialSeconds - Math.max(0, elapsedMilliseconds) / 1000));
  return [Math.floor(seconds / 3600), Math.floor(seconds % 3600 / 60), seconds % 60]
    .map(part => String(part).padStart(2, "0")).join(":").replace(/\d/g, digit => "۰۱۲۳۴۵۶۷۸۹"[Number(digit)]);
}
