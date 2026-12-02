"use client";

import { useEffect, useRef, useState, type Dispatch, type SetStateAction } from "react";
import type { EmployerTaskApi } from "@/lib/employer-api";
import type { TaskLocationInput } from "@/lib/task-api";
import "leaflet/dist/leaflet.css";

type Point = {
  location_type: string;
  city: string;
  region: string;
  latitude: string;
  longitude: string;
};

const emptyPoint = (): Point => ({ location_type: "SERVICE", city: "", region: "", latitude: "", longitude: "" });

export function initialLocations(task: EmployerTaskApi): Point[] {
  const saved = [...(task.saved_locations ?? [])].sort((a, b) => a.stop_order - b.stop_order);
  return saved.length ? saved.map((point) => ({
    ...emptyPoint(), location_type: point.location_type, city: point.city ?? "", region: point.region ?? "",
  })) : [emptyPoint()];
}

function coordinates(point: Point): [number, number] | null {
  const lat = Number(point.latitude), lng = Number(point.longitude);
  return point.latitude.trim() && point.longitude.trim() && Number.isFinite(lat) && Number.isFinite(lng) && Math.abs(lat) <= 90 && Math.abs(lng) <= 180 ? [lat, lng] : null;
}

export function buildLocations(points: Point[]): TaskLocationInput[] {
  if (!points.length) throw new Error("حداقل یک موقعیت را مشخص کنید.");
  return points.map((point, index) => {
    const coords = coordinates(point);
    const city = point.city.trim(), region = point.region.trim();
    if (!coords || !city || !region || city.length > 100 || region.length > 120) {
      throw new Error(`برای نقطه ${index + 1}، مختصات معتبر، شهر و منطقه را مشخص کنید.`);
    }
    return { location_type: point.location_type, stop_order: index + 1, city, region, latitude: coords[0], longitude: coords[1] };
  });
}

// Nominatim returns different address keys for different administrative areas.
function addressFields(address: Record<string, string> = {}): Pick<Point, "city" | "region"> {
  return {
    city: address.city || address.town || address.village || address.municipality || address.hamlet || "",
    region: address.neighbourhood || address.suburb || address.quarter || address.city_district || address.borough || address.district || "",
  };
}

const fieldClass = "w-full rounded-xl border border-[var(--vaka-border)] bg-[var(--vaka-surface)] px-3 py-2 text-sm";
const buttonClass = "rounded-xl bg-[var(--vaka-primary)] px-3 py-2 text-sm text-white disabled:opacity-50";

function PointPicker({ point, onChange, busy }: { point: Point; onChange: (patch: Partial<Point>) => void; busy: boolean }) {
  const mapElement = useRef<HTMLDivElement>(null);
  const map = useRef<import("leaflet").Map | null>(null);
  const marker = useRef<import("leaflet").CircleMarker | null>(null);
  const leaflet = useRef<typeof import("leaflet") | null>(null);
  const onChangeRef = useRef(onChange);
  const busyRef = useRef(busy);
  const pointRef = useRef(point);
  const searchRequest = useRef<AbortController | null>(null);
  const [query, setQuery] = useState("");
  const [searching, setSearching] = useState(false);
  const [message, setMessage] = useState("");
  const [mapReady, setMapReady] = useState(false);

  useEffect(() => { onChangeRef.current = onChange; busyRef.current = busy; pointRef.current = point; }, [onChange, busy, point]);

  useEffect(() => {
    let disposed = false;
    async function init() {
      try {
        const L = await import("leaflet");
        if (disposed || !mapElement.current) return;
        leaflet.current = L;
        const selected = coordinates(pointRef.current);
        const instance = L.map(mapElement.current).setView(selected ?? [35.7002, 51.337], selected ? 15 : 12);
        map.current = instance;
        L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
          maxZoom: 19, attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
        }).addTo(instance);
        instance.on("click", async (event: import("leaflet").LeafletMouseEvent) => {
          if (busyRef.current) return;
          searchRequest.current?.abort();
          const controller = new AbortController();
          searchRequest.current = controller;
          const latitude = event.latlng.lat.toFixed(6);
          const longitude = L.Util.wrapNum(event.latlng.lng, [-180, 180], true).toFixed(6);
          // Clear the previous address immediately, so it cannot be saved for the new point.
          onChangeRef.current({ latitude, longitude, city: "", region: "" });
          setSearching(true);
          setMessage("در حال دریافت شهر و محله...");
          try {
            const response = await fetch(
              `https://nominatim.openstreetmap.org/reverse?format=json&addressdetails=1&accept-language=fa&lat=${latitude}&lon=${longitude}`,
              { signal: controller.signal },
            );
            if (!response.ok) throw new Error("Reverse geocoding failed");
            const result = await response.json() as { address?: Record<string, string>; display_name?: string; error?: string };
            if (controller.signal.aborted || disposed || searchRequest.current !== controller || busyRef.current) return;
            if (result.error || !result.address) throw new Error("Address not found");
            const fields = addressFields(result.address);
            onChangeRef.current(fields);
            setMessage(fields.city && fields.region
              ? "شهر و محله به‌روز شدند."
              : "بخشی از نشانی پیدا نشد؛ فیلد خالی را دستی تکمیل کنید.");
          } catch {
            if (!controller.signal.aborted && !disposed) setMessage("شهر و محله پیدا نشد؛ آن‌ها را دستی وارد کنید.");
          } finally {
            if (searchRequest.current === controller) {
              searchRequest.current = null;
              setSearching(false);
            }
          }
        });
        instance.invalidateSize();
        setMapReady(true);
      } catch {
        if (!disposed) setMessage("نقشه در دسترس نیست؛ می‌توانید مختصات را دستی وارد کنید.");
      }
    }
    void init();
    return () => {
      disposed = true;
      searchRequest.current?.abort();
      searchRequest.current = null;
      map.current?.remove();
      map.current = null; marker.current = null; leaflet.current = null;
    };
  }, []);

  useEffect(() => {
    const L = leaflet.current, instance = map.current;
    if (!mapReady || !L || !instance) return;
    const coords = coordinates(point);
    if (!coords) { marker.current?.remove(); marker.current = null; return; }
    if (marker.current) marker.current.setLatLng(coords);
    else marker.current = L.circleMarker(coords, { radius: 8, color: "#fff", weight: 3, fillColor: "#157f76", fillOpacity: 1 }).addTo(instance);
    if (!instance.getBounds().contains(coords)) instance.setView(coords, 15);
  }, [mapReady, point]);

  async function search() {
    if (busy || searching || !query.trim()) return;
    const controller = new AbortController();
    searchRequest.current?.abort();
    searchRequest.current = controller;
    setSearching(true); setMessage("");
    try {
      // Same explicit address search service used by the task creation map.
      const response = await fetch(`https://nominatim.openstreetmap.org/search?format=json&limit=1&addressdetails=1&accept-language=fa&q=${encodeURIComponent(query.trim())}`, { signal: controller.signal });
      if (!response.ok) throw new Error("Search failed");
      const results = await response.json() as { lat: string; lon: string; display_name: string; address?: Record<string, string> }[];
      if (controller.signal.aborted || busyRef.current) return;
      const result = results[0];
      if (!result) { setMessage("آدرس پیدا نشد؛ نقطه را روی نقشه انتخاب کنید."); return; }
      const next = { ...pointRef.current, latitude: result.lat, longitude: result.lon };
      const coords = coordinates(next);
      if (!coords) throw new Error("Invalid coordinates");
      const fields = addressFields(result.address);
      onChangeRef.current({ latitude: coords[0].toFixed(6), longitude: coords[1].toFixed(6), ...fields });
      map.current?.setView(coords, 15);
      setMessage(fields.city && fields.region
        ? `${result.display_name} — شهر و محله به‌روز شدند.`
        : `${result.display_name} — فیلد خالی شهر یا محله را دستی تکمیل کنید.`);
    } catch {
      if (!controller.signal.aborted) setMessage("جست‌وجو ناموفق بود؛ نقطه را روی نقشه انتخاب کنید.");
    } finally {
      if (searchRequest.current === controller) { searchRequest.current = null; setSearching(false); }
    }
  }

  return (
    <div className="grid gap-3">
      <div className="flex gap-2">
        <input aria-label="جست‌وجوی آدرس" className={fieldClass} value={query} placeholder="نام خیابان یا نشانی" onChange={(event) => setQuery(event.target.value)} onKeyDown={(event) => { if (event.key === "Enter") { event.preventDefault(); void search(); } }} />
        <button type="button" className={buttonClass} onClick={() => void search()} disabled={busy || searching || !query.trim()}>{searching ? "جست‌وجو..." : "جست‌وجو"}</button>
      </div>
      <div ref={mapElement} className="relative z-0 h-56 w-full rounded-xl border border-[var(--vaka-border)]" aria-label="نقشه انتخاب مکان" />
      <p className="text-xs text-[var(--vaka-text-muted)]" role="status">{message || "روی نقشه کلیک کنید یا مختصات را دستی وارد کنید."}</p>
      <div className="grid gap-3 sm:grid-cols-2">
        <label className="grid gap-1 text-sm">شهر<input className={fieldClass} maxLength={100} disabled={searching} value={point.city} onChange={(event) => onChange({ city: event.target.value })} /></label>
        <label className="grid gap-1 text-sm">منطقه / محله<input className={fieldClass} maxLength={120} disabled={searching} value={point.region} onChange={(event) => onChange({ region: event.target.value })} /></label>
        <label className="grid gap-1 text-sm">عرض جغرافیایی<input className={fieldClass} dir="ltr" inputMode="decimal" value={point.latitude} onChange={(event) => { searchRequest.current?.abort(); searchRequest.current = null; setSearching(false); onChange({ latitude: event.target.value, city: "", region: "" }); setMessage("پس از تغییر دستی مختصات، شهر و محله را وارد کنید یا نقطه را روی نقشه انتخاب کنید."); }} /></label>
        <label className="grid gap-1 text-sm">طول جغرافیایی<input className={fieldClass} dir="ltr" inputMode="decimal" value={point.longitude} onChange={(event) => { searchRequest.current?.abort(); searchRequest.current = null; setSearching(false); onChange({ longitude: event.target.value, city: "", region: "" }); setMessage("پس از تغییر دستی مختصات، شهر و محله را وارد کنید یا نقطه را روی نقشه انتخاب کنید."); }} /></label>
      </div>
    </div>
  );
}

export default function TaskLocationEditor({ task, enabled, onEnabledChange, points, onChange, busy }: {
  task: EmployerTaskApi; enabled: boolean; onEnabledChange: (enabled: boolean) => void; points: Point[]; onChange: Dispatch<SetStateAction<Point[]>>; busy: boolean;
}) {
  const saved = [...(task.saved_locations ?? [])].sort((a, b) => a.stop_order - b.stop_order);
  function updatePoint(index: number, patch: Partial<Point>) {
    onChange((previous) => previous.map((point, i) => i === index ? { ...point, ...patch } : point));
  }
  function selectMode(count: number) {
    onChange((previous) => Array.from({ length: count }, (_, i) => ({
      ...(previous[i] ?? emptyPoint()),
      location_type: count === saved.length ? saved[i].location_type : "SERVICE",
    })));
  }
  return (
    <section className="grid gap-3 rounded-2xl border border-[var(--vaka-border-soft)] p-4">
      <h3 className="font-bold">آدرس و محدوده مکانی کار</h3>
      {saved.length ? <div className="grid gap-1 text-sm">{saved.map((point) => <p key={point.task_location_id}>نقطه {point.stop_order}: {[point.city, point.region].filter(Boolean).join("، ") || "مکان ثبت‌شده"}</p>)}</div> : <p className="text-sm">مکانی برای این کار ثبت نشده است.</p>}
      <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={enabled} onChange={(event) => onEnabledChange(event.target.checked)} /> تغییر مکان کار</label>
      {enabled ? <>
        <p className="text-xs leading-6 text-[var(--vaka-text-muted)]">{points.length === 1 ? "برای تغییر محل انجام کار، موقعیت جدید را روی نقشه انتخاب کنید." : points.length === 2 ? "لطفاً موقعیت مبدأ و مقصد را روی نقشه مشخص کنید." : "لطفاً موقعیت همه نقاط را روی نقشه مشخص کنید."}</p>
        <label className="grid gap-1 text-sm">نوع مکان<select className={fieldClass} value={points.length} onChange={(event) => selectMode(Number(event.target.value))}>
          <option value={1}>محل ثابت</option><option value={2}>مبدأ و مقصد</option>{saved.length > 2 && <option value={saved.length}>همه نقاط ثبت‌شده ({saved.length})</option>}
        </select></label>
        {points.map((point, index) => <section key={index} className="grid gap-3 rounded-xl border border-[var(--vaka-border)] p-3">
          <h4 className="text-sm font-bold">{points.length === 1 ? "محل انجام کار" : points.length === 2 ? (index === 0 ? "مبدأ" : "مقصد") : `نقطه ${index + 1}`}</h4>
          <PointPicker point={point} busy={busy} onChange={(patch) => updatePoint(index, patch)} />
        </section>)}
      </> : <p className="text-xs text-[var(--vaka-text-muted)]">اگر این گزینه را فعال نکنید، مکان‌های قبلی بدون تغییر حفظ می‌شوند.</p>}
    </section>
  );
}
