import { browserDeclines, optedOut, setOptedOut, trackView } from "./analytics.ts";
import { LocaleContext, useCtx } from "./context.ts";
import { HTML_LANG, LANGUAGE_NAME, LANGUAGE_SHORT, LOCALES, type Locale, type MessageKey, PREFIX, messagesOf, splitLocale } from "./i18n/index.ts";
import { normalizePath } from "./pages.ts";
import { Account } from "./pages/account.tsx";
import { Brief } from "./pages/brief.tsx";
import { GroupPage } from "./pages/group.tsx";
import { Check } from "./pages/check.tsx";
import { Devices } from "./pages/devices.tsx";
import { Inspect } from "./pages/inspect.tsx";
import { Inbox } from "./pages/inbox.tsx";
import { Dns } from "./pages/dns.tsx";
import { DnsLists } from "./pages/dns-lists.tsx";
import { Faq } from "./pages/faq.tsx";
import { Feedback } from "./pages/feedback.tsx";
import { Home } from "./pages/home.tsx";
import { ForGroups } from "./pages/for-groups.tsx";
import { GroupApply } from "./pages/group-apply.tsx";
import { Learn } from "./pages/learn.tsx";
import { Method } from "./pages/method.tsx";
import { Login } from "./pages/login.tsx";
import { Pickup } from "./pages/pickup.tsx";
import { Redeem } from "./pages/redeem.tsx";
import { SampleReport } from "./pages/sample-report.tsx";
import { SampleResearch } from "./pages/sample-research.tsx";
import { Research } from "./pages/research.tsx";
import { StatusPage } from "./pages/status.tsx";
import { loadNewDevice, loadedNewDevice } from "./pages/lazy.ts";
import { NewDeviceSkeleton } from "./pages/skeleton.tsx";
import { Legal, NotFound, preloadLegal } from "./pages/simple.tsx";
import { focusHeading } from "./focus.ts";
import { hashText } from "./hash.ts";
import { usePath } from "./router.ts";
import { FAVICON, LOGO, LOGO_DARK } from "./images.ts";
import { BUILT, REV, REV_URL } from "./rev.ts";
import { titleOf } from "./seo.ts";
import { checkSession, looksSignedIn, useSignedIn } from "./session.ts";
import { CLEARNET, COMMUNITY_SITE, IS_ONION, ONION_HOST, ONION_SITE } from "./site.ts";
import { dismissHint, rememberLocale, suggestedLocale } from "./langpref.ts";
import { useEffect, useLayoutEffect, useRef, useState } from "preact/hooks";
import { BlockTitle } from "./pages/block-title.tsx";

// key generation and the QR code are only needed here, so they load with this page (see pages/lazy.ts)
function NewDevice() {
  const [Page, setPage] = useState(loadedNewDevice);
  useEffect(() => {
    if (!Page) loadNewDevice().then((p) => setPage(() => p));
  }, []);
  return Page ? <Page /> : <NewDeviceSkeleton />;
}

// Material Design Icons "translate" (Apache 2.0), the icon the news site uses for its language links
// the community's home page in the same language, and this service's code
const COMMUNITY: Record<Locale, string> = { "zh-TW": `${COMMUNITY_SITE}/`, "zh-CN": `${COMMUNITY_SITE}/zh-cn/`, en: `${COMMUNITY_SITE}/en/` };
const SOURCE = "https://github.com/anoni-net/vessel";

function TranslateIcon() {
  return (
    <svg class="icon" viewBox="0 0 24 24" width="1em" height="1em" fill="currentColor" aria-hidden="true" focusable="false">
      <path d="M12.87,15.07L10.33,12.56L10.36,12.53C12.1,10.59 13.34,8.36 14.07,6H17V4H10V2H8V4H1V6H12.17C11.5,7.92 10.44,9.75 9,11.35C8.07,10.32 7.3,9.19 6.69,8H4.69C5.42,9.63 6.42,11.17 7.67,12.56L2.58,17.58L4,19L9,14L12.11,17.11L12.87,15.07M18.5,10H16.5L12,22H14L15.12,19H19.87L21,22H23L18.5,10M15.88,17L17.5,12.67L19.12,17H15.88Z" />
    </svg>
  );
}

function StatsChoice() {
  const { t } = useCtx();
  const [off, setOff] = useState(optedOut());
  if (browserDeclines()) return <p class="footer-legal">{t["stats.note"]} {t["stats.declined"]}</p>;
  const toggle = () => {
    setOptedOut(!off);
    setOff(!off);
  };
  return (
    <p class="footer-legal">
      {t["stats.note"]} {off && <>{t["stats.stopped"]} </>}
      <button type="button" class="footer-toggle" onClick={toggle}>{off ? t["stats.resume"] : t["stats.stop"]}</button>
    </p>
  );
}

// The browser prefers another language the site has: offer it, written in that language (see langpref.ts).
// Shown after the first render, so the prerendered page stays the same for everyone.
function LangHint({ locale, path }: { locale: Locale; path: string }) {
  const [offer, setOffer] = useState<Locale | null>(null);
  useEffect(() => setOffer(suggestedLocale(locale)), [locale]);
  if (!offer) return null;
  const m = messagesOf(offer);
  return (
    <div class="lang-hint" lang={HTML_LANG[offer]} role="region" aria-label={m["lang.hint"]} data-testid="lang-hint">
      <div class="wrap lang-hint__inner">
        <span>{m["lang.hint"]}</span>
        <a class="strong" href={PREFIX[offer] + path} hreflang={HTML_LANG[offer]} onClick={() => rememberLocale(offer)}>
          {m["lang.hintSwitch"]}
        </a>
        <button type="button" class="link-button" onClick={() => { dismissHint(); setOffer(null); }}>{m["lang.hintClose"]}</button>
      </div>
    </div>
  );
}

// pages that need a session show their own account links instead of "sign in"
const SIGNED_IN = new Set(["/devices/", "/devices/new/", "/devices/inspect/", "/account/", "/group/", "/inbox/"]);

const ROUTES: Record<string, [MessageKey, () => preact.JSX.Element]> = {
  "/": ["home.title", () => <Home />],
  "/redeem/": ["redeem.title", () => <Redeem />],
  "/pickup/": ["pickup.title", () => <Pickup />],
  "/login/": ["login.title", () => <Login />],
  "/devices/": ["devices.title", () => <Devices />],
  "/devices/new/": ["new.title", () => <NewDevice />],
  "/devices/inspect/": ["inspect.title", () => <Inspect />],
  "/account/": ["account.title", () => <Account />],
  "/group/": ["group.title", () => <GroupPage />],
  "/inbox/": ["inbox.title", () => <Inbox />],
  "/faq/": ["faq.title", () => <Faq />],
  "/dns/": ["dns.title", () => <Dns />],
  "/dns/lists/": ["lists.title", () => <DnsLists />],
  "/check/": ["check.title", () => <Check />],
  "/learn/": ["learn.title", () => <Learn />],
  "/for-groups/": ["forGroups.title", () => <ForGroups />],
  "/for-groups/apply/": ["groupApply.title", () => <GroupApply />],
  "/inspection/": ["method.title", () => <Method />],
  "/inspection/brief/": ["brief.title", () => <Brief />],
  "/sample-report/": ["sample.title", () => <SampleReport />],
  "/sample-report/research/": ["sampleResearch.title", () => <SampleResearch />],
  "/research/": ["researchPage.title", () => <Research />],
  "/feedback/": ["feedback.title", () => <Feedback />],
  "/status/": ["status.title", () => <StatusPage />],
  "/terms/": ["terms.title", () => <Legal doc="terms" titleKey="terms.title" />],
  "/privacy/": ["privacy.title", () => <Legal doc="privacy" titleKey="privacy.title" />],
};

// scripts/prerender.mjs checks these against the page lists in seo.ts, since nginx serves only prerendered pages
export const ROUTE_PATHS = Object.keys(ROUTES);

/** `url` is the page to render when prerendering; in the browser the location decides. */
export function App({ url }: { url?: string } = {}) {
  const [locale, rest] = splitLocale(usePath(url));
  const t = messagesOf(locale);
  const path = normalizePath(rest);
  const route = ROUTES[path];
  const href = (p: string) => PREFIX[locale] + p;
  const signedIn = useSignedIn();
  // before the hydrated page is painted, so a hinted session shows its links at once
  useLayoutEffect(checkSession, []);
  // like the news site: the header and footer link to the same page in the other two languages
  const others = LOCALES.filter((l) => l !== locale);
  // the Chinese labels end in a full-width colon; the English one needs a space before the link
  const gap = locale === "en" ? " " : "";

  // after the page has rendered, so the title and path are the new page's
  useEffect(() => {
    if (route) trackView(path);
  }, [locale, path]);
  // a link followed inside the site swaps <main>: start at the new page's heading, or at the part the link points to
  // (the first page loads like any other, and the browser handles that)
  const shown = useRef(false);
  useEffect(() => {
    if (shown.current) focusHeading(hashText() || undefined);
    shown.current = true;
  }, [locale, path]);

  if (typeof document !== "undefined") {
    document.documentElement.lang = HTML_LANG[locale];
    document.title = titleOf(locale, path) ?? `${t["notFound.title"]} · Vessel`;
  }

  return (
    <LocaleContext.Provider value={{ locale, t, href, path }}>
      {/* the first stop for the keyboard, seen only when it has focus: past the header to the page */}
      <a class="skip-link" href="#main">{t["nav.skip"]}</a>
      {route && <LangHint locale={locale} path={path} />}
      <header class="site-header">
        <div class="wrap site-header__inner">
          {/* same as Gears and the news site: the anoni.net wordmark, a divider, then the product name */}
          <a class="brand" href={href("/")}>
            <picture>
              <source srcset={LOGO_DARK} media="(prefers-color-scheme: dark)" />
              <img class="brand__logo" src={LOGO} alt="anoni.net" width="116" height="28" />
            </picture>
            <span class="brand__product">Vessel</span>
          </a>
          <nav aria-label={t["nav.main"]} class="site-nav">
            <a class="site-nav__anchor" href={href("/#when")}>{t["nav.when"]}</a>
            <a class="site-nav__anchor" href={href("/#how")}>{t["nav.how"]}</a>
            <a class="site-nav__anchor" href={href("/faq/")}>{t["nav.faq"]}</a>
            <span class="site-header__langs" role="group" aria-label={t["lang.label"]}>
              <TranslateIcon />
              {others.map((l) => (
                // named by what it shows, "EN" (WCAG 2.5.3); the full name is the title, and the footer's links
                <a href={PREFIX[l] + path} hreflang={HTML_LANG[l]} lang={HTML_LANG[l]} title={LANGUAGE_NAME[l]}
                  onClick={() => rememberLocale(l)}>{LANGUAGE_SHORT[l]}</a>
              ))}
            </span>
            {!SIGNED_IN.has(path) && (looksSignedIn(signedIn)
              ? <a class="nb-button" href={href("/devices/")}>{t["nav.devices"]}</a>
              // not known yet: keep the space, show nothing (see session.ts)
              : <a class={`nb-button${signedIn === null ? " is-pending" : ""}`} href={href("/login/")}
                  aria-hidden={signedIn === null ? "true" : undefined} tabIndex={signedIn === null ? -1 : undefined}>
                  {t["nav.login"]}
                </a>)}
          </nav>
        </div>
      </header>
      <main class="site-main" id="main" key={path}>{route ? route[1]() : <NotFound />}</main>
      <footer class="site-footer">
        {/* a drawing's title block: a frame of cells, each with a short English field name above it (left out on the
            English pages, where the cell's own heading says the same, and hidden from screen readers, which read the
            heading) */}
        <div class="wrap">
          <div class="title-block">
            <div class="title-block__cell title-block__cell--project">
              {locale !== "en" && <span class="title-block__field" aria-hidden="true">PROJECT</span>}
              <a class="title-block__mark" href={href("/")} aria-label="Vessel"><BlockTitle plain /></a>
            </div>
            <div class="title-block__cell title-block__cell--by">
              {locale !== "en" && <span class="title-block__field" aria-hidden="true">BY</span>}
              <p class="footer-brand__tagline"><img src={FAVICON} alt="" width="20" height="20" />{t["footer.service"]}</p>
            </div>
            <nav aria-labelledby="footer-help" class="title-block__cell footer-group">
              {locale !== "en" && <span class="title-block__field" aria-hidden="true">HELP</span>}
              <p class="footer-heading" id="footer-help">{t["footer.help"]}</p>
              <ul class="plain footer-group__links">
                <li><a href={href("/learn/")}>{t["learn.title"]}</a></li>
                <li><a href={href("/faq/")}>{t["nav.faq"]}</a></li>
                <li><a href={href("/dns/")}>{t["dns.title"]}</a></li>
                <li><a href={href("/for-groups/")}>{t["forGroups.title"]}</a></li>
                <li><a href={href("/research/")}>{t["researchPage.title"]}</a></li>
              </ul>
            </nav>
            <nav aria-labelledby="footer-checks" class="title-block__cell footer-group">
              {locale !== "en" && <span class="title-block__field" aria-hidden="true">CHECK</span>}
              <p class="footer-heading" id="footer-checks">{t["footer.checks"]}</p>
              <ul class="plain footer-group__links">
                <li><a href={href("/check/")}>{t["check.title"]}</a></li>
                <li><a href={href("/status/")}>{t["status.title"]}</a></li>
                <li><a href={href("/sample-report/")}>{t["sample.title"]}</a></li>
                <li><a href={href("/feedback/?from=footer")}>{t["feedback.title"]}</a></li>
              </ul>
            </nav>
            <nav aria-labelledby="footer-about" class="title-block__cell title-block__cell--about footer-group footer-group--about">
              {locale !== "en" && <span class="title-block__field" aria-hidden="true">ABOUT</span>}
              <p class="footer-heading" id="footer-about">{t["footer.about"]}</p>
              <ul class="plain footer-group__links">
                <li><a href={COMMUNITY[locale]} target="_blank" rel="noopener">{t["footer.community"]}</a></li>
                <li><a href={href("/inspection/")}>{t["method.title"]}</a></li>
                <li><a href={SOURCE} target="_blank" rel="noopener">{t["footer.source"]}</a></li>
                {(["/terms/", "/privacy/"] as const).map((p) => {
                  // the text loads with the page; start when the pointer or focus gets to the link
                  const early = () => void preloadLegal(locale, p).catch(() => undefined);
                  return <li><a href={href(p)} onPointerEnter={early} onFocus={early}>{t[p === "/terms/" ? "terms.title" : "privacy.title"]}</a></li>;
                })}
              </ul>
            </nav>
            <div class="title-block__cell title-block__cell--rev">
              {locale !== "en" && <span class="title-block__field" aria-hidden="true">REV</span>}
              <p class="footer-heading">{t["footer.rev"]}</p>
              <p class="title-block__rev">
                {REV_URL ? <a href={REV_URL} target="_blank" rel="noopener">{REV}</a> : "dev"}
                <span class="title-block__rev-sep" aria-hidden="true"> · </span><time dateTime={BUILT}>{BUILT}</time>
              </p>
            </div>
            <nav class="title-block__cell title-block__cell--langs site-footer__langs" aria-label={t["lang.label"]}>
              {locale !== "en" && <span class="title-block__field" aria-hidden="true">LANGUAGES</span>}
              <span><TranslateIcon /> {t["lang.others"]}
                {others.map((l, i) => (
                  <>
                    {i > 0 && t["lang.sep"]}
                    <a href={PREFIX[l] + path} hreflang={HTML_LANG[l]} lang={HTML_LANG[l]} onClick={() => rememberLocale(l)}>{LANGUAGE_NAME[l]}</a>
                  </>
                ))}
              </span>
            </nav>
          </div>
          {/* the small print under the frame, like a drawing's notes */}
          <div class="title-block__notes">
            <StatsChoice />
            {/* the same page on the other site: the onion address for Tor Browser, and back to clearnet from the onion */}
            <p class="footer-legal footer-onion" data-testid="footer-onion">
              {IS_ONION
                ? <>{t["footer.clearnet"]}{gap}<a href={CLEARNET + PREFIX[locale] + path}>vessel.anoni.net</a></>
                : <>{t["footer.onion"]}{gap}<a href={ONION_SITE + PREFIX[locale] + path}>{`vessel.${ONION_HOST}`}</a></>}
            </p>
            <p class="footer-legal">
              {t["footer.trademarks"]} <a href="https://www.wireguard.com/" target="_blank" rel="noopener">wireguard.com</a>
            </p>
          </div>
        </div>
      </footer>
    </LocaleContext.Provider>
  );
}
