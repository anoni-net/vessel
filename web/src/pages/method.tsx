import { useCtx } from "../context.ts";
import type { MessageKey } from "../i18n/index.ts";
import { COMMUNITY_SITE, LOCALE_PATH } from "../site.ts";
import { InspectKinds } from "./inspect.tsx";
import { SectionHead } from "./section-head.tsx";

// How device inspection works, for someone deciding whether to trust it, or to work with us on it (toomore/anoni-net-ws#480,
// #535): where the data goes, who can read it at each place, what is checked and what cannot be seen. The home page and
// the consent keep to what a user needs at that moment; this is the one page with all of it. What the two kinds keep, who
// reads them and for how long is the consent's own table (inspect.tsx, InspectKinds), so the two cannot part. A change to
// what is collected or who reads it changes this page too.
const STEPS = ["1", "2", "3", "4"] as const;
const LISTS = ["1", "2", "3", "4"] as const;
const BEHAVIOUR = ["1", "2", "3", "4", "5"] as const;
const LIMITS = ["1", "2", "3", "4"] as const;
// api/app/policy.py: a page rendered ahead of time cannot ask for them
const DAYS = { days: 7, research: 30, account: 14 }; // INSPECT_REPORT_DAYS, RESEARCH_REPORT_DAYS, RESEARCH_ACCOUNT_DAYS

/**
 * Where the data goes: the device's connections down the left, the reports back up the right. In words and boxes, not a
 * drawing, so that it reads in order without sight, wraps in every language, and is a plain list from top to bottom on
 * a phone. Dashed is what only a research inspection does.
 */
function DataPath() {
  const { t } = useCtx();
  const box = (title: MessageKey, body: MessageKey, keep: MessageKey[] = []) => (
    <div class="flowmap__box">
      <p class="flowmap__title">{t[title]}</p>
      <p>{t[body]}</p>
      {keep.map((k) => <p class="flowmap__keep">{t[k]}</p>)}
    </div>
  );
  return (
    <figure class="hero-fig flowmap" data-testid="method-path">
      <ol class="plain flowmap__path">
        <li class="flowmap__device">{box("method.fig.device", "method.fig.device.body")}</li>
        <li class="flowmap__node">
          <p class="flowmap__by">{t["method.fig.by.vpn"]}</p>
          {box("forGroups.flowfig.node", "method.fig.node.body", ["method.fig.node.keep"])}
        </li>
        <li class="flowmap__host">
          <p class="flowmap__by">{t["method.fig.by.internal"]}</p>
          {box("method.fig.host", "method.fig.host.body", ["method.fig.host.normal", "method.fig.host.research"])}
        </li>
        <li class="flowmap__maintainer">
          <p class="flowmap__by flowmap__by--research">{t["method.fig.by.research"]}</p>
          {box("method.fig.maintainer", "method.fig.maintainer.body", ["method.fig.maintainer.keep"])}
        </li>
        <li class="flowmap__portal">
          {/* two ways in: side by side with where each comes from on a wide screen, said in words on a phone */}
          <p class="flowmap__by flowmap__by--in">
            <span class="flowmap__auto">{t["method.fig.by.auto"]} <span class="flowmap__from">{t["method.fig.by.autoFrom"]}</span></span>
            <span class="flowmap__report">{t["method.fig.by.report"]} <span class="flowmap__from">{t["method.fig.by.reportFrom"]}</span></span>
          </p>
          {box("method.fig.portal", "method.fig.portal.body", ["method.fig.portal.keep"])}
        </li>
        <li class="flowmap__browser">
          <p class="flowmap__by flowmap__by--back">{t["method.fig.by.sealed"]}</p>
          {box("method.fig.browser", "method.fig.browser.body", ["method.fig.browser.keep"])}
        </li>
      </ol>
      <figcaption>{t["method.fig.caption"]}</figcaption>
    </figure>
  );
}

export function Method() {
  const { t, href, locale } = useCtx();
  const points = (title: MessageKey, keys: MessageKey[]) => (
    <div>
      <h3 class="gi-split__title">{t[title]}</h3>
      <ul class="gi-points">{keys.map((k) => <li>{t[k]}</li>)}</ul>
    </div>
  );
  return (
    <>
      <section class="gi-band band band--tint">
        <div class="wrap">
          <h1>{t["method.title"]}</h1>
          <p class="lead method-lead">{t["method.lead"]}</p>
          <DataPath />
        </div>
      </section>

      <section id="steps" class="gi-band band">
        <div class="wrap">
          <SectionHead title={t["method.steps.title"]} en="4 steps" />
          <ol class="plain gi-flow gi-flow--4">
            {STEPS.map((n) => (
              <li>
                <span class="gi-flow__n" aria-hidden="true">{n}</span>
                <h3>{t[`method.steps.${n}.title`]}</h3>
                <p>{t[`method.steps.${n}.body`]}</p>
              </li>
            ))}
          </ol>
        </div>
      </section>

      <section id="kinds" class="gi-band band band--grey">
        <div class="wrap">
          <SectionHead title={t["method.kinds.title"]} en="2 kinds" />
          <InspectKinds days={DAYS} />
          <p class="method-after">{t["method.kinds.group"]} <a href={href("/for-groups/")}>{t["home.groups.link"]}</a></p>
          <p class="small method-links">
            <a href={href("/sample-report/")}>{t["sampleResearch.start.ordinary"]}</a>
            <a href={href("/sample-report/research/")}>{t["sample.start.research"]}</a>
          </p>
        </div>
      </section>

      <section id="checks" class="gi-band band">
        <div class="wrap">
          <SectionHead title={t["method.checks.title"]} en="Checks" />
          <div class="method-checks">
            {points("method.lists.title", LISTS.map((n) => `method.lists.${n}` as const))}
            {points("method.behaviour.title", BEHAVIOUR.map((n) => `method.behaviour.${n}` as const))}
            {points("method.limits.title", LIMITS.map((n) => `method.limits.${n}` as const))}
          </div>
          <p class="note">{t["method.limits.note"]}</p>
        </div>
      </section>

      <section id="together" class="gi-band band band--tint">
        <div class="wrap">
          <SectionHead title={t["method.together.title"]} en="Contact" />
          <p class="section-lead method-together">{t["method.together.body"]}</p>
          <div class="actions">
            <a class="nb-button nb-button--primary" href={`${COMMUNITY_SITE}${LOCALE_PATH[locale]}/contact/`} target="_blank" rel="noopener">{t["learn.contactLink"]}</a>
            <a class="nb-button" href={`${COMMUNITY_SITE}${LOCALE_PATH[locale]}/about/partners/`} target="_blank" rel="noopener">{t["method.together.partners"]}</a>
          </div>
          <p class="small method-links">
            <a href={href("/privacy/#inspection")}>{t["sample.start.privacy"]}</a>
          </p>
        </div>
      </section>
    </>
  );
}
