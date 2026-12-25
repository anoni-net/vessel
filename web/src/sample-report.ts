import type { Report, Span } from "./pages/inspect.tsx";

// Two made-up reports for the sample page (/sample-report/), in the shape the analysis host writes: what someone who
// has not inspected a device yet can look through, and what anyone can be shown. Nothing in them comes from a person's
// report. Of the listed sites the one real name, magsrv.com, is ExoClick's ad network, which the site notes describe from
// public sources; the services reached are ones nearly everyone uses, with made-up amounts; the rest are .example names,
// which cannot be anyone's.

// The week of 1 to 7 November 2026 on Taiwan's clock, the hours stored in UTC as the analysis host stores them
const START = Date.UTC(2026, 9, 31, 16);
const HOUR = 3_600_000;
const at = (day: number, hour: number) => START + (day * 24 + hour) * HOUR;
const hourOf = (ms: number) => new Date(ms).toISOString().slice(0, 13);
const secondsOf = (day: number, hour: number, minute = 0) => Math.floor((at(day, hour) + minute * 60_000) / 1000);

// An hour to a digit from midnight, 0 for no traffic to 5 for the most: the same week as the group page's example.
// Nights are empty but for a sync or two, mornings and evenings are the busy hours, and the VPN is off for some hours.
const WEEK = [
  "210000013322342123344310",
  "100000002433231002234421",
  "100200012322432133245300",
  "000000001232000001233410",
  "210000013423352423344520",
  "321000000012213122123453",
  "310000000001231012234310",
] as const;
const BYTES = [0, 3e5, 4e6, 2.2e7, 6e7, 1.5e8];

type Marks = Map<number, "x" | "!">;

/** Hours that sent more than they received, to the bytes sent: a backup, a video sent, or the stalkerware's uploads. */
type Heavy = Map<number, number>;

function hours(marks: Marks, heavy: Heavy, nights: Set<number>) {
  return WEEK.flatMap((row, day) => [...row].map((level, hour) => {
    const ms = at(day, hour);
    let total = BYTES[Number(level)];
    // the stalkerware's hours: a little traffic at night, when the phone should be asleep
    if (nights.has(ms) && !total) total = 2e6;
    const sent = heavy.get(ms);
    const up = sent ?? Math.round(total * 0.14);
    return { hour: hourOf(ms), up, down: sent ? 9e6 : total - Math.round(total * 0.14), mark: marks.get(ms) ?? null };
  })).filter((h) => h.up + h.down > 0);
}

const LISTS_AT = secondsOf(6, 21);
const CHECKS = (counts: Record<string, number>) =>
  ["spyware", "stalkerware", "malware", "cti", "bypass_dns"].map((id) => ({ id, count: counts[id] ?? 0 }));

// About what the sample week adds up to, for the services' amounts to be shares of it
const TOTAL = 3.4e9;
const reached = <T extends object>(name: string, share: number, count: number, hours: number, more: T) =>
  ({ name, count, up: Math.round(TOTAL * share * 0.06), down: Math.round(TOTAL * share * 0.94), hours, first: secondsOf(0, 7, 12), last: secondsOf(6, 22, 40), ...more });

// What both reports have beside the checks: a few unencrypted pages, a casting app looking for the TV, and one app
// that checks in every half hour
const OBSERVED = {
  plain: 4, old_tls: 0, ads_traffic_share: 0.06,
  odd_ports: 0, local: 3, tcp: { total: 2380, failed: 71 },
  random_nx: 0, carry: 2, dyndns: 0, hoster: 0,
  traffic: {
    kinds: { video: 0.42, social: 0.19, system: 0.13, messaging: 0.06, music: 0.05, ads: 0.04, web: 0.03, shopping: 0.02, hosting: 0.02 },
    // companies whose code many apps have built in; the amounts are made up
    companies: [{ name: "Google", up: 5.2e6 }, { name: "Meta", up: 3.1e6 }, { name: "AppsFlyer", up: 1.4e6 }, { name: "Sentry", up: 6.2e5 }, { name: "Criteo", up: 3.8e5 }],
    others: 1.9e6,
    services: [
      reached("YouTube", 0.42, 860, 38, { kind: "video", domains: ["googlevideo.com", "ytimg.com"] }),
      reached("Instagram", 0.19, 640, 45, { kind: "social", domains: ["cdninstagram.com", "instagram.com"] }),
      reached("Apple", 0.13, 1720, 118, { kind: "system", domains: ["apple.com", "cdn-apple.com"] }),
      reached("LINE", 0.06, 930, 96, { kind: "messaging", domains: ["line-scdn.net", "line-apps.com"] }),
      reached("Spotify", 0.05, 210, 19, { kind: "music", domains: ["scdn.co", "spotify.com"] }),
      reached("Google", 0.03, 1180, 104, { kind: "web", domains: ["google.com", "gstatic.com"] }),
      reached("蝦皮購物", 0.02, 150, 9, { kind: "shopping", domains: ["susercontent.com", "shopee.tw"], en: "Shopee", cn: "虾皮购物" }),
      reached("Amazon 的內容傳遞（CloudFront）", 0.02, 130, 41, { kind: "hosting", domains: ["cloudfront.net"], en: "Amazon content delivery (CloudFront)", cn: "Amazon 的内容传递（CloudFront）" }),
      reached("AppsFlyer", 0.004, 96, 52, { kind: "ads", domains: ["appsflyersdk.com"] }),
      reached("Sentry", 0.002, 74, 40, { kind: "ads", domains: ["sentry.io"] }),
      reached("維基百科", 0.001, 12, 3, { kind: "web", domains: ["wikipedia.org"], en: "Wikipedia", cn: "维基百科" }),
    ],
    sites: [reached("recipes.example", 0.008, 44, 5, {}), reached("shop-images.example", 0.004, 38, 4, {})],
    unnamed: { count: 210, up: 1.2e6, down: 6.4e6 },
  },
};

/**
 * A phone like most: two ad redirects one evening, both on the ad list too, and nothing after. Three hours sent more than
 * they received, as a real week has: the photos backed up while charging on two nights, and a video sent one afternoon.
 */
export function sampleCheck(): Report {
  const evening = [at(2, 21), at(2, 22)];
  const marks: Marks = new Map(evening.map((ms) => [ms, "!"]));
  const heavy: Heavy = new Map([[at(0, 1), 4.8e7], [at(4, 13), 3.1e7], [at(6, 0), 7.2e7]]);
  const report: Report = {
    first: secondsOf(0, 0, 4), last: secondsOf(6, 23, 52),
    hours: hours(marks, heavy, new Set()),
    coverage: { active_hours: 0, total_hours: 168 },
    dns: { total: 18_420, nx_share: 0.031, ads_share: 0.214 },
    lists_at: LISTS_AT,
    checks: CHECKS({ malware: 1, cti: 3 }),
    findings: [
      { severity: "check", kind: "malware", name: "promo-redirect.example", count: 1, first: secondsOf(2, 21, 14), last: secondsOf(2, 21, 14),
        hours: [hourOf(evening[0])], lists: ["ads", "malware"], blocked: 1 },
      { severity: "check", kind: "cti", name: "magsrv.com", count: 3, first: secondsOf(2, 21, 15), last: secondsOf(2, 22, 7),
        hours: evening.map(hourOf), lists: ["ads", "cti"], blocked: 2 },
    ],
    more: {},
    ...OBSERVED,
    timers: { count: 1, minutes: 30 },
  };
  report.coverage!.active_hours = report.hours!.length;
  return report;
}

/** A phone with stalkerware: its server reached every night, at a steady interval, with uploads at night. */
export function sampleThreat(): Report {
  const nights = [0, 1, 2, 3, 4, 5, 6].flatMap((day) => [at(day, 2), at(day, 3)]).filter((_, i) => i % 3 !== 2);
  const heavy: Heavy = new Map([[at(2, 3), 6.4e7], [at(4, 2), 6.4e7]]);
  const marks: Marks = new Map(nights.map((ms) => [ms, "x"]));
  const report: Report = {
    first: secondsOf(0, 0, 4), last: secondsOf(6, 23, 52),
    hours: hours(marks, heavy, new Set(nights)),
    coverage: { active_hours: 0, total_hours: 168 },
    dns: { total: 20_960, nx_share: 0.034, ads_share: 0.198 },
    lists_at: LISTS_AT,
    checks: CHECKS({ stalkerware: 26, cti: 3 }),
    findings: [
      { severity: "threat", kind: "stalkerware", name: "sync-collector.example", count: 26, first: secondsOf(0, 2, 11), last: Math.floor(nights.at(-1)! / 1000) + 2460,
        hours: nights.map(hourOf), lists: ["stalkerware"], blocked: 0 },
      { severity: "check", kind: "cti", name: "magsrv.com", count: 3, first: secondsOf(2, 21, 15), last: secondsOf(2, 22, 7),
        hours: [hourOf(at(2, 21)), hourOf(at(2, 22))], lists: ["ads", "cti"], blocked: 2 },
    ],
    more: {},
    ...OBSERVED,
    timers: { count: 2, minutes: 15 },
  };
  report.coverage!.active_hours = report.hours!.length;
  return report;
}

/** The sample week: seven days, ended. */
export const SAMPLE_SPAN: Span = { start: new Date(START), end: new Date(START + 7 * 24 * HOUR), days: 7 };
