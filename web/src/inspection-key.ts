import { x25519 } from "@noble/curves/ed25519.js";
import { LEADER_SLOT, PREVIOUS_LEADER_SLOT, slot } from "./kept-keys.ts";

export { forget } from "./kept-keys.ts";

// A device inspection's report is sealed to a key made here (anoni-net/vessel inspect/analyze.py, `seal`): the
// portal stores only ciphertext. The private key stays in this browser, and the person can copy it to read the
// report elsewhere, or after the browser has cleared its storage.
//
// Keys made now are age's post-quantum hybrid keys (ML-KEM-768 with X25519, `AGE-SECRET-KEY-PQ-1...`, the public
// half `age1pq1...`), and what is sealed to them is an age file: {"v": 2, "age": <base64>}, holding
// {"kind": "report" | "summary" | "research", "data": ...}. Keys made before are 32 bytes of X25519 in base64, and what was sealed
// to them is {epk, iv, ct}: X25519, HKDF-SHA256 and AES-256-GCM. Both still open; which way is told by the ciphertext.

const b64 = (bytes: Uint8Array) => btoa(String.fromCharCode(...bytes));
const unb64 = (text: string) => Uint8Array.from(atob(text), (c) => c.charCodeAt(0));
const INFO = new TextEncoder().encode("vessel-inspection-report");
// a group leader's summary is sealed with its own info (inspect/analyze.py, SUMMARY_INFO), so one cannot pass for the other
const SUMMARY_INFO = new TextEncoder().encode("vessel-inspection-summary");
// a research report, written by the maintainers and sealed on their computer (tools/research/research.py, `seal`)
const RESEARCH_INFO = new TextEncoder().encode("vessel-research-report");

const LEGACY = /^[A-Za-z0-9+/]{43}=$/;
// bech32: 32 bytes are 52 characters, and 6 of checksum
const HYBRID = /^AGE-SECRET-KEY-PQ-1[02-9AC-HJ-NP-Z]{58}$/;

/** Sealed before post-quantum keys: X25519, HKDF-SHA256, AES-256-GCM. */
export interface LegacySealed { epk: string; iv: string; ct: string }
/** An age file sealed to a post-quantum key, in base64. */
export interface AgeSealed { v: 2; age: string }
export type Sealed = LegacySealed | AgeSealed;
export interface Kept { key: string; url?: string; minutes?: number }

let typage: Promise<typeof import("./age.ts")> | null = null;
function age() {
  typage ??= import("./age.ts").catch((x) => {
    typage = null; // try again next time
    throw x;
  });
  return typage;
}

/** A new post-quantum key, and its public half for the portal. */
export async function newKey(): Promise<{ key: string; publicKey: string }> {
  const { generateHybridIdentity, identityToRecipient } = await age();
  const key = await generateHybridIdentity();
  return { key, publicKey: await identityToRecipient(key) };
}

export function isKey(text: string): boolean {
  return LEGACY.test(text) || HYBRID.test(text);
}

/** A key made before post-quantum keys: what is sealed to it has only X25519's protection. */
export function isLegacyKey(key: string): boolean {
  return LEGACY.test(key);
}

/** A key as typed or pasted, or null where it is not one. age's keys are upper case; a lower-case copy is the same key. */
export function keyFrom(text: string): string | null {
  const key = text.trim();
  const upper = /^age-secret-key-pq-1/i.test(key) ? key.toUpperCase() : key;
  return isKey(upper) ? upper : null;
}

/**
 * Something sealed to a post-quantum key: told by its shape, not by the key. One that does not look like either
 * is left to the older way, which then fails.
 */
export function isAgeSealed(sealed: Sealed): sealed is AgeSealed {
  const it = sealed as Partial<AgeSealed>;
  return it.v === 2 && typeof it.age === "string";
}

/** Which ciphertext this is, to open it again only when it changes. */
export const sealedId = (sealed: Sealed) => (isAgeSealed(sealed) ? sealed.age : sealed.ct);

export function keep(deviceId: string, value: Kept) {
  try {
    localStorage.setItem(slot(deviceId), JSON.stringify(value));
  } catch {
    /* private browsing: the page has already shown the key to copy */
  }
}

export function kept(deviceId: string): Kept | null {
  try {
    return JSON.parse(localStorage.getItem(slot(deviceId)) ?? "null");
  } catch {
    return null;
  }
}

/**
 * The public half of a key, to tell which key something was sealed to. Rejects for text that only looks like a key,
 * a post-quantum key with a typo in it for one.
 */
export async function publicOf(key: string): Promise<string> {
  if (LEGACY.test(key)) return b64(x25519.getPublicKey(unb64(key)));
  if (!HYBRID.test(key)) throw new Error("not a key");
  const { identityToRecipient } = await age();
  return identityToRecipient(key);
}

/**
 * A group leader's key for the summaries of the inspections they ask for (toomore/anoni-net-ws#483): one per leader,
 * not per device. The portal has the public half; the leader copies the private half to read the summaries elsewhere.
 * `previous`: the key this one replaces, kept for the summaries already sealed to it.
 */
export function keepLeaderKey(key: string, previous?: string | null) {
  try {
    if (previous && previous !== key) localStorage.setItem(PREVIOUS_LEADER_SLOT, previous);
    localStorage.setItem(LEADER_SLOT, key);
  } catch {
    /* private browsing: the page has already shown the key to copy */
  }
}

export function leaderKey(): string | null {
  return held(LEADER_SLOT);
}

/** The leader's key before the one in use, while summaries sealed to it are still on the page. */
export function previousLeaderKey(): string | null {
  return held(PREVIOUS_LEADER_SLOT);
}

export function forgetPreviousLeaderKey() {
  try {
    localStorage.removeItem(PREVIOUS_LEADER_SLOT);
  } catch {
    /* nothing was kept */
  }
}

function held(name: string): string | null {
  try {
    const key = localStorage.getItem(name);
    return key && isKey(key) ? key : null;
  } catch {
    return null;
  }
}

/** The report, or a rejected promise when this key does not open it. */
export function openReport<T>(sealed: Sealed, key: string): Promise<T> {
  return open<T>(sealed, key, "report", INFO);
}

/** A leader's summary, or a rejected promise when this key does not open it. */
export function openSummary<T>(sealed: Sealed, key: string): Promise<T> {
  return open<T>(sealed, key, "summary", SUMMARY_INFO);
}

/** A research inspection's research report, or a rejected promise when this key does not open it. */
export function openResearch<T>(sealed: Sealed, key: string): Promise<T> {
  return open<T>(sealed, key, "research", RESEARCH_INFO);
}

async function open<T>(sealed: Sealed, key: string, kind: "report" | "summary" | "research", info: Uint8Array): Promise<T> {
  if (isAgeSealed(sealed)) {
    const { Decrypter } = await age();
    const decrypter = new Decrypter();
    // an X25519 key in base64 is not an age identity: refused here, as a key that does not open it
    decrypter.addIdentity(key);
    const opened = JSON.parse(await decrypter.decrypt(unb64(sealed.age), "text")) as { kind?: unknown; data?: T };
    // a report does not pass for a summary, nor the other way round
    if (opened?.kind !== kind) throw new Error(`not a ${kind}`);
    return opened.data as T;
  }
  const shared = x25519.getSharedSecret(unb64(key), unb64(sealed.epk));
  const base = await crypto.subtle.importKey("raw", shared.slice(), "HKDF", false, ["deriveKey"]);
  const aes = await crypto.subtle.deriveKey(
    { name: "HKDF", hash: "SHA-256", salt: new Uint8Array(0), info: info.slice() }, base, { name: "AES-GCM", length: 256 }, false, ["decrypt"],
  );
  const plain = await crypto.subtle.decrypt({ name: "AES-GCM", iv: unb64(sealed.iv) }, aes, unb64(sealed.ct));
  return JSON.parse(new TextDecoder().decode(plain));
}
