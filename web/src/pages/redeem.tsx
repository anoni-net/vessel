import { useEffect, useState } from "preact/hooks";
import { ApiError, api } from "../api.ts";
import { resultOf, track } from "../analytics.ts";
import { useCtx } from "../context.ts";
import { faqAnchor } from "./faq.tsx";
import { PasskeyOffer } from "./passkeys.tsx";
import { Spin } from "./skeleton.tsx";
import { errorText } from "../i18n/index.ts";
import { INVITE, PM_USERNAME, group, groupedLength, regroup } from "../grouped.ts";
import { hashText } from "../hash.ts";
import { passkeysSupported } from "../passkey.ts";
import { navigate } from "../router.ts";
import { setSignedIn, useSignedIn } from "../session.ts";
import { saveFile, savesInPlace } from "../save-file.ts";
import { focusHeading } from "../focus.ts";
import { announce } from "../announce.ts";

export function Redeem() {
  const { t, href } = useCtx();
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const [number, setNumber] = useState("");
  const [inGroup, setInGroup] = useState(false);
  const [offer, setOffer] = useState(false);
  const signedIn = useSignedIn();
  // a link from a friend's account page: /redeem/#<code>. The code is after the #, so it never reached the server;
  // take it into the field and off the address bar
  useEffect(() => {
    const fromLink = group(hashText(), INVITE);
    if (!fromLink) return;
    setCode(fromLink);
    history.replaceState(history.state, "", location.pathname + location.search);
  }, []);

  const toDevices = () => navigate(href("/devices/"));
  // the number is saved; then a passkey, so it never has to be typed again, unless this browser cannot make one
  if (offer) return <PasskeyOffer onDone={toDevices} />;
  if (number) {
    return <AccountNumber number={number} inGroup={inGroup} onContinue={() => (passkeysSupported() ? setOffer(true) : toDevices())} />;
  }

  const submit = async (e: Event) => {
    e.preventDefault();
    if (busy) return;
    setBusy(true);
    setErr("");
    try {
      const redeemed = await api.redeem(code);
      setInGroup(!!redeemed.group_role);
      setNumber(redeemed.account_number);
      setSignedIn(true);
      track("redeem", { result: "ok" });
    } catch (x) {
      track("redeem", { result: resultOf(x) });
      setErr(errorText(t, x instanceof ApiError ? x.code : "unknown"));
    } finally {
      setBusy(false);
    }
  };

  return (
    <section class="wrap narrow">
      <h1>{t["redeem.title"]}</h1>
      {signedIn === true && (
        <p class="card card--warn card--flat small">
          {t["redeem.signedIn"]} <a class="strong" href={href("/devices/")}>{t["home.devices"]}</a>
        </p>
      )}
      <form class="stack" method="post" onSubmit={submit}>
        <label for="code" class="strong">{t["redeem.label"]}</label>
        <input id="code" class="nb-input nb-input--code mono" autoComplete="off" autoCapitalize="characters" spellcheck={false}
          required value={code} maxLength={groupedLength(INVITE)} placeholder="XXXX-XXXX-XXXX-XXXX"
          onInput={(e) => setCode(regroup(e.currentTarget, INVITE))} aria-invalid={err ? true : undefined}
          aria-describedby={err ? "code-error code-hint" : "code-hint"} />
        <p id="code-hint" class="muted small">{t["redeem.hint"]}</p>
        {err && <p class="error" role="alert" id="code-error">{err}</p>}
        <p class="small">
          {t["redeem.read.before"]}<a href={href("/terms/")}>{t["terms.title"]}</a>{t["redeem.read.and"]}
          <a href={href("/privacy/")}>{t["privacy.title"]}</a>{t["redeem.read.after"]}
        </p>
        <p class="small"><a href={href(`/faq/#${faqAnchor("risky")}`)}>{t["faq.risky.q"]}</a></p>
        <p class="small"><a href={href("/for-groups/")}>{t["forGroups.link"]}</a></p>
        <button class="nb-button nb-button--primary" type="submit" aria-disabled={busy} aria-busy={busy}>
          {busy ? <><Spin />{t["busy.redeem"]}</> : t["redeem.submit"]}
        </button>
      </form>
    </section>
  );
}

/**
 * Chromium browsers show their "save password?" prompt for this, and it stays up while the next page loads;
 * elsewhere it does nothing and the number is saved the first time someone signs in with it.
 */
async function offerToSave(number: string): Promise<void> {
  const Credential = (window as { PasswordCredential?: new (data: { id: string; password: string; name?: string }) => Credential }).PasswordCredential;
  if (!Credential) return;
  try {
    await navigator.credentials.store(new Credential({ id: PM_USERNAME, password: number, name: PM_USERNAME }));
  } catch {
    /* declined or unavailable; the number is already saved some other way */
  }
}

/** The account number, shown once: after redeeming an invite, or after replacing the number with a passkey. */
export function AccountNumber({ number, rotated = false, inGroup = false, onContinue }: { number: string; rotated?: boolean; inGroup?: boolean; onContinue: () => void }) {
  const { t } = useCtx();
  const [copied, setCopied] = useState(false);
  const [saved, setSaved] = useState(false);
  // a browser that can neither copy nor download without leaving the page (save-file.ts) gets neither button
  const [inPlace, setInPlace] = useState(true);
  useEffect(() => setInPlace(savesInPlace()), []);
  // shown in place of the form or the account page, whose button is gone
  useEffect(() => focusHeading(), []);

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(number);
      setCopied(true);
      announce(t["number.copied"]);
    } catch {
      /* clipboard can be blocked; the number is still on screen */
    }
  };
  const download = () => {
    // the BOM and charset let Notepad and phone text viewers read the label as UTF-8 instead of Big5 or similar
    const text = `\ufeff${t["number.file"]}\r\n${number}\r\n`;
    saveFile("vessel-account.txt", new Blob([text], { type: "text/plain;charset=utf-8" }));
  };

  return (
    <section class="wrap narrow stack">
      <h1>{t[rotated ? "passkey.rotate.doneTitle" : "number.title"]}</h1>
      {inGroup && <p class="card card--flat" data-testid="redeem-group-note">{t["redeem.groupNote"]}</p>}
      <p class="muted">{t[rotated ? "passkey.rotate.doneLead" : "number.lead"]}</p>
      <div class="number-box printable">
        <p class="small strong">{t["number.label"]}</p>
        <p class="mono number" data-testid="account-number">{number}</p>
      </div>
      <div class="cards cards--3 tools">
        {inPlace && <button class="nb-button" type="button" onClick={copy}>{copied ? t["number.copied"] : t["number.copy"]}</button>}
        {inPlace && <button class="nb-button" type="button" onClick={download}>{t["number.download"]}</button>}
        <button class="nb-button" type="button" onClick={() => window.print()}>{t["number.print"]}</button>
      </div>
      {!inPlace && <p class="small" data-testid="number-noSave">{t["number.noSave"]}</p>}
      <div class="card card--warn card--flat">
        <p class="strong">{t["number.warnTitle"]}</p>
        <p>{t["number.warnBody"]}</p>
      </div>
      <label class="check">
        <input type="checkbox" checked={saved} onChange={(e) => setSaved(e.currentTarget.checked)} />
        {t["number.saved"]}
      </label>
      <button class="nb-button nb-button--ink" type="button" disabled={!saved} onClick={() => {
        if (!rotated) track("number-continue");
        void offerToSave(number);
        onContinue();
      }}>
        {saved ? t["number.continue"] : t["number.locked"]}
      </button>
    </section>
  );
}
