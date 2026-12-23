import { useEffect, useLayoutEffect, useRef, useState } from "preact/hooks";
import type { Brief as Text, Pair } from "../brief.ts";
import { useCtx } from "../context.ts";
import { type Locale, fmt } from "../i18n/index.ts";
import { Busy, SkLine } from "./skeleton.tsx";

// The brief on device inspection for organisations that may work with us (toomore/anoni-net-ws#582): a link to send
// them, not in any menu and kept out of search, yet public like the rest of the site. One page three ways: read from
// top to bottom, shown a slide at a time in a meeting, and printed or saved as a PDF, a slide to a page.
export const BRIEF_PATH = "/inspection/brief/";
const DOCS = import.meta.glob<{ default: Text }>("../brief/*.ts");
const loaded = new Map<Locale, Text>();

/** Before the first render where the page is prerendered or opened, as the terms and privacy policy are. */
export async function preloadBrief(locale: Locale, path: string): Promise<void> {
  if (path !== BRIEF_PATH || loaded.has(locale)) return;
  const mod = await DOCS[`../brief/${locale}.ts`]?.();
  if (mod) loaded.set(locale, mod.default);
}

const code = (text: string) => text.split("`").map((part, i) => (i % 2 ? <code>{part}</code> : part));

function Boxes({ of, kind }: { of: readonly Pair[]; kind: string }) {
  return (
    <ol class={`plain brief__boxes brief__boxes--${kind}`}>
      {of.map(([title, body]) => <li class="brief__box"><h3>{title}</h3><p>{body}</p></li>)}
    </ol>
  );
}

function slides(b: Text, href: (p: string) => string) {
  const head = (s: { title: string; lead: string }) => <><h2>{s.title}</h2><p class="brief__lead">{s.lead}</p></>;
  return [
    <div class="brief__cover">
      <div>
        <p class="brief__kicker">{b.first.kicker}</p>
        <h1>{b.first.title}</h1>
        <p class="brief__lead">{b.first.lead}</p>
      </div>
      <Boxes of={b.first.steps} kind="down" />
      <p class="brief__foot">{b.first.foot}</p>
    </div>,
    <>
      {head(b.situations)}
      <ul class="plain brief__cards">{b.situations.cards.map(([title, body]) => <li class="brief__box"><h3>{title}</h3><p>{body}</p></li>)}</ul>
      <div class="brief__not">
        <h3>{b.situations.not.title}</h3>
        <dl class="brief__nots">{b.situations.not.items.map(([k, v]) => <div><dt>{k}</dt><dd>{v}</dd></div>)}</dl>
      </div>
    </>,
    <>
      {head(b.process)}
      <div class="brief__flow">
        <Boxes of={b.process.path} kind="across" />
        {/* down from the analysis host and back up to the portal: dashed, as only a research inspection goes this way */}
        <span class="brief__down" aria-hidden="true" /><span class="brief__up" aria-hidden="true" />
        <div class="brief__box brief__box--research"><h3>{b.process.research[0]}</h3><p>{b.process.research[1]}</p></div>
        <ul class="brief__notes">{b.process.notes.map((n) => <li>{n}</li>)}</ul>
      </div>
    </>,
    <>
      {head(b.access)}
      {/* explicit roles: on phones the CSS makes the rows blocks, and browsers then drop the table's semantics */}
      <table role="table" class="brief__table">
        <thead role="rowgroup"><tr role="row">{b.access.head.map((h) => <th role="columnheader" scope="col">{h}</th>)}</tr></thead>
        <tbody role="rowgroup">
          {b.access.rows.map(([where, ...cells]) => (
            <tr role="row">
              <th role="rowheader" scope="row">{where}</th>
              {cells.map((c, i) => <td role="cell" data-label={b.access.head[i + 1]}>{c}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
      <p class="brief__foot">{b.access.foot}</p>
    </>,
    <>
      {head(b.limits)}
      <div class="brief__lists">
        {b.limits.lists.map((l) => <div><h3>{l.title}</h3><ul>{l.items.map((i) => <li>{i}</li>)}</ul></div>)}
      </div>
      <p class="brief__foot">{b.limits.foot}</p>
    </>,
    <>
      {head(b.sample)}
      <div class="brief__sample">
        <h3>{b.sample.item}</h3>
        <dl class="brief__rows">{b.sample.rows.map(([k, v]) => <div><dt>{k}</dt><dd>{code(v)}</dd></div>)}</dl>
      </div>
      <p class="brief__foot">{b.sample.foot} <a href={href("/sample-report/research/")}>{b.sample.link}</a></p>
    </>,
    <>
      {head(b.progress)}
      <dl class="brief__rows brief__rows--big">{b.progress.rows.map(([k, v]) => <div><dt>{k}</dt><dd>{v}</dd></div>)}</dl>
      <div class="brief__not brief__not--plain"><h3>{b.progress.ongoing.title}</h3><ul>{b.progress.ongoing.items.map((i) => <li>{i}</li>)}</ul></div>
    </>,
    <>
      {head(b.next)}
      <Boxes of={b.next.steps} kind="three" />
      <h3 class="brief__ask">{b.next.ask}</h3>
      <dl class="brief__asks">{b.next.asks.map(([k, v]) => <div><dt>{k}</dt><dd>{v}</dd></div>)}</dl>
      <p class="brief__foot">
        {b.next.contact} <a href="mailto:whisper@anoni.net">whisper@anoni.net</a> · <a href={href("/inspection/")}>{b.next.method}</a>
      </p>
    </>,
  ];
}

export function Brief() {
  const { t, href, locale } = useCtx();
  const [text, setText] = useState<Text | null>(loaded.get(locale) ?? null);
  // the slide shown on its own, or null while the page is read from top to bottom
  const [at, setAt] = useState<number | null>(null);
  const root = useRef<HTMLDivElement>(null);
  const start = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    const ready = loaded.get(locale);
    if (ready) return setText(ready);
    setText(null);
    void preloadBrief(locale, BRIEF_PATH).then(() => setText(loaded.get(locale) ?? null));
  }, [locale]);

  const all = text ? slides(text, href) : [];
  const last = all.length - 1;
  const showing = at !== null;
  const go = (n: number) => setAt((i) => (i === null ? i : Math.min(last, Math.max(0, n))));
  const leave = () => {
    setAt(null);
    if (document.fullscreenElement) void document.exitFullscreen().catch(() => undefined);
    requestAnimationFrame(() => start.current?.focus());
  };
  const present = () => {
    // from the slide being read, not always the first
    const tops = [...root.current!.querySelectorAll(".brief__slide")].map((s) => Math.abs(s.getBoundingClientRect().top));
    setAt(tops.indexOf(Math.min(...tops)));
    // an iPhone has no full screen for a page; the slide still fills the window
    void root.current!.requestFullscreen?.().catch(() => undefined);
    requestAnimationFrame(() => root.current?.focus());
  };

  useEffect(() => {
    if (!showing) return;
    // nothing behind the slide can be reached while it covers the page
    const behind = [...document.querySelectorAll<HTMLElement>(".site-header, .site-footer, .skip-link, .lang-hint")];
    for (const e of behind) e.inert = true;
    const key = (e: KeyboardEvent) => {
      if (e.altKey || e.ctrlKey || e.metaKey) return;
      const onControl = (e.target as Element).closest?.("a, button");
      if (e.key === "Escape") leave();
      else if (["ArrowRight", "ArrowDown", "PageDown"].includes(e.key) || (e.key === " " && !onControl)) setAt((i) => Math.min(last, i! + 1));
      else if (["ArrowLeft", "ArrowUp", "PageUp"].includes(e.key)) setAt((i) => Math.max(0, i! - 1));
      else if (e.key === "Home") setAt(0);
      else if (e.key === "End") setAt(last);
      else return;
      e.preventDefault();
    };
    // Esc ends full screen without telling the page's keys
    const screen = () => { if (!document.fullscreenElement) setAt(null); };
    addEventListener("keydown", key);
    document.addEventListener("fullscreenchange", screen);
    return () => {
      for (const e of behind) e.inert = false;
      removeEventListener("keydown", key);
      document.removeEventListener("fullscreenchange", screen);
    };
  }, [showing, last]);

  // The system's own fonts set the text, and some are wider than others: a slide that comes out taller than the window
  // is set smaller, a little at a time, before it is painted.
  useLayoutEffect(() => {
    const slide = root.current?.querySelector<HTMLElement>(".brief__slide--on");
    if (at === null || !slide) return;
    const fit = () => {
      const screen_ = root.current!;
      slide.style.fontSize = "";
      const size = parseFloat(getComputedStyle(slide).fontSize);
      for (let scale = 0.97; screen_.scrollHeight > screen_.clientHeight && scale > 0.6; scale -= 0.03) slide.style.fontSize = `${size * scale}px`;
    };
    fit();
    addEventListener("resize", fit);
    return () => {
      removeEventListener("resize", fit);
      slide.style.fontSize = "";
    };
  }, [at, text]);

  if (!text) {
    return (
      <section class="wrap narrow stack" aria-busy="true">
        <h1>{t["brief.title"]}</h1>
        <div class="stack" aria-hidden="true"><SkLine w="mid" big /><SkLine /><SkLine w="long" /></div>
        <Busy />
      </section>
    );
  }
  return (
    <div ref={root} class={`brief${showing ? " brief--show" : ""}`} tabIndex={-1} data-testid="brief">
      <div class="wrap brief__bar">
        <button ref={start} type="button" class="nb-button brief__present" onClick={present}>{t["brief.present"]}</button>
        <button type="button" class="nb-button" onClick={() => print()}>{t["brief.print"]}</button>
      </div>
      {all.map((slide, i) => (
        <section class={`brief__slide${i === 0 ? " brief__slide--first" : ""}${i === at ? " brief__slide--on" : ""}`} data-n={i + 1}>
          <div class="brief__page">{slide}</div>
        </section>
      ))}
      {showing && (
        <div class="brief__controls" role="group" aria-label={t["brief.controls"]}>
          <button type="button" onClick={() => go(at! - 1)} disabled={at === 0}>{t["brief.prev"]}</button>
          <span role="status">{fmt(t["brief.at"], { n: at! + 1, total: all.length })}</span>
          <button type="button" onClick={() => go(at! + 1)} disabled={at === last}>{t["brief.next"]}</button>
          <button type="button" onClick={leave}>{t["brief.exit"]}</button>
        </div>
      )}
    </div>
  );
}
