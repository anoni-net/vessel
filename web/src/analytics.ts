import { ApiError } from "./api.ts";
import { passkeyErrorCode } from "./passkey.ts";
import { PUBLIC_PAGES } from "./seo.ts";
import { IS_ONION } from "./site.ts";

// Statistics go to the community's self-hosted Umami (aa.anoni.net, website anoni-net/vessel). The
// Umami script is not loaded; this posts straight to /api/send, and the CSP allows only that URL.
//
// Two kinds are sent. Page views, only for the paths in PUBLIC. Events for each step of redeeming,
// signing in and creating a device, with their results, so problems along that path show up, and
// one when the connection check finds a network that does not let UDP out (see EVENTS). An
// event may carry only the fields and values in EVENTS, or nothing is sent. The database keeps each
// account's creation date and Umami adds a country to every event, so events never carry what the
// database also has: no account number, device name, region, DNS filter or key. The platform the
// visitor picked is the one detail they carry that the database does not.
//
// Each request carries the path without query or hash, the language and the screen rounded to
// hundreds; the first page view also carries the referring site's host and the source tags of the
// link the visitor arrived by (utm_source, utm_medium and utm_campaign, see landingTags), so visits
// from the newsletter, search and AI answers can be told apart. Nothing is sent off
// vessel.anoni.net (local preview, tests and the onion site), when the browser sends Do Not Track or Global Privacy
// Control, or after the visitor turns it off in the footer (kept in this browser's localStorage).
// Failures are dropped.

// the onion build sends nothing, and does not carry the address either
export const ANALYTICS_ENDPOINT = IS_ONION ? "" : "https://aa.anoni.net/api/send";
const WEBSITE = "42ebaa59-2ce5-441a-a4e9-54960b23d784";
const HOST = "vessel.anoni.net";
const OPT_OUT = "vessel-analytics-off";

// the pages search engines may list (seo.ts), so a visit that lands on any of them is counted
export const PUBLIC: ReadonlySet<string> = new Set(PUBLIC_PAGES);

// Source tags kept from the address the visitor arrived at. utm_content is left out: nothing here reads it, and it
// is the one most easily made unique to a person. A value must be a short plain token, or the tag is dropped.
const UTM = ["utm_source", "utm_medium", "utm_campaign"];
const UTM_VALUE = /^[A-Za-z0-9._-]{1,64}$/;

const PLATFORMS = ["android", "apple", "windows"];
// error codes the pages already translate; anything else is "other"
const RESULTS = [
  "ok", "invalid_invite", "full", "redeem_paused", "too_many_attempts", "invalid_number", "signed_out", "network",
  "missing_header", "unknown", "device_limit", "region_closed", "region_full", "invalid_name", "invalid_key", "key_in_use",
  "quota_exceeded", "device_rate", "node_failed", "not_found", "config_gone", "timeout", "invalid_passkey", "passkey_expired",
  "passkey_cancelled", "passkey_unsupported", "other",
];

export const EVENTS: Record<string, Record<string, readonly string[]>> = {
  redeem: { result: RESULTS },
  "number-continue": {},
  login: { result: RESULTS, method: ["number", "passkey"] },
  "device-step": { step: ["install", "region", "name", "filter", "config"], platform: PLATFORMS },
  "device-create": { result: RESULTS, platform: PLATFORMS },
  "device-config": { how: ["download", "qr", "text", "done"] },
  // The connection check, off Vessel, got no answer over UDP (pages/check.tsx): the networks Vessel cannot be reached
  // from, which the nodes never see. It carries nothing, and a check that passed or could not tell sends nothing:
  // the count is of blocked networks met, to decide whether a way in over TCP is worth building (toomore/anoni-net-ws#437).
  "check-udp-blocked": {},
  // A request for group accounts was sent (pages/group-apply.tsx). It carries nothing: what the group wrote goes
  // to the form server only, and the count tells how many asked (toomore/anoni-net-ws#488).
  "group-apply": {},
};

/** The data back when it has exactly the listed fields with listed values, otherwise null. */
export function scrub(name: string, data: Record<string, string>): Record<string, string> | null {
  // own names only: "constructor" is on every object
  const spec = Object.hasOwn(EVENTS, name) ? EVENTS[name] : undefined;
  if (!spec) return null;
  const keys = Object.keys(spec);
  if (Object.keys(data).length !== keys.length) return null;
  for (const key of keys) {
    if (!Object.hasOwn(data, key) || !spec[key]!.includes(data[key]!)) return null;
  }
  return { ...data };
}

export function resultOf(x: unknown): string {
  const code = x instanceof ApiError ? x.code : passkeyErrorCode(x) ?? "unknown";
  return RESULTS.includes(code) ? code : "other";
}

export function coarseScreen(width: number, height: number): string {
  const floor = (n: number) => Math.max(100, Math.floor(n / 100) * 100);
  return `${floor(width)}x${floor(height)}`;
}

export function referrerHost(referrer: string, self: string): string {
  try {
    const url = new URL(referrer);
    return url.host === self ? "" : `${url.protocol}//${url.host}`;
  } catch {
    return "";
  }
}

export function browserDeclines(): boolean {
  const nav = navigator as Navigator & { globalPrivacyControl?: boolean };
  return nav.doNotTrack === "1" || nav.globalPrivacyControl === true;
}

/** The query with only the source tags, in UTM's order, or "" when there are none. */
export function landingTags(search: string): string {
  let q: URLSearchParams;
  try {
    q = new URLSearchParams(search);
  } catch {
    return "";
  }
  const kept = UTM.filter((k) => q.getAll(k).length === 1 && UTM_VALUE.test(q.get(k)!)).map((k) => `${k}=${q.get(k)}`);
  return kept.length ? "?" + kept.join("&") : "";
}

// read once at load: the first page counted may come after a page that is not, by when the address has moved on
const LANDING = typeof location === "undefined" ? "" : landingTags(location.search);

let sessionOff: boolean | null = null;

export function optedOut(): boolean {
  if (sessionOff !== null) return sessionOff;
  try {
    return localStorage.getItem(OPT_OUT) === "1";
  } catch {
    return false;
  }
}

export function setOptedOut(off: boolean) {
  sessionOff = off;
  try {
    if (off) localStorage.setItem(OPT_OUT, "1");
    else localStorage.removeItem(OPT_OUT);
  } catch {
    // storage blocked (private windows): the choice still holds for this page
  }
}

let firstView = true;

function enabled(): boolean {
  return !IS_ONION && location.hostname === HOST && !browserDeclines() && !optedOut();
}

function send(extra: { name?: string; data?: Record<string, string> }) {
  const payload = {
    website: WEBSITE,
    hostname: HOST,
    language: navigator.language,
    screen: coarseScreen(screen.width, screen.height),
    // only the first page view says where the visitor came from, and which link brought them
    url: location.pathname + (firstView && !extra.name ? LANDING : ""),
    referrer: firstView && !extra.name ? referrerHost(document.referrer, location.host) : "",
    ...extra,
  };
  if (!extra.name) firstView = false;
  fetch(ANALYTICS_ENDPOINT, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ type: "event", payload }),
    keepalive: true,
    credentials: "omit",
    referrerPolicy: "no-referrer",
  }).catch(() => {});
}

/** `path` is the page without its locale prefix; the full pathname is what gets sent. */
export function trackView(path: string) {
  if (enabled() && PUBLIC.has(path)) send({});
}

export function track(name: string, data: Record<string, string> = {}) {
  const clean = scrub(name, data);
  if (enabled() && clean) send(Object.keys(clean).length ? { name, data: clean } : { name });
}
