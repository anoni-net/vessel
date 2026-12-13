import type { ComponentChildren } from "preact";
import { useEffect, useState } from "preact/hooks";
import { useCtx } from "../context.ts";
import type { Locale } from "../i18n/index.ts";
import type { Inline, ResearchBlock, ResearchItem, ResearchReport } from "../research-report.ts";
import { Busy, SkLine } from "./skeleton.tsx";

// What a research inspection's report reads like (toomore/anoni-net-ws#559), before anyone has one: a made-up phone,
// written to tools/research/REPORT.md, one file per language. Loaded with the page, and before the first render where
// the page is prerendered or opened, as the terms and privacy policy are. Every section says it is a sample, so that a
// screenshot of one does not pass for someone's report.
export const RESEARCH_SAMPLE_PATH = "/sample-report/research/";
const DOCS = import.meta.glob<{ default: ResearchReport }>("../research-sample/*.ts");
const loaded = new Map<Locale, ResearchReport>();
const keyOf = (locale: Locale) => `../research-sample/${locale}.ts`;

export async function preloadResearchSample(locale: Locale, path: string): Promise<void> {
  if (path !== RESEARCH_SAMPLE_PATH || loaded.has(locale)) return;
  const mod = await DOCS[keyOf(locale)]?.();
  if (mod) loaded.set(locale, mod.default);
}

export function SampleResearch() {
  const { t, href, locale } = useCtx();
  const [report, setReport] = useState<ResearchReport | null>(loaded.get(locale) ?? null);
  useEffect(() => {
    const ready = loaded.get(locale);
    if (ready) return setReport(ready);
    setReport(null);
    void preloadResearchSample(locale, RESEARCH_SAMPLE_PATH).then(() => setReport(loaded.get(locale) ?? null));
  }, [locale]);
  return (
    <section class="wrap narrow stack research-page">
      <h1>{t["sampleResearch.title"]}</h1>
      <p class="lead">{t["sampleResearch.lead"]}</p>
      <p class="card card--warn card--flat" data-testid="sample-fake">{t["sampleResearch.fake"]}</p>
      {report ? <ResearchReportView report={report} sample={t["sample.mark"]} /> : (
        <div class="stack" aria-busy="true">
          <div class="stack" aria-hidden="true"><SkLine w="mid" big /><SkLine /><SkLine /><SkLine w="long" /></div>
          <Busy />
        </div>
      )}
      <div class="card card--flat stack" data-testid="sample-start">
        <h2>{t["sampleResearch.start.title"]}</h2>
        <p>{t["sampleResearch.start.body"]}</p>
        <div class="actions">
          <a class="nb-button nb-button--primary" href={href("/devices/")}>{t["home.devices"]}</a>
          <a class="nb-button" href={href("/sample-report/")}>{t["sampleResearch.start.ordinary"]}</a>
        </div>
        <p class="small"><a href={href("/privacy/#research")}>{t["sampleResearch.start.privacy"]}</a></p>
      </div>
    </section>
  );
}

/**
 * A research report: who and when, the verdict, then its sections, each finding in its four labelled parts. `sample`:
 * the words that mark each section as made up.
 */
export function ResearchReportView({ report, sample }: { report: ResearchReport; sample?: string }) {
  const { t } = useCtx();
  // the sections, each with the blocks under its heading
  const sections: { h: string; id: string; blocks: Body[] }[] = [];
  for (const b of report.blocks) {
    if ("h" in b) sections.push({ h: b.h, id: b.id ?? `part-${sections.length + 1}`, blocks: [] });
    else sections.at(-1)?.blocks.push(b);
  }
  const mark = sample && <p class="sample-mark" data-testid="sample-mark">{sample}</p>;
  return (
    <article class="stack research-report" data-testid="research-report">
      <div class={`card card--flat stack research-head research-head--${report.verdict.kind}`}>
        {mark}
        <dl class="spec small">
          <dt>{t["researchReport.device"]}</dt><dd>{report.device}</dd>
          <dt>{t["researchReport.period"]}</dt><dd>{report.period}</dd>
          <dt>{t["researchReport.readOn"]}</dt><dd>{report.read_on}</dd>
        </dl>
        <p class="research-verdict" data-testid="research-verdict" data-state={report.verdict.kind}>
          <span class="research-verdict__label">{t["researchReport.verdict"]}</span>
          <strong>{report.verdict.label}</strong>
        </p>
      </div>
      <nav class="research-toc small" aria-label={t["researchReport.toc"]}>
        <p class="research-toc__title">{t["researchReport.toc"]}</p>
        <ul class="plain">{sections.map((s) => <li><a href={`#${s.id}`}>{s.h}</a></li>)}</ul>
      </nav>
      {sections.map((s) => (
        <section class="stack research-section" aria-labelledby={s.id}>
          <h2 id={s.id}>{s.h}</h2>
          {mark}
          {s.blocks.map((b) => <Block block={b} />)}
        </section>
      ))}
    </article>
  );
}

type Body = Exclude<ResearchBlock, { h: string }>;

function Block({ block }: { block: Body }) {
  if ("p" in block) return <p><Text text={block.p} /></p>;
  if ("ul" in block) return <ul class="research-list">{block.ul.map((x) => <li><Text text={x} /></li>)}</ul>;
  if ("table" in block) {
    const { head, rows } = block.table;
    return (
      <div class="table-wrap">
        {/* explicit roles: on phones the CSS makes the rows blocks, and browsers then drop the table's semantics */}
        <table role="table" class="research-table">
          <thead role="rowgroup"><tr role="row">{head.map((h) => <th role="columnheader" scope="col">{h}</th>)}</tr></thead>
          <tbody role="rowgroup">
            {rows.map((r) => (
              <tr role="row">
                <th role="rowheader" scope="row"><Text text={r[0]} /></th>
                {r.slice(1).map((c, i) => <td role="cell" class={AMOUNT.test(c) ? "research-table__amount" : undefined} data-label={head[i + 1]}><Text text={c} /></td>)}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    );
  }
  return <Item item={block.item} />;
}

function Item({ item }: { item: ResearchItem }) {
  const { t } = useCtx();
  const todo = Array.isArray(item.todo)
    ? <ul class="research-list">{item.todo.map((x) => <li><Text text={x} /></li>)}</ul>
    : <Text text={item.todo} />;
  return (
    <section class="card card--flat stack research-item" data-testid="research-item">
      <h3>{item.title}</h3>
      <dl class="research-parts">
        <dt>{t["researchReport.happened"]}</dt><dd><Text text={item.happened} /></dd>
        <dt>{t["researchReport.means"]}</dt><dd><Text text={item.means} /></dd>
        <dt>{t["researchReport.todo"]}</dt><dd>{todo}</dd>
        <dt class="research-parts__tech">{t["researchReport.tech"]}</dt><dd class="research-parts__tech"><Text text={item.tech} /></dd>
      </dl>
    </section>
  );
}

// a size or a count, kept on one line: `640 MB`, `1,140`
const AMOUNT = /^[\d.,]+(\s?[A-Za-z]{1,2})?$/;

const MARKS = /(`[^`]+`|\*\*[^*]+\*\*)/;

/** `code` and **bold**, nothing else: what a report says is never markup. */
function Text({ text }: { text: Inline }) {
  const out: ComponentChildren[] = [];
  text.split(MARKS).forEach((part, i) => {
    if (i % 2 === 0) out.push(part);
    else if (part.startsWith("`")) out.push(<code>{part.slice(1, -1)}</code>);
    else out.push(<strong>{part.slice(2, -2)}</strong>);
  });
  return <>{out}</>;
}
