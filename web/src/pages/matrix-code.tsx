import { useEffect, useRef, useState } from "preact/hooks";
import { ApiError, type MatrixCodeBlock, api } from "../api.ts";
import { useCtx } from "../context.ts";
import { formatDay } from "../format.ts";
import { errorText, fmt } from "../i18n/index.ts";
import { Spin } from "./skeleton.tsx";
import { focusLater } from "../focus.ts";
import { announce } from "../announce.ts";

// Element on the community's own site; its default server is im.anoni.net
const REGISTER = "https://matrix.anoni.net/#/register";

/**
 * The account page's Matrix registration code (api/app/matrix_codes.py): an account takes one code from the pool to
 * join the community's chat on im.anoni.net. The code is shown here once; the server deleted it as it sent it.
 */
export function MatrixCode() {
  const { t, locale } = useCtx();
  // undefined while loading, null if it failed
  const [reason, setReason] = useState<MatrixCodeBlock | null | undefined>(undefined);
  const [failed, setFailed] = useState(false);
  const [made, setMade] = useState<{ code: string; expires_at: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const [copied, setCopied] = useState(false);
  // no clipboard where the page is not a secure context (Onion Browser on iOS); the code is on screen to select
  const [canCopy, setCanCopy] = useState(true);
  const card = useRef<HTMLDivElement>(null);
  useEffect(() => {
    api.matrixCode()
      .then((s) => (s && "reason" in s ? setReason(s.reason) : setFailed(true)))
      .catch(() => setFailed(true));
    setCanCopy(typeof navigator.clipboard?.writeText === "function");
  }, []);

  // Not something anyone needs: while it loads, if it fails, and while codes are off (or for a group's accounts),
  // the page says nothing about it
  if (failed || reason === undefined || reason === "off") return null;

  const take = async () => {
    if (busy) return;
    setBusy(true);
    setErr("");
    try {
      const r = await api.takeMatrixCode();
      setMade(r);
      setReason("taken");
      setCopied(false);
      announce(t["matrix.madeNote"]);
      focusLater(() => card.current);
    } catch (x) {
      const code = x instanceof ApiError ? x.code : "unknown";
      // the server said why none can be taken (the last codes went a moment ago): say that in place of the button
      if (code.startsWith("matrix_code_")) setReason(code.slice("matrix_code_".length) as MatrixCodeBlock);
      else setErr(errorText(t, code));
    } finally {
      setBusy(false);
    }
  };
  const copy = async () => {
    if (!made) return;
    try {
      await navigator.clipboard.writeText(made.code);
      setCopied(true);
      announce(t["matrix.copied"]);
    } catch {
      /* clipboard can be blocked; the code is still on screen */
    }
  };

  return (
    <div class="stack account-section" data-testid="matrix-code">
      <h2>{t["matrix.title"]}</h2>
      <p>{t["matrix.body"]}</p>
      <div class="stack appear">
        {/* right after taking one, the code says enough; "already taken" waits for the next visit */}
        {reason && !made && (
          <p class="muted small" data-testid="matrix-code-wait">{t[`matrix.why.${reason}`]}</p>
        )}
        {made && (
          <div class="card card--flat stack invite-made" data-testid="matrix-code-made" ref={card}>
            <p class="small strong">{t["matrix.code"]}</p>
            <p class="mono number" data-testid="matrix-code-value">{made.code}</p>
            <p class="small">{t["matrix.how"]}</p>
            <div class="row invite-tools">
              <a class="nb-button nb-button--ink" href={REGISTER} target="_blank" rel="noopener noreferrer">{t["matrix.register"]}</a>
              {canCopy && <button class="nb-button" type="button" onClick={copy}>{copied ? t["matrix.copied"] : t["matrix.copy"]}</button>}
            </div>
            <p class="muted small">{fmt(t["matrix.once"], { date: formatDay(locale, made.expires_at) })}</p>
          </div>
        )}
        {reason === null && (
          <button class="nb-button nb-button--ink" type="button" onClick={take} aria-disabled={busy} aria-busy={busy}>
            {busy ? <><Spin />{t["busy.matrixCode"]}</> : t["matrix.take"]}
          </button>
        )}
      </div>
      {err && <p class="error" role="alert">{err}</p>}
    </div>
  );
}
