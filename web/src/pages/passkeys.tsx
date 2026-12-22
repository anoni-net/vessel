import { useEffect, useRef, useState } from "preact/hooks";
import { ApiError, type Passkey, api } from "../api.ts";
import { useCtx } from "../context.ts";
import { formatDate } from "../format.ts";
import { errorText, fmt } from "../i18n/index.ts";
import { createPasskey, passkeyErrorCode, passkeysSupported, usePasskey } from "../passkey.ts";
import { Icon } from "../icons.tsx";
import { IS_ONION } from "../site.ts";
import { SkButton, SkField, SkLine, Spin } from "./skeleton.tsx";
import { focusHeading, focusLater } from "../focus.ts";
import { announce } from "../announce.ts";
import { useReverify } from "./reverify.tsx";

const LIMIT = 5;

/** A short message for what went wrong: the browser's own errors first, then the backend's codes. */
function useErrorText() {
  const { t } = useCtx();
  return (x: unknown) => errorText(t, passkeyErrorCode(x) ?? (x instanceof ApiError ? x.code : "unknown"));
}

/** Right after an account is made: offer a passkey so the 16 digits never have to be typed again. Skipping is fine. */
export function PasskeyOffer({ onDone }: { onDone: () => void }) {
  const { t } = useCtx();
  const message = useErrorText();
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  // a person who stays on the new number for a while is asked for it again (pages/reverify.tsx)
  const { guard, dialog } = useReverify(false);
  const add = async () => {
    if (busy) return;
    setBusy(true);
    setErr("");
    try {
      await api.addPasskey(await createPasskey(await guard(() => api.passkeyOptions())), "");
      onDone();
    } catch (x) {
      setErr(message(x));
      setBusy(false);
    }
  };
  // shown in place of the account number, whose button is gone
  useEffect(() => focusHeading(), []);
  return (
    <section class="wrap narrow stack" data-testid="passkey-offer">
      <h1>{t["passkey.offer.title"]}</h1>
      <p>{t["passkey.offer.body"]}</p>
      <p class="muted small">{t["passkey.what"]}</p>
      {err && <p class="error" role="alert">{err}</p>}
      <button class="nb-button nb-button--primary" type="button" onClick={add} aria-disabled={busy} aria-busy={busy}>
        {busy ? <><Spin />{t["busy.passkey"]}</> : <><Icon name="passkey" />{t["passkey.add"]}</>}
      </button>
      <button class="link-button" type="button" onClick={onDone} disabled={busy}>{t["passkey.offer.skip"]}</button>
      {dialog}
    </section>
  );
}

/**
 * The account page's passkeys: the list, adding one, removing one, and replacing the account number with one.
 * The new number goes to `onNewNumber`, so the page can show it on its own, once.
 */
export function Passkeys({ initial, onNewNumber, guard }: {
  initial: Passkey[] | null | undefined;
  onNewNumber: (number: string) => void;
  /** runs a step that may need the person to confirm it is them first (pages/reverify.tsx) */
  guard: <T>(task: () => Promise<T>) => Promise<T>;
}) {
  const { t, locale } = useCtx();
  const message = useErrorText();
  // the account page loads the list: undefined while it does, null if it failed
  const [list, setList] = useState<Passkey[] | null | undefined>(initial);
  useEffect(() => {
    setList(initial);
    if (initial === null) setErr(t["errors.unknown"]);
  }, [initial]);
  const [label, setLabel] = useState("");
  const [busy, setBusy] = useState<"add" | "rotate" | number | null>(null);
  const [err, setErr] = useState("");
  // known only in the browser; the prerendered page assumes passkeys work, so nothing flashes for most people
  const [supported, setSupported] = useState(true);
  // where focus goes after a delete took the focused button away
  const heading = useRef<HTMLHeadingElement>(null);
  // the passkeys that stay when the number is replaced. None to begin with: someone who had the old number may have
  // added one of theirs, and the person knows which are their own
  const [keep, setKeep] = useState<number[]>([]);
  useEffect(() => setSupported(passkeysSupported()), []);

  const run = async (what: "add" | "rotate" | number, task: () => Promise<void>) => {
    if (busy !== null) return;
    setBusy(what);
    setErr("");
    try {
      await task();
    } catch (x) {
      setErr(message(x));
    } finally {
      setBusy(null);
    }
  };
  const add = () => run("add", async () => {
    setList(await api.addPasskey(await createPasskey(await guard(() => api.passkeyOptions())), label.trim()));
    setLabel("");
    announce(t["passkey.addedNote"]);
  });
  const remove = (p: Passkey) => {
    const name = p.label || t["passkey.unnamed"];
    if (!window.confirm(fmt(t["passkey.confirmDelete"], { name }))) return;
    void run(p.id, async () => {
      setList(await guard(() => api.deletePasskey(p.id)));
      announce(fmt(t["devices.deleted"], { name }));
    }).then(() => focusLater(() => heading.current, true));
  };
  const rotate = () => {
    const others = list && list.length > 1 && keep.length < list.length;
    if (!window.confirm(t[others ? "passkey.rotate.confirmOthers" : "passkey.rotate.confirm"])) return;
    void run("rotate", async () => {
      const { account_number } = await api.rotateNumber(await usePasskey(await api.rotateOptions()), keep);
      onNewNumber(account_number);
    });
  };

  return (
    <div class="stack account-section" data-testid="passkeys">
      <h2 ref={heading}>{t["passkey.title"]}</h2>
      <p>{t["passkey.body"]}</p>
      {!supported && <p class="card card--warn card--flat small">{t[IS_ONION ? "passkey.onion" : "passkey.unsupported"]}</p>}
      {list === undefined && (
        // the name field and the button, until the list arrives
        <div class="stack-sm passkey-skeleton" aria-hidden="true">
          <SkLine w="short" />
          <SkField />
          <SkButton />
        </div>
      )}
      {list && list.length > 0 && (
        <ul class="stack plain passkey-list appear">
          {list.map((p) => (
            <li class="card card--flat passkey-item" aria-busy={busy === p.id}>
              <span class="passkey-name">
                <span class="passkey-badge"><Icon name="passkey" /></span>
                <span>
                  <span class="strong">{p.label || t["passkey.unnamed"]}</span>
                  <span class="muted small block">{fmt(t["passkey.added"], { date: formatDate(locale, p.created_on) })}</span>
                </span>
              </span>
              {busy === p.id
                ? <span class="muted strong"><Spin />{t["busy.delete"]}</span>
                : (
                  <button class="link-button" type="button" onClick={() => remove(p)} disabled={busy !== null}
                    aria-label={fmt(t["devices.deleteNamed"], { name: p.label || t["passkey.unnamed"] })}>
                    {t["devices.delete"]}
                  </button>
                )}
            </li>
          ))}
        </ul>
      )}
      {list && list.length > 0 && <p class="muted small">{t["passkey.deleteNote"]}</p>}
      {supported && list && list.length < LIMIT && (
        <div class="stack-sm">
          <label for="passkey-label" class="strong">{t["passkey.label"]} <span class="muted small">{t["feedback.optional"]}</span></label>
          <input id="passkey-label" class="nb-input" maxLength={40} autoComplete="off" placeholder={t["passkey.labelPh"]}
            value={label} onInput={(e) => setLabel(e.currentTarget.value)} />
          <button class="nb-button nb-button--ink" type="button" onClick={add} disabled={busy !== null && busy !== "add"} aria-disabled={busy === "add"} aria-busy={busy === "add"}>
            {busy === "add" ? <><Spin />{t["busy.passkey"]}</> : <><Icon name="passkey" />{t["passkey.add"]}</>}
          </button>
        </div>
      )}
      {list && list.length >= LIMIT && <p class="muted small">{fmt(t["passkey.full"], { max: LIMIT })}</p>}
      {err && <p class="error" role="alert">{err}</p>}

      {supported && list && list.length > 0 && (
        <div class="card card--flat stack" data-testid="rotate">
          <h3>{t["passkey.rotate.title"]}</h3>
          <p>{t["passkey.rotate.body"]}</p>
          {list.length > 1 && (
            <fieldset class="stack-sm" aria-describedby="rotate-keep-note" disabled={busy !== null}>
              <legend class="strong">{t["passkey.rotate.keep"]}</legend>
              <p id="rotate-keep-note" class="small">{t["passkey.rotate.keepNote"]}</p>
              {list.map((p) => (
                <label class="check">
                  <input type="checkbox" checked={keep.includes(p.id)}
                    onChange={(e) => setKeep(e.currentTarget.checked ? [...keep, p.id] : keep.filter((id) => id !== p.id))} />
                  <span>{p.label || t["passkey.unnamed"]} <span class="muted small">{fmt(t["passkey.added"], { date: formatDate(locale, p.created_on) })}</span></span>
                </label>
              ))}
            </fieldset>
          )}
          <button class="nb-button" type="button" onClick={rotate} disabled={busy !== null && busy !== "rotate"} aria-disabled={busy === "rotate"} aria-busy={busy === "rotate"}>
            {busy === "rotate" ? <><Spin />{t["busy.passkey"]}</> : <><Icon name="passkey" />{t["passkey.rotate.submit"]}</>}
          </button>
        </div>
      )}
    </div>
  );
}
