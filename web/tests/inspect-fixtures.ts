import { createCipheriv, hkdfSync, randomBytes } from "node:crypto";
import { x25519 } from "@noble/curves/ed25519.js";
import { Encrypter, identityToRecipient } from "age-encryption";

/** The key the page keeps for a report, and which `seal` seals to. */
export const KEY = "AQIDBAUGBwgJCgsMDQ4PEBESExQVFhcYGRobHB0eHyA=";

/** The same sealing as inspect/analyze.py's `seal`, for reports made up in the tests; a leader's summary has its own info. */
export function seal(report: object, info = "vessel-inspection-report", to = KEY) {
  const secret = randomBytes(32);
  const shared = x25519.getSharedSecret(secret, x25519.getPublicKey(Buffer.from(to, "base64")));
  const key = Buffer.from(hkdfSync("sha256", shared, new Uint8Array(0), info, 32));
  const iv = randomBytes(12);
  const cipher = createCipheriv("aes-256-gcm", key, iv);
  const ct = Buffer.concat([cipher.update(JSON.stringify(report)), cipher.final(), cipher.getAuthTag()]);
  return { epk: Buffer.from(x25519.getPublicKey(secret)).toString("base64"), iv: iv.toString("base64"), ct: ct.toString("base64") };
}

/**
 * A post-quantum key, made by the age command line (1.4.0, `age-keygen -pq`) for the tests only. The page makes these
 * now; reports and summaries sealed to one are age files.
 */
export const PQ_KEY = "AGE-SECRET-KEY-PQ-1MXM7FFYYAA9PJWEE8FNQSGNEDS8N6RDEUV798XYPVLVRJ4ZVMEZSTENT9W";
/** Another one, for what this browser does not hold. */
export const PQ_OTHER_KEY = "AGE-SECRET-KEY-PQ-1QQQSQQGQQYQQZQQPQQQSQQGQQYQQZQQPQQQSQQGQQYQQZQQPQQQS75GJWC";
/** The public half of a post-quantum key: `age1pq1` and 1952 more characters. */
export const PQ_PUBLIC = /^age1pq1[02-9ac-hj-np-z]{1952}$/;
export const pqPublicOf = (key = PQ_KEY) => identityToRecipient(key);

/**
 * The same sealing as inspect/analyze.py's for a post-quantum key: an age file holding the kind and the data, in
 * base64. `kind` is what the page checks, so that a report does not pass for a summary.
 */
export async function sealAge(data: object, kind: "report" | "summary" | "research" = "report", to?: string) {
  const encrypter = new Encrypter();
  encrypter.addRecipient(to ?? (await pqPublicOf()));
  const file = await encrypter.encrypt(JSON.stringify({ kind, data }));
  return { v: 2, age: Buffer.from(file).toString("base64") };
}

/**
 * Sealed to PQ_KEY by the age command line (1.4.0, `age -r age1pq1...`), not by the code under test, so that the page
 * is checked against age itself: a summary, {"verdict": "check", "kinds": [malware], "coverage": 12 / 24}, and an
 * empty report.
 */
export const AGE_CLI_SUMMARY = { v: 2, age: "YWdlLWVuY3J5cHRpb24ub3JnL3YxCi0+IG1sa2VtNzY4eDI1NTE5IEsvQXl0MUZmdXpYcUI1QnV6bDJ3UTNnY3kvMVhwUHpoeGh5dFE2eEVpRjlFaktyT052elNqUHoyVFpjang3aXhYeFJnMHBBWUdIRzdtam5pSS9mcEtEandYV3NiT056NDd4Q1RsRkpyQW1KZllvUzh5ODNOQVNxUnpRNjdvbDNzV0VIdGVrL0RVZjZpT250YVVUcVkxSUVCRDFUeHhjdGZabVYySG11ZkdiUzQzTHJOdDdUVFhxT3JjM0JibHRvSjBFbDhhTFNBbHlMOFU0Zk9MM1JoUWQ4bUdwLzd0MUphS29wQWc4dFIvemdyRkNZU2sxejNYZlJQbEZxU0tZWjdyeGE4VHZCUmsvNWJvdFdlb2NIZlR0VENLcVdWRXhjbTQvTWtMUlJPOUJKazV5c2J4dytuZEI0V3RXUHJZN2RCQUJvd0ZKcnppejNTV0diWkR3YTVrK29RZmYzektkemRzQ2dybDVBREVlNnZqWVdHVTYzN0M0NytxK1BweFN4ckN2YmxRdjFHdzRzV0NYMEJuWE1udGplc1FLaXo1Y2V4cDNoSTFUd2RKNzU2cDZRejhuK0FrS1BXWFBhNnRrTy80dVBoaEJweXNPd1V5aSswcUs4YmRVVUlKN2RteWRtNndGUzJtUVc3ZitLNnM5SHYyaEkwaisxTnNWS1NFMm02S0NmdlN4UXI2RG45a0tmY1k0aFdSS09zV2s1QnZDRXNoZTF6dTJYNzFLV3VYbElueml1V3p3OGxZa0RwL2dNTk90WVhMWXR1N00vMVNLUkZFWGhGRm5BcmVqcmlPbGd3djFZZ3JnV21CRzc4S0hyMFNEOVZHeERJVG5GWDgvTXJPRkpLTVZnVWV1d1JuWjF0MDlhNTZjWHVFeUNuMnN2YWlIZGpNSis5NjkxTGJtSUVlc1k0a0dKNzU2cWo3ekVyTlZ5dHczYzN3dUppUVljNjM0SDdsY3RsSjRQWUxPbWdTRFQ3Z256SjBWekx4cGdKTTJVZHcrUktPUmFRRGRZbkNlSGFzVEF3Y053T0FjM1lZd0JzL2dOTVBOSlhaMUhGZEM4VlRUTldveGpVZEcvbnVFaGEweXEva201OGpVUVI1VHBhVS9VNkpyeXRyWDE4MGEraDdUazUwVmJseWFWVHlIa0t6U3BhdzJvbC9MUUVKZ1B0c0wwaHdFd3NMQ2tRUmdaeGtxR2JBNkFpNVR4Y3JCUmZUTEtXNVlkUWp0SnRtaldpVzU4b1VPTlVjNU9aZFRHNVN3N0M2bVN1TXhXc3NEVndqUFlmMHNjcmx1cVNUTFRmeGE0aXdSRjRBTnZFNzdNbmhQTnk5TEE4NmlmeW1hUzdHd1ZTL1VEd3duYUthck92bWpad1BwMEVVQzdHcFhKY1JOWlBmL0R3Qk8xSmI4TWRrZW92Z09pQjdodTVFVTJ1UDNPVkZBVDBGUmxFM3N4NmthSXZ2bDRiYm5kV1Vya3puK0JCVVNqeGcrWlkrajkwMnRGNzJmeWhBV0d1eEpPOCtweFZIa2sxQ3dHR0pXekxhSk1aenNMOUNnMGFzS2hFY3hOWHkwekFYOStJVUlpaEVyaHRKYmt3NXE5MkhSRWEvcDFNNG9IUXhYMEVIN3oxZ2hOQys4QmpkQUp1UjhvdW1zYTNocnp5b3ZTUG16WTRhbE9UM3N6UjlhZ0k5aXRIc2JHVkxxcmJCNEtmSEd1aStYSmNRK2JDL05CQ2dzRExPdHJBc0VnQ3JtRFZsQ2Frcjk2czIzS29JSnMrbWZveWdkQWFDTUhPUzhFUHFvdksybkI0bThHVlFmdVNxS2p4bkd1TTRuN2E1QkhoaUJMWlRPaVlWejN6dU1uOXJWaUZRRU1pRTh3L2hMdUJFYjk2ZGNJM0Jsd3d0dkpzbGU4RE9LSUxwY2VaczJJVy9kL2F0TWtZV081R0RGb1ZxeTE0a09Rd005ME84Q2g3OWY4ODQwL3EwcEZFNEVleTEydFZiQQpMSkFUdXlxSCtmY2VkcFpTY2pMa3d5K0hJYk41djJWZTdRVzVOb0VyQnVRCi0tLSBtQ2J0Ykh5dTlxcExYVmhKV2hqR0kwNDVITGtCanFrVzJkd0E4V01SWXpzCoVuQFbEjFIW/Y/7djVTkTLYk2djhChO+9tuQ3NreqOh6EIAM4UNswDrozZnKcfBx6ll85EVeoQxP9VzUh6IrXrMe3knhA5Jt/d6mMKN6KYyt5RJYNGDdQkezzicnS6/2qlM0w+T9pqE3VKrL3/Dwek79THqUqO8I4Nqh5kg8h/f75qC7XTKKTOVPBLB+qUsXIbBi8GBtdU7XwLV7EoSbr03ttISxCmmM9BzLuaW" };
export const AGE_CLI_REPORT = { v: 2, age: "YWdlLWVuY3J5cHRpb24ub3JnL3YxCi0+IG1sa2VtNzY4eDI1NTE5IGRzODFSTWVwQWhnbzU2cnZiVWUwNGgrK2FEd2dsbTR4UmdMWU1kUzRVR0I0ZHozaHFmNmVMVHp3bjgzTXRGeDIzV3BQYlZZT25yaHRVdkhTRmdFRnN3YUFabFJ6VjdQWEorcEZjNWt0aFJSV3IzdVVtd3FKcnY1bW1lTkxYTmw1RHZ5bnlQTXpKUU9GenZQR1pHWEo1dFNldnZmQ3lWRklQQmZENjdoN0FST0dCL3hhWkFKSkdsMWRXRHVjNENoREl2aE1Hbkh1VDN6TVZwYStqdWtoUVpPMDRpOUo2SjNSai9nek5TRXk0dnlvb05OenFiVEs5bTZaOGJmak1jcC9zTWxCWkVucjZ0SlV1bVA4aUozc0pKQmlSdUowRlpOb0JCSkl5Uk5odWxKUEl0QVZKMkxVWnYyNGN4YmRFazV2UFNxNkxJY0R4MEhlSEw0bk1xMEJBbldOOFdjVFVTOEQzaytEenIzN3ZDeHJhdkduMFlONFJEMmp1R1FsbXp1WnFpQ3E3OENnc3dPcmpXanVHNHhyVDRBWnBVV2IyWjNZK1l6QzNQUkRWRTY0Uk1FclhzUFFIRXNpNm0rYXBRL2hNL2cxdE8raDVyWUozOHhIWUNWaXRNVjRyTDZWTEFmbllwVzB6aHNrYVR0dFFCa0VxbHhDaEx1bTNMcVhoRE4zbVBWVnBZVVBrbTVkWjBaRmtVRnllUjVkL1NxcW9HaFQ3Y1M5WGpyZUR5RUNpRkNiVEdxUFhMOG0reVV2ODZlMEJ5SnlFZmlsWlZDbGNLRjFwNnN0K1RkOWkxK05DbmdCN09tR3FYSWsrNzYyY3Y5Uzd2T0RoWGgwUkNBMXJVZFU2dU9aYlRCcnJnWDFwcjR5NUNEMm5YUjFNclFTRUV3SGMxQVpmYlRnN0ZrOStGMjhMQXhab1F1cDZpSVdqUTdRWXB6RGE1V0d5MjdpSmNjRW4yZXNhMVljSG5tbisweXZkV25SYmhxSko3UncvWkt1TFFuTVhPMm1yNlcwdjhWczFwbFdORmYyZ1lhbm5WU2hKR3RTdXhpNjhjaFpOU1dPTTJBckUxRDNSaWM5UG9ETWl0RW56RmN6MDd1T3kxY0NISUExczFjTmhPNS8xMlNlQ1VxOTZpSWRtcTMwRXN1RENXdWRsR1gvMzllbTlMWmxtQ0dhWlJSajRDS3lySzAxTWNVRjZQTjYxcGVIQVllTVg3bWZ4VENrQWQ2bC9Ec1kveG5FTUg3N2tPZkdaVys5a1JuckVVemdLai9kREFSL1hoVlk3ZWppK1BKdDJyZXU5R0ZMS3NWQ2JaRlBCVGIxWXBwNXM0N1ZWdU5xZU1NY1o3OTNBRzdiaUxvSURWRldBdzRQUHVzdzZwMGlld3Mwb2w4amdkbXhvVmpWdi9iZWNFNG1kNnU2cGw2cG1KN1lUR3hVKzZVa1dBT0EzbVRqZWthU3ZRNURaQ2NLQ2grTWg0V3dNbGZTVGlaaThOcFJtZGJDZTl6U0ZkRUJtVjlaREJHK2tmbURWOFNYQmF0UE9BMWQxdFBNdktrVVRlSXNid1hQelRmRUtRbXVDYkJQNXBVYWI0cUU2MnZ2eVk0Q293VEZuUml2djErQ20wZW5rWXpxd05CSG9vOEJBRElJdWNTMFJVbU9CVmYxdDJldDBBRGZ3MG5LR2h3Nm9ydm5CS0MxN2VVaHcxTnFPMlpKSncwcytORVoycmJLbU5ZR1FrNXJ5SnYrc2ZDRy9SbUdjUWswSEx6ZWR2czlUb1hNajQ2dkxXZXYyNFFwSm5iYllTVXRkbGxmelRQam5ZMktYUzluVVlrZXZWUU9xSkZzV0QyTnljUjdpZFBIU1I3am5pWlE0SnlzTHZDeU81RCtxY3hjanJFWnhaYkNDbnZ1eXVtaXROcVlCSzFmcEE3a0tIcjF2U1JsZmlZSlNkTk5LNnJXcTdUTGRXMGJ1dnRnKzlsNkNDWFUyWWJDYnYvWE9wMmtCdwpXMkMxaWRpZmVSVXFOb3JsYnJNQWp5TklOcE0xNFpSblJkVTB3a1hvbWRnCi0tLSBvOWtOQUlxNWlaTDErSGpMUHNLdENyU0ljSW83eThnMTFKL3N2bDE3UHM4Cm2AQ4yYcesjaOtDkR1LKZ+P6XkY/qIENPtBlPKH6Vs+j7G2Mx8JiKYTtXyZ9ND/D412Cd31Qbb+lg2ZKzl50lW3iPw/kvhq" };

const site = (kind: string, severity: string, i: number) => ({ severity, kind, name: `s${i}.example`, how: "DNS", count: 500 - i, first: 1762128000 });

/** A report with every part filled in: both kinds of finding, every step of the hours, both marks, names left out. */
export const FULL_REPORT = {
  first: 1762128000, last: 1762300800,
  hours: Array.from({ length: 48 }, (_, i) => {
    const up = 10 ** (3 + (i % 7));
    const day = 9 + Math.floor(i / 24);
    return { hour: `2026-11-${String(day).padStart(2, "0")}T${String(i % 24).padStart(2, "0")}`, up, down: up * 3, mark: i % 24 === 7 ? "x" : i % 24 === 13 ? "!" : null };
  }),
  coverage: { active_hours: 48, total_hours: 48 },
  dns: { total: 12000, nx_share: 0.12, ads_share: 0.3 },
  checks: [{ id: "stalkerware", count: 7 }, { id: "malware", count: 0 }, { id: "cti", count: 500 }, { id: "bypass_dns", count: 9 }],
  findings: [site("stalkerware", "threat", 0), site("stalkerware", "threat", 1), ...Array.from({ length: 4 }, (_, i) => site("cti", "check", i + 2)),
    { severity: "check", kind: "bypass_dns", count: 9 }],
  more: { cti: 4 },
  nx_names: [{ name: "gone.example", count: 12 }],
};

// Reports in the format analyze.py writes since 2026-11-10: each site says the hours it was seen in and when last, and
// there are no names that could not be found. The hours are UTC; the tests that read them run on Taipei's clock.

/** `2026-11-09T18` and so on: `n` hours from `from` (a UTC hour), one apart. */
const hoursFrom = (from: string, n: number) => Array.from({ length: n }, (_, i) => new Date(Date.parse(`${from}:00:00Z`) + i * 3_600_000).toISOString().slice(0, 13));
const epoch = (hour: string, minutes = 0) => Date.parse(`${hour}:00:00Z`) / 1000 + minutes * 60;
const traffic = (hours: string[], marks: Record<string, "x" | "!"> = {}, heavy: string[] = []) =>
  hours.map((hour, i) => {
    const down = Math.round(2e6 * (1 + ((i * 7) % 11)) ** 1.6);
    return { hour, up: heavy.includes(hour) ? 35e6 : Math.round(down / 6), down: heavy.includes(hour) ? 8e6 : down, mark: marks[hour] ?? null };
  });
const hit = (kind: string, severity: string, name: string, count: number, hours: string[], minutes = 13) =>
  ({ severity, kind, name, how: "DNS", count, hours, last: epoch(hours.at(-1)!, minutes) });

/**
 * Like the maintainer's own first day: everything on the lists seen within a quarter of an hour, at 2 am Taipei time
 * (18:00 UTC), while browsing; twelve more hours of use after it, and one hour that sent more than it received.
 */
export const ONCE_START = "2026-11-09T17:50:00Z";
const onceHours = hoursFrom("2026-11-09T18", 13);
export const ONCE_REPORT = {
  first: epoch("2026-11-09T18", 2), last: epoch("2026-11-10T06", 40),
  hours: traffic(onceHours, { "2026-11-09T18": "!" }, ["2026-11-10T03"]),
  coverage: { active_hours: 13, total_hours: 13 },
  dns: { total: 2300, nx_share: 0.04, ads_share: 0.31 },
  checks: [{ id: "stalkerware", count: 0 }, { id: "malware", count: 6 }, { id: "cti", count: 5 }, { id: "bypass_dns", count: 0 }],
  findings: [
    hit("malware", "check", "ads-redirect.example", 2, ["2026-11-09T18"], 3), hit("malware", "check", "popunder.example", 2, ["2026-11-09T18"], 4),
    hit("malware", "check", "click-track.example", 1, ["2026-11-09T18"], 9), hit("malware", "check", "banner-cdn.example", 1, ["2026-11-09T18"], 13),
    hit("cti", "check", "short-link.example", 2, ["2026-11-09T18"], 5), hit("cti", "check", "metrics.example", 1, ["2026-11-09T18"], 6),
    hit("cti", "check", "promo.example", 1, ["2026-11-09T18"], 11), hit("cti", "check", "pixel.example", 1, ["2026-11-09T18"], 12),
  ],
  more: {},
};

/** A week with one site seen on six of its seven days: 11/01 to 11/07 Taipei time, the device off on 11/04. */
export const WEEK_START = "2026-11-01T02:00:00Z";
const weekDays = ["2026-11-01", "2026-11-02", "2026-11-03", "2026-11-05", "2026-11-06", "2026-11-07"];
// 8 am to 11 pm Taipei time, 00:00 to 15:00 UTC
const weekHours = weekDays.flatMap((d) => hoursFrom(`${d}T00`, 16));
const beacon = weekDays.flatMap((d, i) => (i % 2 ? [`${d}T01`, `${d}T09`] : [`${d}T01`]));
export const WEEK_REPORT = {
  first: epoch("2026-11-01T00"), last: epoch("2026-11-07T15", 50),
  hours: traffic(weekHours, Object.fromEntries(beacon.map((h) => [h, "!"]))),
  coverage: { active_hours: weekHours.length, total_hours: 160 },
  dns: { total: 41000, nx_share: 0.03, ads_share: 0.22 },
  checks: [{ id: "stalkerware", count: 0 }, { id: "malware", count: 1 }, { id: "cti", count: 31 }, { id: "bypass_dns", count: 0 }],
  findings: [hit("cti", "check", "beacon.example", 30, beacon), hit("cti", "check", "rare.example", 1, ["2026-11-03T05"]),
    hit("malware", "check", "ads-redirect.example", 1, ["2026-11-02T12"])],
  more: {},
};

/** Stalkerware seen on three days, with a lookup that went around Vessel. */
export const THREAT_REPORT = {
  ...WEEK_REPORT,
  checks: [{ id: "stalkerware", count: 9 }, { id: "malware", count: 0 }, { id: "cti", count: 0 }, { id: "bypass_dns", count: 4 }],
  findings: [hit("stalkerware", "threat", "collect.example", 9, ["2026-11-01T03", "2026-11-03T03", "2026-11-03T04", "2026-11-06T03"]),
    { severity: "check", kind: "bypass_dns", count: 4 }],
};

/** The same week with nothing found. */
export const CLEAN_REPORT = { ...WEEK_REPORT, hours: traffic(weekHours), checks: WEEK_REPORT.checks.map((c) => ({ ...c, count: 0 })), findings: [], more: {} };

/**
 * The week with nothing on the lists, but lookups that went around Vessel on two days, in the format analyze.py writes
 * since 2026-11-13: their hours and when last, and no name.
 */
const bypassHours = ["2026-11-02T03", "2026-11-02T04", "2026-11-06T09"];
export const BYPASS_REPORT = {
  ...CLEAN_REPORT,
  hours: traffic(weekHours, Object.fromEntries(bypassHours.map((h) => [h, "!"]))),
  checks: CLEAN_REPORT.checks.map((c) => (c.id === "bypass_dns" ? { ...c, count: 12 } : c)),
  findings: [{ severity: "check", kind: "bypass_dns", count: 12, hours: bypassHours, last: epoch("2026-11-06T09", 21) }],
};

/** More sites of one kind than the page draws before folding the rest away. */
export const MANY_REPORT = {
  ...WEEK_REPORT,
  checks: [{ id: "stalkerware", count: 0 }, { id: "malware", count: 0 }, { id: "cti", count: 8 }, { id: "bypass_dns", count: 0 }],
  findings: Array.from({ length: 8 }, (_, i) => hit("cti", "check", `site${i + 1}.example`, 8 - i, [`2026-11-0${1 + (i % 3)}T0${i % 6}`])),
};

// Reports from analyze.py since it compares a site with every list: each site says the lists its names are on, its own
// kind and the ad list included, sorted.
type Finding = { kind: string; [k: string]: unknown };
const onLists = (f: Finding, ...more: string[]) => ({ ...f, lists: [...new Set([f.kind, ...more])].sort() });

/**
 * The first day again, as the maintainer's own report was: most of the sites also on the ad list, one on three lists,
 * one on its own list only.
 */
export const ONCE_LISTS_REPORT = {
  ...ONCE_REPORT,
  findings: ONCE_REPORT.findings.map((f, i) => (i === 1 ? onLists(f, "ads", "cti") : i === 6 ? onLists(f) : onLists(f, "ads"))),
};

/** The first day with every site also on the ad list. */
export const ONCE_ADS_REPORT = { ...ONCE_REPORT, findings: ONCE_REPORT.findings.map((f) => onLists(f, "ads")) };

/** The week, every site also on the ad list: seen day after day all the same. */
export const WEEK_ADS_REPORT = { ...WEEK_REPORT, findings: WEEK_REPORT.findings.map((f) => onLists(f, "ads")) };

/**
 * The week from analyze.py since it counts the visits Vessel blocked (2026-11-14): the beacon blocked now and then,
 * the rare site blocked its one time, the redirect not blocked at all.
 */
const withBlocked = (blocked: number[]) => WEEK_REPORT.findings.map((f, i) => ({ ...f, blocked: blocked[i] }));
export const BLOCKED_REPORT = { ...WEEK_REPORT, findings: withBlocked([12, 1, 0]) };

/** The same week with every visit blocked. */
export const ALL_BLOCKED_REPORT = { ...WEEK_REPORT, findings: withBlocked([30, 1, 1]) };

/** The week from analyze.py since it counts the connections without encryption (2026-11-14): 7 of them. */
export const PLAIN_REPORT = { ...WEEK_REPORT, plain: 7 };

/** Nothing found, and no connection without encryption. */
export const CLEAN_PLAIN_REPORT = { ...CLEAN_REPORT, plain: 0 };

/** The week from analyze.py since it also counts the connections on an old TLS (2026-11-14): 3 of them. */
export const OLD_TLS_REPORT = { ...PLAIN_REPORT, old_tls: 3 };

/** Nothing found, every connection encrypted and on a current TLS. */
export const CLEAN_TLS_REPORT = { ...CLEAN_PLAIN_REPORT, old_tls: 0 };

/** The week from analyze.py since it also counts the traffic to ad and tracking services (2026-11-14): 12% of it. */
export const ADS_TRAFFIC_REPORT = { ...OLD_TLS_REPORT, ads_traffic_share: 0.123 };

/** The week from analyze.py since it also counts how the connections went (2026-11-14): nothing worth a look. */
export const CONNS_QUIET_REPORT = { ...ADS_TRAFFIC_REPORT, odd_ports: 0, local: 0, tcp: { total: 900, failed: 90 } };

/** The same week with connections on uncommon ports, some to a local network, and a third not made. */
export const CONNS_REPORT = { ...ADS_TRAFFIC_REPORT, odd_ports: 14, local: 6, tcp: { total: 900, failed: 300 } };

/** The week from analyze.py since it also looks at the lookups (2026-11-14): a few of each, below what it takes to be listed. */
export const DNS_QUIET_REPORT = { ...CONNS_QUIET_REPORT, random_nx: 9, carry: 19 };

/** The same week with made-up names and lookups that may carry data. */
export const DNS_REPORT = { ...CONNS_QUIET_REPORT, random_nx: 42, carry: 120 };

/** The week from analyze.py since it also counts visits to dynamic DNS and abused hosting (2026-11-14): none. */
export const CAUTION_QUIET_REPORT = { ...DNS_QUIET_REPORT, dyndns: 0, hoster: 0 };

/** The same week with a few of each. */
export const CAUTION_REPORT = { ...DNS_QUIET_REPORT, dyndns: 5, hoster: 2 };

/** The week from analyze.py since it keeps connection times hashed (2026-11-14): no destination at a steady interval. */
export const TIMERS_QUIET_REPORT = { ...CAUTION_QUIET_REPORT, timers: { count: 0, minutes: null } };

/** The same week with three destinations, about every 15 minutes. */
export const TIMERS_REPORT = { ...CAUTION_QUIET_REPORT, timers: { count: 3, minutes: 15 } };

const reached = (name: string, up: number, down: number, more = {}) => ({ name, count: 1234, up, down, hours: 41, first: 1_794_000_000, last: 1_794_300_000, ...more });

/** The week from analyze.py since it also lists what was reached (2026-12-25): what no kind has is the rest, 21%. */
export const SPLIT_REPORT = {
  ...TIMERS_QUIET_REPORT,
  traffic: {
    kinds: { ads: 0.001, finance: 0.004, social: 0.5, system: 0.09, video: 0.2 },
    companies: [{ name: "Sift", up: 1_800_000 }, { name: "Google", up: 350_000 }],
    others: 59_000,
    services: [
      reached("Instagram", 1_200_000, 900_000_000, { kind: "social", domains: ["cdninstagram.com", "instagram.com"] }),
      reached("玉山銀行", 90_000, 700_000, { kind: "finance", domains: ["esunbank.com.tw"], en: "E.SUN Bank", cn: "玉山银行" }),
      ...Array.from({ length: 10 }, (_, i) => reached(`Service ${i}`, 1000, 1000, { kind: "web", domains: [`service${i}.example`] })),
    ],
    sites: [reached("unknown.example", 4000, 9000), reached("<b>odd</b>.example", 1000, 1000)],
    more: { sites: 7, count: 20, up: 3000, down: 5000 },
    unnamed: { count: 677, up: 5_300_000, down: 9_000_000 },
  },
};

/** Stalkerware that an ad network's list has too. */
export const THREAT_ADS_REPORT = {
  ...THREAT_REPORT,
  findings: THREAT_REPORT.findings.map((f) => (f.kind === "stalkerware" ? onLists(f, "ads") : f)),
};

/** Stalkerware with the name of the app it belongs to, from Echap's table: a made-up name. */
export const THREAT_APP_REPORT = {
  ...THREAT_REPORT,
  findings: THREAT_REPORT.findings.map((f) => (f.kind === "stalkerware" ? { ...onLists(f), app: "FakeSpy" } : f)),
};

/** Stalkerware known by its server's address alone, beside one known by name. */
export const THREAT_ADDRESS_REPORT = {
  ...THREAT_REPORT,
  checks: [{ id: "stalkerware", count: 12 }, ...THREAT_REPORT.checks.slice(1)],
  findings: [{ ...onLists(THREAT_REPORT.findings[0]), app: "FakeSpy" },
    { ...hit("stalkerware", "threat", "203.0.113.7", 3, ["2026-11-02T03", "2026-11-05T03"]), how: "IP", lists: ["stalkerware"], app: "FakeSpy" },
    THREAT_REPORT.findings[1]],
};

/** Spyware indicators of one investigation, by name and by address, with stalkerware beside them. */
export const SPYWARE_REPORT = {
  ...THREAT_REPORT,
  checks: [{ id: "spyware", count: 5 }, { id: "stalkerware", count: 9 }, ...THREAT_REPORT.checks.slice(1)],
  findings: [
    { ...hit("spyware", "threat", "cdn-update.example", 3, ["2026-11-02T03", "2026-11-05T03"]), lists: ["spyware"], app: "FakeGroup <i>Spy</i>" },
    { ...hit("spyware", "threat", "203.0.113.99", 2, ["2026-11-05T04"]), how: "IP", lists: ["spyware"], app: "FakeGroup <i>Spy</i>" },
    { ...onLists(THREAT_REPORT.findings[0]), app: "FakeSpy" },
    THREAT_REPORT.findings[1]],
};
/** One of its sites from another investigation, and on the ad list too: a domain that has likely changed hands. */
export const SPYWARE_TWO_REPORT = {
  ...SPYWARE_REPORT,
  findings: [SPYWARE_REPORT.findings[0], { ...hit("spyware", "threat", "old-ads.example", 1, ["2026-11-06T03"]), lists: ["ads", "spyware"], app: "OtherSpy" },
    SPYWARE_REPORT.findings[3]],
};

/** Two sites of two apps, one of them with markup in its name, which the page shows as it is. */
export const THREAT_APPS_REPORT = {
  ...THREAT_REPORT,
  checks: [{ id: "stalkerware", count: 11 }, ...THREAT_REPORT.checks.slice(1)],
  findings: [{ ...onLists(THREAT_REPORT.findings[0]), app: "FakeSpy" },
    { ...hit("stalkerware", "threat", "upload.example", 2, ["2026-11-02T03"]), lists: ["stalkerware"], app: "<b>Spy</b> & Co" },
    THREAT_REPORT.findings[1]],
};

/** The first day, the sites seen across four hours of it, every one also on the ad list. */
export const ONE_DAY_ADS_REPORT = {
  ...ONCE_ADS_REPORT,
  findings: ONCE_ADS_REPORT.findings.map((f, i) => ({ ...f, hours: [`2026-11-09T${18 + (i % 4)}`], last: Date.parse(`2026-11-09T${18 + (i % 4)}:10:00Z`) / 1000 })),
};

// The notes on sites (src/data/site-notes.json) describe the sites the maintainer's own first day had: two of ad
// networks and two ad redirects. These are their domains, in the public file too.
export const NOTED = ["magsrv.com", "diffusedpassionquaking.com", "snaptrckr.fun", "opoxv.com"] as const;
const named = (f: Finding, name: string) => ({ ...f, name });

/**
 * The first day with those four sites, one of them seen under a name below its domain, and two that only look like
 * one: a name that merely ends the same way, and one without a note at all.
 */
export const NOTES_REPORT = {
  ...ONCE_ADS_REPORT,
  findings: ONCE_ADS_REPORT.findings.slice(0, 6).map((f, i) =>
    named(f, ["magsrv.com", "diffusedpassionquaking.com", "s10.snaptrckr.fun", "opoxv.com", "notmagsrv.com", "pixel.example"][i])),
  checks: [{ id: "stalkerware", count: 0 }, { id: "malware", count: 6 }, { id: "cti", count: 3 }, { id: "bypass_dns", count: 0 }],
};

/** Every site of the first day an ad network's, with a note: the report must still say it needs a check. */
export const AD_NETWORK_REPORT = {
  ...ONCE_ADS_REPORT,
  findings: ONCE_ADS_REPORT.findings.slice(0, 4).map((f, i) => named(f, ["magsrv.com", "a.magsrv.com", "diffusedpassionquaking.com", "s.magsrv.com"][i])),
  checks: [{ id: "stalkerware", count: 0 }, { id: "malware", count: 6 }, { id: "cti", count: 0 }, { id: "bypass_dns", count: 0 }],
};
/** The same report with names no note has: what the verdict is without any note. */
export const AD_NETWORK_UNNOTED = {
  ...AD_NETWORK_REPORT,
  findings: AD_NETWORK_REPORT.findings.map((f, i) => named(f, `unnoted${i}.example`)),
};

/**
 * A short research report, sealed to PQ_KEY by tools/research/research.py `seal` (with age 1.4.0), as the maintainers
 * seal one on their computer, so that the page is checked against the tool: device 測試的手機, verdict clean, two
 * sections, the second with one finding.
 */
export const RESEARCH_CLI_REPORT = { v: 2, age: "YWdlLWVuY3J5cHRpb24ub3JnL3YxCi0+IG1sa2VtNzY4eDI1NTE5IFE0cnhPdVM2YnpXRzduZlhuYWxHaEJhRXRqd2JjSEdvRTAyMi84RUdtRWVDdFVLaTU3d1RvTkFoc1Q4Z3RkUWVzOVlZc1lWdVJ0anRBeVlDY0VXUTlmbklUYjIySmtWNDVsLzdIUGFpcVdpOXpnck1lVFRFSkxCOVBoMWphcEZEOEZ4VFNqVkJCWG9MS1Y2eFM4UHJNYzN4eE0vdTVPaU5mRytyUmx4OFprbWZ5ZVZwWFJQUlRWd3dZVFczU3VjbFNJeTFzK1ZVSFMwN29jVG96NmxkT1V3OHEzWXY2bzZWTmE0MmFRVndsWUtuVkQ3SVJaTzlFbU1UMkowblF6ejNZYndqcTVtU1ZzdXV4M0hsbGZ1TVhRTDJJSWFseWhYbmlMUEZEU0pNclFTb2hjUW9PN3A4aE9GV0l2VmgwVDNKYis1VjZkdVB1ZUxWL1RqUjNPeGQwSFBFTVZLNTE1Z1VsQXNNS0VWaTAycWNMWXZDQTlSY1RVTlFxTm1uVUFIV3hESUlETVFNODR2WnIrOS8vNGFpQlhaSkYzb3VlNU80UjhpRVFtY3hVY1VsWUxkOEIvWWtYK2pncHdTWHZZRUx4ZU5jbjM1TkZRTnZXTktyYkFOTEdDRW9mYzU3eHZyV01tTjVBSmx6d1FmZjF1TE5BTTY1L0g2UzVCc3UxbHg0L3RrV2M3QTZ4U1AwZEZlYysrNUU1RHpVOHh3NDBOTVFheTJRVFAwSVg2dnJZV2lOaHJjTVd4SzBuT3pQWnhzb3J3ZUxTWGdES2FlRE9vV0FHTzFiMUZUUDYybW1zQVJFL0ZkRUNGYzZTOU9yOXY3UU4wTkR2UVRtZmpOVDV3K0N3S2x5dFdLYnJLWmhLeVMxZXlIMGdZNUhuRStSN08zWHFITzdaUEpOZ21QTEM3bWhmNXNTSmtQQVhRTi9ZdXJaRVN2dmh6bk4yYm1qNy9ZSmZweG85cy9zc0hWVjFIRkxVc2hHSGFHSjk2TnJJdmMxQ0o1SnVaMlJoM2JMcklpVWVFc2hZRkoraCtsTmNXT01TTXlobSsyZHRzdjA4V3hETDJKU2kzNlJLMXBsdE52RVJ5c2Q1VGVnNXhPOHNFN0RQNDkrbFF2bXE4UTA5UVNEQTNpSTl1WUNnYklZdzZ6ZFBrYytnT25XRW9uM0daUzBRODh3a3JNOWZVb1BmaDZ4a3VwTmxSM2VaazRUTzkvcnk0NjBYbmV5c1ZOVms0enYzcW1BU0FaMEJPWjBzYWcxM3ViRmRBK0phN1Y3UWpsMldjUXNLWTBWL2tVbEZQMy9qZUsramE4MDhqWUdWUHk1RXRnLzdoNWVWMDlpK3BzVDMwKzc5RUJjMG9LTjc5QVREK3lRR055N3dKYlRzN3o5K1BHVDBYMTFoVGwySVR2cGpPTDE0b1dvVE8zSTJTZUVwVVZzZUxuTDVMSzR6NHUxWG16STgvWXFMdjBGREI5YWJrY1VUUFY3YWkwUjk3Y2JqUFp4ZGJQZjYyTyt4ZXBZc2RYdWRvZHo5SjZFdDFzdG5wQnJQU0FnMTRuaFNqaTJuc1I4a05UMmROcWwzbWR0Y2FwSzVKMXlYTi83L0pHOU82U2RRTjJ6THhKUUxrUjlEYWFhU1h1QVVyKzBhRGFNWU92T3BFVjRTNmtaV1JLZUNZRSs3aUYvMi96VVlITEV4ZS9BekI1bWM5RzQxS0NxTUpxV2xmUUhXY1ptMnNEQThWeGZPQjMyQStVSnV1UURKQllNcm9QcWRReGF4aFRmaHdpMitJNUxYcjgyZU9PRzJvNjl0T01hNmFuNU9SZDAxRi9OZG96Y1pQYkJiRytIUWFoMUNxZjVrS2wvZkc4TmtaSGFvdkkxUzRESTUzTmpaZEtRZTVhM0NUOFY3ZjZaNWQ1eXkwYmFNSDVhRGhJekZ3QTl3WVpNMUtORDhxSW5UdUJ4Znh0K3VHVG1iczRZbFVIbHhZOGlJT2R2VzQ4MlJUR3dkdwpWQ2FDajZFV0o5TnBhcGpKRWtXZ096MlZEbkg1YjVYWms1eHYzSW5ncHR3Ci0tLSBKQjNkbm83OEc5eS9pTjJZTjR6TnZ2T3cyVHdyME5nc3h5aUxQN1h6QzFrCtvslqh2OozZcs7ayImOymuNzSVgc7p6Ef+2BhCzex+gj4+fnO3zS6hdfl6NhF6rcIzRCTdkGBh/A/PPYOdkwyfZ7ESa9c7cdx/NYg5wHZP8cMvDV9JLrVOqBtsoEV1FAG6y+iZfjyinbYU+dXHXJBw1j77jVn0hlVOd8mmXFihnChkuzuT6590gkRCuuileYoUSHSEiV05dkJjqFeOHz9H4mwtzgadLKuC77UHWL4LUCnpN0T6q5Ch7nb/qwLtNTfmujNlHBa4dnjxAuYHc+KDEvJXtDxBdAfJaMAdbyskqLRm+T0fXx0/DSqKbeksoEI316hSVN/2Jq4NBYESxDzHuopMP4DkKb8PvDnkzbHsMnR4INFbBaiOc1/CZxTpXb6uOpvUhAEevVRabeumiNE9x56NmlbFZsL+GJ+DHbOU4MYAp7jgGs5q+6lkhtna7FYpQac7up6z47wRwdJopHPOKd3+qDHIr7+So6HDQnrh5dsMrnSey1TGA0aCXjbtKbaiNnegDBI6VSjex4Q8qcL4eS3ThOTg04j3lEhTeNS8Qp1F2ACkHBQLqK6HaALqXAHgx7EhVULGdXpwiV8pYczXR4wq8HjSHd6bS21FdZ3B4BJynWVzZdhA4vb7Y84KHONjg+8hwzOcSK+HeJpxbM9DmFcIE98jMizqiQE4vgy18gwefDHJ/WT+9ZUUdwPQT3oUNmWpGygcB3Q/pwwr3G2Teq1i6yYBrReGblpD1yYefrY0qzcQYkNdheqIukK0IDHNwZo9kelXV3Q==" };
