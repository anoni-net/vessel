import { useEffect, useState } from "preact/hooks";
import { ApiError, type DnsFilter, type InboxMessage, type Me, type Passkey, type UsageMonths, api, last, wordsOf } from "../api.ts";
import { useCtx } from "../context.ts";
import { formatDate } from "../format.ts";
import { HTML_LANG, errorText, fmt } from "../i18n/index.ts";
import { useInboxCount } from "../inbox-state.ts";
import { navigate } from "../router.ts";
import { setSignedIn } from "../session.ts";
import { forgetAllKeys, keysHeld } from "../kept-keys.ts";
import { Months, monthsSince } from "./months.tsx";
import { Invites } from "./invites.tsx";
import { MatrixCode } from "./matrix-code.tsx";
import { GroupView } from "./group-view.tsx";
import { Passkeys } from "./passkeys.tsx";
import { AccountNumber } from "./redeem.tsx";
import { Busy, SkLine, Spin } from "./skeleton.tsx";
import { focusHeading } from "../focus.ts";
import { announce } from "../announce.ts";
import { passkeysSupported } from "../passkey.ts";
import { useReverify } from "./reverify.tsx";
import { Icon } from "../icons.tsx";

/** Links shown on the signed-in pages. `leader`: the account leads a group, so its page is among them. */
export function AccountNav({ leader = false }: { leader?: boolean }) {
  const { t, href, path } = useCtx();
  const [leaving, setLeaving] = useState(false);
  const [failed, setFailed] = useState(false);
  const logout = async () => {
    if (leaving) return;
    // signing out clears the keys this browser holds; say so first, the reports cannot be opened here afterwards
    const held = keysHeld();
    const warning = held.reports && held.leader ? t["nav.logoutKeys.both"] : held.reports ? t["nav.logoutKeys.report"]
      : held.leader ? t["nav.logoutKeys.leader"] : "";
    if (warning && !window.confirm(warning)) return;
    setLeaving(true);
    setFailed(false);
    try {
      await api.logout();
    } catch (x) {
      // only the server can clear the session cookie; until it answers, this browser stays signed in, and the next
      // person at a shared computer would land in this account. An already ended session needs nothing more.
      if (!(x instanceof ApiError && x.code === "signed_out")) {
        setFailed(true);
        setLeaving(false);
        return;
      }
    }
    forgetAllKeys();
    setSignedIn(false);
    navigate(href("/"));
  };
  // the page shown is marked, for the eye and for screen readers; adding or inspecting a device is under the devices
  const count = useInboxCount();
  const fresh = count.messages + count.notes;
  const link = (to: string, label: string, under = false) => {
    const current = under ? path.startsWith(to) : path === to;
    return (
      <a href={href(to)} class={current ? "is-current" : undefined} aria-current={current ? "page" : undefined}>
        {label}
        {/* what is new in the inbox; the inbox page itself has just read it */}
        {to === "/inbox/" && fresh > 0 && path !== "/inbox/" && (
          <span class="nav-count" data-testid="inbox-count">
            <span aria-hidden="true">{fresh}</span><span class="sr-only">{fmt(t["nav.inboxNew"], { n: fresh })}</span>
          </span>
        )}
      </a>
    );
  };
  return (
    <>
      {/* the pages on the left, as tabs over a line; signing out, an action and not a page, apart on the right */}
      <div class="account-bar">
        <nav class="subnav" aria-label={t["nav.account"]}>
          {link("/devices/", t["nav.devices"], true)}
          {link("/account/", t["nav.account"])}
          {(leader || last.me?.group?.role === "leader") && link("/group/", t["nav.group"])}
          {link("/inbox/", t["nav.inbox"])}
        </nav>
        <button class="link-button account-bar__logout" type="button" onClick={logout} aria-disabled={leaving} aria-busy={leaving}>
          {leaving ? <Spin /> : <Icon name="logout" />}{t[leaving ? "busy.logout" : "nav.logout"]}
        </button>
      </div>
      {failed && <p class="error" role="alert">{t["nav.logoutFailed"]}</p>}
      {count.messages > 0 && path !== "/inbox/" && <InboxBanner unread={count.messages} />}
    </>
  );
}

/**
 * Announcements not read yet, at the top of every signed-in page until the inbox is opened: the newest one's title,
 * and how many more. Notes about the account show only in the count; the pages they are about say them already.
 */
function InboxBanner({ unread }: { unread: number }) {
  const { t, href, locale } = useCtx();
  const [newest, setNewest] = useState<InboxMessage | null>(null);
  useEffect(() => {
    api.inbox().then((box) => setNewest(box.messages.find((m) => m.unread) ?? null)).catch(() => undefined);
  }, [unread]);
  if (!newest) return null;
  const [lang, words] = wordsOf(newest.texts, locale);
  return (
    <p class="card card--tint card--flat inbox-banner" data-testid="inbox-banner">
      {/* one run of text: the card lays its children out as a column */}
      <span>
        <span class="strong">{t["inbox.banner"]}</span>
        <a href={href("/inbox/")} lang={lang === locale ? undefined : HTML_LANG[lang]}>{words.title}</a>
        {unread > 1 && fmt(t["inbox.bannerMore"], { n: unread - 1 })}
      </span>
    </p>
  );
}

/**
 * The strongest DNS filter on the devices, from the list the devices page already loaded; malware (the default)
 * when it has not. The monthly record's skeleton takes the shape this filter gives the rows.
 */
function filterGuess(): DnsFilter {
  const list = last.devices;
  if (!list) return "malware";
  return list.some((d) => d.dns_filter === "ads") ? "ads" : list.some((d) => d.dns_filter === "malware") ? "malware" : "none";
}

export function Account() {
  const { t, href, locale } = useCtx();
  const [me, setMe] = useState<Me | null>(last.me ?? null);
  // undefined while loading, null if the passkeys failed to load (the rest of the page still works)
  const [passkeys, setPasskeys] = useState<Passkey[] | null | undefined>(last.passkeys);
  // likewise for the monthly record
  const [months, setMonths] = useState<UsageMonths | null | undefined>(last.months);
  const [sure, setSure] = useState(false);
  const [err, setErr] = useState("");
  const [deleting, setDeleting] = useState(false);
  // a number just replaced with a passkey: shown on its own, once, then back to the account page
  const [newNumber, setNewNumber] = useState("");
  // adding or removing a passkey and deleting the account may first ask the person to confirm it is them
  const { guard, dialog } = useReverify(!!passkeys?.length && passkeysSupported());

  useEffect(() => {
    api.passkeys().then(setPasskeys).catch(() => setPasskeys(null));
    api.usageMonths().then(setMonths).catch(() => setMonths(null));
    api.me().then(setMe).catch((x) => {
      if (x instanceof ApiError && x.code === "signed_out") {
        setSignedIn(false);
        navigate(href("/login/"), true);
      }
      else setErr(errorText(t, x instanceof ApiError ? x.code : "unknown"));
    });
  }, []);

  const remove = async () => {
    if (deleting) return;
    setDeleting(true);
    try {
      await guard(() => api.deleteAccount());
      // the reports went with the account; their keys do not stay in this browser
      forgetAllKeys();
      // the header and the home page no longer offer "My devices", and the home page says it is done
      setSignedIn(false);
      announce(t["account.deleted"]);
      navigate(href("/"));
    } catch (x) {
      setErr(errorText(t, x instanceof ApiError ? x.code : "unknown"));
      setDeleting(false);
    }
  };

  if (newNumber) return <AccountNumber number={newNumber} rotated onContinue={() => { setNewNumber(""); focusHeading(); }} />;
  if (err && !me) return <section class="wrap narrow"><p class="error" role="alert">{err}</p></section>;
  // The page keeps its final layout while loading: the words are there from the start, and only what comes
  // from the server (the dates, the monthly record, the passkeys) is grey until it arrives, then eases in.
  const loading = !me || months === undefined || passkeys === undefined;
  const day = (iso: string | null | undefined) => (iso ? formatDate(locale, iso) : "-");
  return (
    <section class="wrap narrow stack account-page" aria-busy={loading}>
      <AccountNav leader={me?.group?.role === "leader"} />
      <h1>{t["account.title"]}</h1>
      <dl class="facts">
        <dt>{t["account.created"]}</dt>
        <dd>{me ? <span class="appear">{day(me.created_on)}</span> : <SkLine w="short" />}</dd>
        <dt>{t["account.lastLogin"]}</dt>
        <dd>{me ? <span class="appear">{day(me.last_login_on)}</span> : <SkLine w="short" />}</dd>
      </dl>
      {/* on a wide screen two columns, the record and the invites beside the passkeys (styles.css, .account-cols) */}
      <div class="account-cols">
        <div class="account-col">
          <Months data={months} rows={monthsSince(me?.created_on)} guess={filterGuess()} />
          <Invites />
          <MatrixCode />
          <GroupView me={me} />
        </div>
        <div class="account-col">
          <Passkeys initial={passkeys} guard={guard} onNewNumber={(n) => {
            setNewNumber(n);
            window.scrollTo(0, 0);
            // some may have gone with the old number
            api.passkeys().then(setPasskeys).catch(() => setPasskeys(null));
          }} />
        </div>
      </div>
      <div class="account-section account-delete">
        <div class="card card--warn card--flat stack">
          <h2>{t["account.deleteTitle"]}</h2>
          <p>{t["account.deleteBody"]}</p>
          <label class="check">
            <input type="checkbox" checked={sure} onChange={(e) => setSure(e.currentTarget.checked)} />
            {t["account.deleteCheck"]}
          </label>
          {err && <p class="error" role="alert">{err}</p>}
          <button class="nb-button nb-button--danger" type="button" disabled={!sure} aria-disabled={deleting} aria-busy={deleting} onClick={remove}>
            {deleting ? <><Spin />{t["busy.delete"]}</> : t["account.deleteSubmit"]}
          </button>
        </div>
      </div>
      {loading && <Busy />}
      {dialog}
    </section>
  );
}
