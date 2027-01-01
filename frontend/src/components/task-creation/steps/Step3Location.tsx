"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import type { FormEvent, ReactNode } from "react";
import type { TaskFormData } from "../types";
import "leaflet/dist/leaflet.css";

type Field = Exclude<keyof TaskFormData, "requiredSkills">;

type Props = {
  data: TaskFormData;
  onChange: (field: Field, value: string) => void;
};

type SearchResult = {
  lat: string;
  lon: string;
  display_name: string;
  address?: Record<string, string>;
};

type LeafletModule = typeof import("leaflet");
type RoutePoint = "origin" | "destination";

const DEFAULT_CENTER: [number, number] = [35.7002, 51.337];

const radiusOptions = [
  { value: "500", label: "۵۰۰ متر" },
  { value: "1000", label: "۱ کیلومتر" },
  { value: "2000", label: "۲ کیلومتر" },
  { value: "5000", label: "۵ کیلومتر" },
  { value: "10000", label: "۱۰ کیلومتر" },
];

const PERSIAN_DIGITS = "۰۱۲۳۴۵۶۷۸۹";
const ARABIC_DIGITS = "٠١٢٣٤٥٦٧٨٩";

function toPersianDigits(value: string | number): string {
  return String(value)
    .replace(/\d/g, (digit) => PERSIAN_DIGITS[Number(digit)])
    .replace(/[٠-٩]/g, (digit) => PERSIAN_DIGITS[ARABIC_DIGITS.indexOf(digit)]);
}

function toEnglishDigits(value: string): string {
  return value
    .replace(/[۰-۹]/g, (digit) => String(PERSIAN_DIGITS.indexOf(digit)))
    .replace(/[٠-٩]/g, (digit) => String(ARABIC_DIGITS.indexOf(digit)));
}

function isValidCoordinates(lat: string, lng: string) {
  const latNumber = Number(lat);
  const lngNumber = Number(lng);

  return (
    lat !== "" &&
    lng !== "" &&
    Number.isFinite(latNumber) &&
    Number.isFinite(lngNumber)
  );
}

function buildMarkerHtml(color: string) {
  return `
    <span style="
      display:block;
      width:18px;
      height:18px;
      border-radius:9999px;
      background:${color};
      border:4px solid var(--vaka-surface);
      box-shadow: 0 3px 12px
      color-mix(in srgb, var(--vaka-text) 18%, transparent);
    "></span>
  `;
}

function LocationIcon({
  name,
}: {
  name:
    | "pin"
    | "search"
    | "target"
    | "lock"
    | "check"
    | "map"
    | "home"
    | "route"
    | "flag"
    | "building";
}) {
  const icons: Record<
    | "pin"
    | "search"
    | "target"
    | "lock"
    | "check"
    | "map"
    | "home"
    | "route"
    | "flag"
    | "building",
    ReactNode
  > = {
    pin: (
      <>
        <path d="M20 10c0 5-8 11-8 11S4 15 4 10a8 8 0 1 1 16 0Z" />
        <circle cx="12" cy="10" r="2.5" />
      </>
    ),
    search: (
      <>
        <circle cx="11" cy="11" r="7" />
        <path d="m16 16 5 5" />
      </>
    ),
    target: (
      <>
        <circle cx="12" cy="12" r="8" />
        <circle cx="12" cy="12" r="3" />
        <path d="M12 2v3M12 19v3M2 12h3M19 12h3" />
      </>
    ),
    lock: (
      <>
        <rect x="5" y="10" width="14" height="11" rx="2" />
        <path d="M8 10V7a4 4 0 0 1 8 0v3" />
      </>
    ),
    check: <path d="m5 12 4 4L19 6" />,
    map: (
      <>
        <path d="M9 18 3 20V6l6-2 6 2 6-2v14l-6 2-6-2Z" />
        <path d="M9 4v14M15 6v14" />
      </>
    ),
    home: (
      <>
        <path d="m3 11 9-7 9 7" />
        <path d="M5 10.5V20h14v-9.5" />
      </>
    ),
    route: (
      <>
        <circle cx="6" cy="18" r="2" />
        <circle cx="18" cy="6" r="2" />
        <path d="M8 18h4a4 4 0 0 0 4-4V8" />
      </>
    ),
    flag: (
      <>
        <path d="M5 21V5" />
        <path d="M5 5c5-3 7 3 12 0v8c-5 3-7-3-12 0" />
      </>
    ),
    building: (
      <>
        <path d="M4 20V8l8-4 8 4v12" />
        <path d="M9 20v-4h6v4" />
        <path d="M8 10h.01M12 10h.01M16 10h.01M8 13h.01M12 13h.01M16 13h.01" />
      </>
    ),
  };

  return (
    <svg
      width="18"
      height="18"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      {icons[name]}
    </svg>
  );
}

export default function Step3Location({ data, onChange }: Props) {
  const mapElement = useRef<HTMLDivElement | null>(null);

  // مرجع بخش نقشه برای اسکرول دکمه Map Picker
  const mapSectionRef = useRef<HTMLElement | null>(null);

  const mapInstance = useRef<import("leaflet").Map | null>(null);
  const leafletRef = useRef<LeafletModule | null>(null);

  const fixedMarkerRef = useRef<import("leaflet").Marker | null>(null);
  const originMarkerRef = useRef<import("leaflet").Marker | null>(null);
  const destinationMarkerRef = useRef<import("leaflet").Marker | null>(null);
  const radiusCircleRef = useRef<import("leaflet").Circle | null>(null);
  const routeLineRef = useRef<import("leaflet").Polyline | null>(null);

  const dataRef = useRef(data);
  const onChangeRef = useRef(onChange);
  const geocoding = useRef(new Map<string, AbortController>());
  const activeRoutePointRef = useRef<RoutePoint>("origin");

  useEffect(() => {
    const requests = geocoding.current;
    return () => { requests.forEach(request => request.abort()); requests.clear(); };
  }, []);

  const [query, setQuery] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [mapLoaded, setMapLoaded] = useState(false);
  const [showSearch, setShowSearch] = useState(false);
  const [activeRoutePoint, setActiveRoutePoint] =
    useState<RoutePoint>("origin");

  useEffect(() => {
    dataRef.current = data;
    activeRoutePointRef.current = activeRoutePoint;
  }, [data, activeRoutePoint]);

  useEffect(() => {
    onChangeRef.current = onChange;
  }, [onChange]);

  const locationMode = data.locationMode || "fixed";
  const isRouteMode = locationMode === "route";

  const fixedSelected = isValidCoordinates(
    data.locationLatitude,
    data.locationLongitude,
  );

  const originSelected = isValidCoordinates(
    data.originLatitude,
    data.originLongitude,
  );

  const destinationSelected = isValidCoordinates(
    data.destinationLatitude,
    data.destinationLongitude,
  );

  const makeDivIcon = useCallback(
    (type: "fixed" | "origin" | "destination") => {
      const L = leafletRef.current;
      if (!L) return null;

      const colorMap = {
        fixed: "var(--vaka-primary)",
        origin: "var(--vaka-primary)",
        destination: "var(--vaka-warning)",
      };

      return L.divIcon({
        className: "vaka-custom-marker",
        html: buildMarkerHtml(colorMap[type]),
        iconSize: [18, 18],
        iconAnchor: [9, 9],
      });
    },
    [],
  );

  const setPoint = useCallback(async (
    prefix: "location" | RoutePoint, lat: number, longitude: number, result?: SearchResult,
  ) => {
    const lng = leafletRef.current?.Util.wrapNum(longitude, [-180, 180], true) ?? longitude;
    geocoding.current.get(prefix)?.abort();
    const request = new AbortController();
    geocoding.current.set(prefix, request);
    const change = onChangeRef.current;
    change(`${prefix}Latitude`, lat.toFixed(6));
    change(`${prefix}Longitude`, lng.toFixed(6));
    change(`${prefix}City`, "");
    change(`${prefix}Region`, "");
    change(`${prefix}Address`, result?.display_name ?? `${lat.toFixed(5)} ، ${lng.toFixed(5)}`);
    setMessage("در حال دریافت شهر و منطقه…");

    try {
      if (!result) {
        const response = await fetch(
          `https://nominatim.openstreetmap.org/reverse?format=json&addressdetails=1&lat=${lat}&lon=${lng}&accept-language=fa`,
          { signal: request.signal },
        );
        if (!response.ok) throw new Error("Reverse geocoding failed");
        result = await response.json() as SearchResult;
      }
      if (request.signal.aborted) return;
      const address = result.address ?? {};
      const city = address.city || address.town || address.village || address.municipality || address.hamlet || "";
      const region = address.neighbourhood || address.suburb || address.quarter || address.city_district || address.borough || address.district || "";
      change(`${prefix}City`, city);
      change(`${prefix}Region`, region);
      if (result.display_name) change(`${prefix}Address`, result.display_name);
      setMessage(city && region ? "نقطه انتخاب شد." : "شهر و منطقهٔ این نقطه را تکمیل کنید.");
    } catch {
      if (!request.signal.aborted) setMessage("شهر و منطقه پیدا نشد. آن‌ها را دستی وارد کنید.");
    } finally {
      if (geocoding.current.get(prefix) === request) geocoding.current.delete(prefix);
    }
  }, []);

  const setFixedLocation = useCallback((lat: number, lng: number) => setPoint("location", lat, lng), [setPoint]);
  const setRouteLocation = useCallback((point: RoutePoint, lat: number, lng: number) => setPoint(point, lat, lng), [setPoint]);

  const applySelectedLocation = useCallback(async (
    lat: number, lng: number, result?: SearchResult,
    target: "location" | RoutePoint = dataRef.current.locationMode === "route" ? activeRoutePointRef.current : "location",
  ) => {
    const longitude = leafletRef.current?.Util.wrapNum(lng, [-180, 180], true) ?? lng;
    mapInstance.current?.flyTo([lat, longitude], 15, { duration: 0.8 });
    await setPoint(target, lat, longitude, result);
  }, [setPoint]);

  // انتقال نرم به نقشه و تنظیم مجدد ابعاد Leaflet
  const scrollToMap = useCallback(() => {
    mapSectionRef.current?.scrollIntoView({
      behavior: "smooth",
      block: "start",
    });

    window.setTimeout(() => {
      mapInstance.current?.invalidateSize();
    }, 400);
  }, []);

  useEffect(() => {
    let disposed = false;
    let resizeObserver: ResizeObserver | undefined;

    async function initializeMap() {
      if (!mapElement.current || mapInstance.current) return;

      const L = await import("leaflet");
      if (disposed || !mapElement.current) return;

      leafletRef.current = L;

      const data = dataRef.current;
      let center: [number, number] = DEFAULT_CENTER;
      let zoom = 12;

      if (isValidCoordinates(data.locationLatitude, data.locationLongitude)) {
        center = [
          Number(data.locationLatitude),
          Number(data.locationLongitude),
        ];
        zoom = 15;
      } else if (
        isValidCoordinates(data.originLatitude, data.originLongitude)
      ) {
        center = [Number(data.originLatitude), Number(data.originLongitude)];
        zoom = 14;
      }

      const map = L.map(mapElement.current, {
        zoomControl: false,
      }).setView(center, zoom);

      mapInstance.current = map;

      L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
        maxZoom: 19,
        attribution:
          '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
      }).addTo(map);

      L.control.zoom({ position: "bottomleft" }).addTo(map);

      map.on("click", (event: import("leaflet").LeafletMouseEvent) => {
        void applySelectedLocation(event.latlng.lat, event.latlng.lng);
      });

      setMapLoaded(true);

      resizeObserver = new ResizeObserver(() => map.invalidateSize({ pan: false }));
      resizeObserver.observe(mapElement.current);
    }

    void initializeMap();

    return () => {
      disposed = true;
      resizeObserver?.disconnect();

      mapInstance.current?.remove();
      mapInstance.current = null;
      leafletRef.current = null;

      fixedMarkerRef.current = null;
      originMarkerRef.current = null;
      destinationMarkerRef.current = null;
      radiusCircleRef.current = null;
      routeLineRef.current = null;
    };
  }, [applySelectedLocation]);

  useEffect(() => {
    const L = leafletRef.current;
    const map = mapInstance.current;

    if (!L || !map || !mapLoaded) return;

    const fixedIcon = makeDivIcon("fixed");
    const originIcon = makeDivIcon("origin");
    const destinationIcon = makeDivIcon("destination");

    if (!isRouteMode) {
      if (originMarkerRef.current) {
        originMarkerRef.current.remove();
        originMarkerRef.current = null;
      }

      if (destinationMarkerRef.current) {
        destinationMarkerRef.current.remove();
        destinationMarkerRef.current = null;
      }

      if (routeLineRef.current) {
        routeLineRef.current.remove();
        routeLineRef.current = null;
      }

      if (fixedSelected && fixedIcon) {
        const position: [number, number] = [
          Number(data.locationLatitude),
          Number(data.locationLongitude),
        ];

        if (fixedMarkerRef.current) {
          fixedMarkerRef.current.setLatLng(position);
        } else {
          const marker = L.marker(position, {
            draggable: true,
            icon: fixedIcon,
          }).addTo(map);

          marker.on("dragend", () => {
            const point = marker.getLatLng();
            void setFixedLocation(point.lat, point.lng);
          });

          fixedMarkerRef.current = marker;
        }

        const radius = Number(data.locationRadiusMeters || "2000");

        if (radiusCircleRef.current) {
          radiusCircleRef.current.setLatLng(position).setRadius(radius);
        } else {
          radiusCircleRef.current = L.circle(position, {
            radius,
            color: "var(--vaka-primary)",
            fillColor: "var(--vaka-primary-soft)",
            fillOpacity: 0.1,
            weight: 2,
          }).addTo(map);
        }
      } else {
        if (fixedMarkerRef.current) {
          fixedMarkerRef.current.remove();
          fixedMarkerRef.current = null;
        }

        if (radiusCircleRef.current) {
          radiusCircleRef.current.remove();
          radiusCircleRef.current = null;
        }
      }

      return;
    }

    if (fixedMarkerRef.current) {
      fixedMarkerRef.current.remove();
      fixedMarkerRef.current = null;
    }

    if (radiusCircleRef.current) {
      radiusCircleRef.current.remove();
      radiusCircleRef.current = null;
    }

    if (originSelected && originIcon) {
      const originPosition: [number, number] = [
        Number(data.originLatitude),
        Number(data.originLongitude),
      ];

      if (originMarkerRef.current) {
        originMarkerRef.current.setLatLng(originPosition);
      } else {
        const marker = L.marker(originPosition, {
          draggable: true,
          icon: originIcon,
        }).addTo(map);

        marker.on("dragend", () => {
          const point = marker.getLatLng();
          void setRouteLocation("origin", point.lat, point.lng);
        });

        originMarkerRef.current = marker;
      }
    } else if (originMarkerRef.current) {
      originMarkerRef.current.remove();
      originMarkerRef.current = null;
    }

    if (destinationSelected && destinationIcon) {
      const destinationPosition: [number, number] = [
        Number(data.destinationLatitude),
        Number(data.destinationLongitude),
      ];

      if (destinationMarkerRef.current) {
        destinationMarkerRef.current.setLatLng(destinationPosition);
      } else {
        const marker = L.marker(destinationPosition, {
          draggable: true,
          icon: destinationIcon,
        }).addTo(map);

        marker.on("dragend", () => {
          const point = marker.getLatLng();
          void setRouteLocation("destination", point.lat, point.lng);
        });

        destinationMarkerRef.current = marker;
      }
    } else if (destinationMarkerRef.current) {
      destinationMarkerRef.current.remove();
      destinationMarkerRef.current = null;
    }

    if (originSelected && destinationSelected) {
      const linePoints: [number, number][] = [
        [Number(data.originLatitude), Number(data.originLongitude)],
        [Number(data.destinationLatitude), Number(data.destinationLongitude)],
      ];

      if (routeLineRef.current) {
        routeLineRef.current.setLatLngs(linePoints);
      } else {
        routeLineRef.current = L.polyline(linePoints, {
          color: "var(--vaka-primary)",
          weight: 3,
          opacity: 0.7,
          dashArray: "7 6",
        }).addTo(map);
      }
    } else if (routeLineRef.current) {
      routeLineRef.current.remove();
      routeLineRef.current = null;
    }
  }, [
    data.locationLatitude,
    data.locationLongitude,
    data.locationRadiusMeters,
    data.originLatitude,
    data.originLongitude,
    data.destinationLatitude,
    data.destinationLongitude,
    fixedSelected,
    originSelected,
    destinationSelected,
    isRouteMode,
    makeDivIcon,
    mapLoaded,
    setFixedLocation,
    setRouteLocation,
  ]);

  async function searchAddress(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();

    const value = query.trim();

    if (!value) {
      setMessage("ابتدا آدرس یا نام خیابان را وارد کنید.");
      return;
    }

    const target = isRouteMode ? activeRoutePoint : "location";
    setBusy(true);
    setMessage("");

    try {
      const response = await fetch(
        `https://nominatim.openstreetmap.org/search?format=json&addressdetails=1&limit=1&accept-language=fa&q=${encodeURIComponent(value)}`,
      );

      if (!response.ok) {
        throw new Error("search failed");
      }

      const results = (await response.json()) as SearchResult[];

      if (!results.length) {
        setMessage(
          "نتیجه‌ای پیدا نشد. نشانی دقیق‌تری وارد کنید یا مستقیماً روی نقشه انتخاب کنید.",
        );
        return;
      }

      const result = results[0];

      await applySelectedLocation(
        Number(result.lat),
        Number(result.lon),
        result,
        target,
      );
    } catch {
      setMessage(
        "جست‌وجوی نقشه در دسترس نیست. می‌توانید موقعیت را دستی روی نقشه ثبت کنید.",
      );
    } finally {
      setBusy(false);
    }
  }

  function locateMe() {
    if (!navigator.geolocation) {
      setMessage("مرورگر شما مکان‌یابی را پشتیبانی نمی‌کند.");
      return;
    }

    const target = isRouteMode ? activeRoutePoint : "location";
    setBusy(true);

    navigator.geolocation.getCurrentPosition(
      async (position) => {
        await applySelectedLocation(
          position.coords.latitude,
          position.coords.longitude,
          undefined,
          target,
        );
        setBusy(false);
      },
      () => {
        setMessage(
          "دسترسی به موقعیت فعلی ممکن نشد. لطفاً مجوز موقعیت مرورگر را بررسی کنید.",
        );
        setBusy(false);
      },
      {
        enableHighAccuracy: true,
        timeout: 12000,
      },
    );
  }

  const activeTargetTitle = isRouteMode
    ? activeRoutePoint === "origin"
      ? "۱- نقطه مبدا (محل سرویس‌دهی)"
      : "۲- نقطه مقصد (تحویل‌گیرنده)"
    : "محل انجام کار";

  return (
    <div className="space-y-6 text-right" dir="rtl">
      <section className="flex flex-wrap items-center justify-between gap-3 text-xs text-[var(--vaka-text-muted)]">
        <span>۶۰٪ تکمیل شده</span>
        <span>گام ۳: تنظیم مختصات مأموریت</span>
      </section>

      <section>
        <h2 className="text-base font-bold text-[var(--vaka-text)]">
          گام ۳: محدوده مکانی و مسیر خدمت
        </h2>
        <p className="mt-2 text-sm leading-7 text-[var(--vaka-text-secondary)]">
          مشخص کنید این خدمت به صورت سیار و مقصدی یا در یک آدرس ثابت انجام
          می‌شود.
        </p>
      </section>

      {/* ساختار جغرافیایی */}
      <section className="rounded-2xl border border-[var(--vaka-border-soft)] bg-[var(--vaka-primary-pale)] p-4 sm:p-5">
        <h3 className="mb-4 text-sm font-bold text-[var(--vaka-primary)]">
          ساختار جغرافیایی کار را انتخاب کنید:
        </h3>

        <div className="grid gap-3 sm:grid-cols-2">
          <button
            type="button"
            onClick={() => onChange("locationMode", "fixed")}
            className={`rounded-2xl border p-4 text-right transition ${
              locationMode === "fixed"
                ? "border-[var(--vaka-primary)] bg-[var(--vaka-primary-soft)] shadow-sm"
                : "border-[var(--vaka-border-soft)] bg-white hover:border-[var(--vaka-border)]"
            }`}
          >
            <div className="flex items-start justify-between gap-3">
              <div>
                <div className="text-sm font-bold text-[var(--vaka-text)]">
                  انجام در محل ثابت
                </div>
                <div className="mt-1 text-xs leading-6 text-[var(--vaka-text-secondary)]">
                  نشانی منزل، دفتر، تعمیرات ثابت یا نمایندگی
                </div>
              </div>

              <span
                className={`inline-flex size-9 items-center justify-center rounded-xl ${
                  locationMode === "fixed"
                    ? "bg-[var(--vaka-primary)] text-white"
                    : "bg-[var(--vaka-primary-soft)] text-[var(--vaka-text-muted)]"
                }`}
              >
                {locationMode === "fixed" ? (
                  <LocationIcon name="check" />
                ) : (
                  <LocationIcon name="home" />
                )}
              </span>
            </div>
          </button>

          <button
            type="button"
            onClick={() => onChange("locationMode", "route")}
            className={`rounded-2xl border p-4 text-right transition ${
              locationMode === "route"
                ? "border-[var(--vaka-primary)] bg-[var(--vaka-primary-soft)] shadow-sm"
                : "border-[var(--vaka-border-soft)] bg-white hover:border-[var(--vaka-border)]"
            }`}
          >
            <div className="flex items-start justify-between gap-3">
              <div>
                <div className="text-sm font-bold text-[var(--vaka-text)]">
                  دارای مبدا و مقصد
                </div>
                <div className="mt-1 text-xs leading-6 text-[var(--vaka-text-secondary)]">
                  پیک اختصاصی، اسنپ‌باکس، خرید حضوری و تحویل کالا
                </div>
              </div>

              <span
                className={`inline-flex size-9 items-center justify-center rounded-xl ${
                  locationMode === "route"
                    ? "bg-[var(--vaka-primary)] text-white"
                    : "bg-[var(--vaka-primary-soft)] text-[var(--vaka-text-muted)]"
                }`}
              >
                {locationMode === "route" ? (
                  <LocationIcon name="check" />
                ) : (
                  <LocationIcon name="route" />
                )}
              </span>
            </div>
          </button>
        </div>

        <div className="mt-4 flex flex-wrap items-center justify-between gap-2">
          <button
            type="button"
            onClick={() => setShowSearch((prev) => !prev)}
            className="inline-flex items-center gap-2 rounded-full bg-[var(--vaka-primary)] px-4 py-2.5 text-xs font-semibold text-white"
          >
            <LocationIcon name="search" />
            جست‌وجوی نشانی
          </button>

          {/* دکمه فعال انتخاب روی نقشه */}
          <button
            type="button"
            onClick={scrollToMap}
            className="inline-flex items-center gap-2 rounded-full bg-[var(--vaka-primary)] px-4 py-2.5 text-xs font-semibold text-white transition hover:bg-[var(--vaka-primary-hover)]"
          >
            <LocationIcon name="map" />
            انتخاب دقیق روی نقشه (Map Picker)
          </button>
        </div>

        {showSearch && (
          <form onSubmit={searchAddress} className="mt-4 flex flex-wrap gap-2">
            <input
              value={toPersianDigits(query)}
              onChange={(event) =>
                setQuery(toEnglishDigits(event.target.value))
              }
              placeholder="تهران، خیابان سهروردی شمالی، نبش کوچه ..."
              className="min-w-0 flex-1 rounded-xl border border-[var(--vaka-border)] bg-white px-4 py-3 text-sm outline-none focus:border-[var(--vaka-primary)]"
            />

            <button
              type="submit"
              disabled={busy}
              className="rounded-xl bg-[var(--vaka-primary)] px-4 py-3 text-xs font-semibold text-white disabled:opacity-50"
            >
              جست‌وجو
            </button>
          </form>
        )}
      </section>

      {/* پنل نقشه */}
      <section
        ref={mapSectionRef}
        id="task-location-map"
        className="min-w-0 scroll-mt-6 rounded-2xl border border-[var(--vaka-border-soft)] bg-white p-4 sm:p-5"
      >
        {!isRouteMode ? (
          <div className="grid gap-3 text-center sm:grid-cols-3">
            <div className="rounded-xl bg-[var(--vaka-primary-pale)] px-3 py-3">
              <p className="text-[11px] text-[var(--vaka-text-muted)]">
                موقعیت در حال تنظیم:
              </p>
              <p className="mt-1 text-xs font-bold text-[var(--vaka-text)]">
                محل انجام کار
              </p>
            </div>

            <div className="rounded-xl bg-[var(--vaka-primary-pale)] px-3 py-3">
              <p className="text-[11px] text-[var(--vaka-text-muted)]">
                مدل انتخاب فعال
              </p>
              <p className="mt-1 text-xs font-bold text-[var(--vaka-text)]">
                انجام در محل ثابت
              </p>
            </div>

            <div className="rounded-xl bg-[var(--vaka-primary-pale)] px-3 py-3">
              <p className="text-[11px] text-[var(--vaka-text-muted)]">
                شعاع نمایش روی نقشه
              </p>
              <div className="mt-2">
                <select
                  value={data.locationRadiusMeters || "2000"}
                  onChange={(event) =>
                    onChange("locationRadiusMeters", event.target.value)
                  }
                  className="w-full rounded-xl border border-[var(--vaka-border)] bg-white px-3 py-2 text-xs text-[var(--vaka-text)] outline-none"
                >
                  {radiusOptions.map((option) => (
                    <option key={option.value} value={option.value}>
                      {option.label}
                    </option>
                  ))}
                </select>
              </div>
            </div>
          </div>
        ) : (
          <div className="grid gap-3 sm:grid-cols-3">
            <div className="rounded-xl bg-[var(--vaka-primary-pale)] px-3 py-3 text-center">
              <p className="text-[11px] text-[var(--vaka-text-muted)]">
                موقعیت در حال تنظیم:
              </p>
              <p className="mt-1 text-xs font-bold text-[var(--vaka-text)]">
                {activeTargetTitle}
              </p>
            </div>

            <button
              type="button"
              onClick={() => setActiveRoutePoint("origin")}
              className={`rounded-xl border px-3 py-3 text-center transition ${
                activeRoutePoint === "origin"
                  ? "border-[var(--vaka-primary)] bg-[var(--vaka-primary-soft)]"
                  : "border-[var(--vaka-border-soft)] bg-[var(--vaka-primary-pale)]"
              }`}
            >
              <p className="text-[11px] text-[var(--vaka-text-muted)]">
                ۱- نقطه مبدا
              </p>
              <p className="mt-1 text-xs font-bold text-[var(--vaka-text)]">
                محل سرویس‌دهی
              </p>
            </button>

            <button
              type="button"
              onClick={() => setActiveRoutePoint("destination")}
              className={`rounded-xl border px-3 py-3 text-center transition ${
                activeRoutePoint === "destination"
                  ? "border-[var(--vaka-primary)] bg-[var(--vaka-primary-soft)]"
                  : "border-[var(--vaka-border-soft)] bg-[var(--vaka-primary-pale)]"
              }`}
            >
              <p className="text-[11px] text-[var(--vaka-text-muted)]">
                ۲- نقطه مقصد
              </p>
              <p className="mt-1 text-xs font-bold text-[var(--vaka-text)]">
                تحویل‌گیرنده
              </p>
            </button>
          </div>
        )}

        <div className="relative isolate mt-4 min-w-0 overflow-hidden rounded-2xl border border-[var(--vaka-border)] bg-[var(--vaka-primary-pale)]">
          <div
            ref={mapElement}
            className="h-[clamp(15rem,55svh,22.5rem)] w-full"
            aria-label="نقشه تعاملی انتخاب موقعیت"
          />

          {!mapLoaded && (
            <div className="pointer-events-none absolute inset-0 flex items-center justify-center text-sm text-[var(--vaka-text-secondary)]">
              در حال بارگذاری نقشه...
            </div>
          )}
        </div>

        <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
          <button
            type="button"
            onClick={locateMe}
            disabled={busy}
            className="inline-flex items-center gap-2 rounded-full bg-[var(--vaka-primary)] px-4 py-2.5 text-xs font-semibold text-white disabled:opacity-50"
          >
            <LocationIcon name="target" />
            {isRouteMode
              ? activeRoutePoint === "origin"
                ? "تثبیت و ثبت موقعیت مبدا"
                : "تثبیت و ثبت موقعیت مقصد"
              : "تثبیت و ثبت موقعیت"}
          </button>

          <p className="text-xs text-[var(--vaka-text-secondary)]">
            {message ||
              "برای ثبت دقیق‌تر، نقطه مورد نظر را روی نقشه انتخاب یا جابه‌جا کنید."}
          </p>
        </div>
      </section>

      <div className={isRouteMode ? "grid gap-3 sm:grid-cols-2" : "grid gap-3"}>
        {(isRouteMode ? ["origin", "destination"] as const : ["location"] as const).map(prefix => (
          <fieldset key={prefix} className="min-w-0 rounded-xl border border-[var(--vaka-border-soft)] p-3">
            <legend className="px-2 text-sm font-bold">{prefix === "origin" ? "مبدأ" : prefix === "destination" ? "مقصد" : "محل انجام کار"}</legend>
            <div className="grid gap-2">
              {(["City", "Region"] as const).map(part => {
                const field = `${prefix}${part}` as const;
                return <label key={field} className="grid gap-1 text-sm">
                  {part === "City" ? "شهر" : "منطقه یا محله"}
                  <input className="min-w-0 rounded-lg border border-[var(--vaka-border)] px-3 py-2"
                    value={data[field]} maxLength={part === "City" ? 100 : 120}
                    onChange={event => {
                      geocoding.current.get(prefix)?.abort();
                      onChange(field, event.target.value);
                      setMessage("");
                    }}
                  />
                </label>;
              })}
              {data[`${prefix}Address`] && (
                <p className="break-words text-xs leading-6 text-[var(--vaka-text-secondary)]">
                  {toPersianDigits(data[`${prefix}Address`])}
                </p>
              )}
            </div>
          </fieldset>
        ))}
      </div>

    </div>
  );
}
