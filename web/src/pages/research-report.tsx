import type { ComponentChildren } from "preact";
import { useCtx } from "../context.ts";
import type { Inline, ResearchBlock, ResearchItem, ResearchReport } from "../research-report.ts";

// A research report as the page draws it: the sample one (sample-research.tsx) and a person's own, opened on the
// inspection page (inspect.tsx). What it says comes from the report, written by the maintainers: only `code` and
// **bold** are taken from it, nothing that could be markup.

/**
 * A research report: who and when, the verdict, then its sections, each finding in its four labelled parts. `sample`:
 * the words that mark each section as made up.
 */
export function ResearchReportView({ report, sample, prefix = "" }: { report: ResearchReport; sample?: string; prefix?: string }) {
  const { t } = useCtx();
  // the sections, each with the blocks under its heading
  const sections: { h: string; id: string; blocks: Body[] }[] = [];
  for (const b of report.blocks) {
    // a section's id is the report's, after `prefix` (the inspection page has ids of its own); one used twice is numbered
    if ("h" in b) {
      const id = `${prefix}${b.id ?? `part-${sections.length + 1}`}`;
      sections.push({ h: b.h, id: sections.some((s) => s.id === id) ? `${id}-${sections.length + 1}` : id, blocks: [] });
    }
    else sections.at(-1)?.blocks.push(b);
  }
  const mark = sample && <p class="sample-mark" data-testid="sample-mark">{sample}</p>;
  return (
    <article class={`stack research-report${sample ? " research-report--sample" : ""}`} data-testid="research-report">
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
        {item.before !== undefined && <>
          <dt class="research-parts__before">{t["researchReport.before"]}</dt>
          <dd class="research-parts__before" data-testid="research-before"><Text text={item.before} /></dd>
        </>}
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
