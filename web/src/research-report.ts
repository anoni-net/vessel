/**
 * A research inspection's report (toomore/anoni-net-ws#535, #559) as data: the parts tools/research/REPORT.md asks
 * for, in the order it gives them. The maintainers write one as JSON of this shape, check and seal it with
 * tools/research/research.py, and the inspection page opens it in the person's browser; the sample page
 * (/sample-report/research/) shows a made-up one. Text is plain, with `code` and **bold** only, so nothing in a report
 * can add markup or links to the page. research.py's `check` takes the same shape as `readResearchReport` here.
 */
export type Inline = string;

/**
 * One finding, in REPORT.md's parts: what happened, what it means, what you can do, and the evidence. `before`: what to
 * know before doing anything about it, for a finding someone else may notice being dealt with (a threat always has it).
 */
export interface ResearchItem {
  title: string;
  happened: Inline;
  means: Inline;
  before?: Inline;
  todo: Inline | Inline[];
  tech: Inline;
}

export type ResearchBlock =
  | { h: string; id?: string }
  | { p: Inline }
  | { ul: Inline[] }
  | { table: { head: string[]; rows: Inline[][] } }
  | { item: ResearchItem };

export interface ResearchReport {
  device: string;
  /** the inspection's dates and when the report was written, as the reader's language writes them */
  period: string;
  read_on: string;
  verdict: { kind: "clean" | "check" | "threat"; label: string };
  blocks: ResearchBlock[];
}

/** A section's id, for its link in the contents: a few lower-case letters, digits and dashes. */
export const SECTION_ID = /^[a-z][a-z0-9-]{0,31}$/;
const TEXT_MAX = 8000;
const LIST_MAX = 2000;

const isText = (x: unknown): x is string => typeof x === "string" && x.length <= TEXT_MAX;
const isTexts = (x: unknown): x is string[] => Array.isArray(x) && x.length <= LIST_MAX && x.every(isText);
const keysAre = (x: object, keys: string[], optional: string[] = []) =>
  Object.keys(x).every((k) => keys.includes(k) || optional.includes(k)) && keys.every((k) => k in x);

function isBlock(b: unknown): b is ResearchBlock {
  if (!b || typeof b !== "object" || Array.isArray(b)) return false;
  const o = b as Record<string, unknown>;
  if ("h" in o) return keysAre(o, ["h"], ["id"]) && isText(o.h) && (o.id === undefined || (typeof o.id === "string" && SECTION_ID.test(o.id)));
  if ("p" in o) return keysAre(o, ["p"]) && isText(o.p);
  if ("ul" in o) return keysAre(o, ["ul"]) && isTexts(o.ul);
  if ("table" in o) {
    const t = o.table as Record<string, unknown> | null;
    return keysAre(o, ["table"]) && !!t && typeof t === "object" && keysAre(t, ["head", "rows"]) && isTexts(t.head)
      && (t.head as string[]).length > 0 && Array.isArray(t.rows) && t.rows.length <= LIST_MAX
      && t.rows.every((r) => isTexts(r) && r.length === (t.head as string[]).length);
  }
  if ("item" in o) {
    const i = o.item as Record<string, unknown> | null;
    return keysAre(o, ["item"]) && !!i && typeof i === "object" && keysAre(i, ["title", "happened", "means", "todo", "tech"], ["before"])
      && (i.before === undefined || isText(i.before)) && isText(i.title) && isText(i.happened) && isText(i.means) && isText(i.tech) && (isText(i.todo) || isTexts(i.todo));
  }
  return false;
}

/** The report, where what was opened has its shape; null where it does not, so that the page never draws half of one. */
export function readResearchReport(x: unknown): ResearchReport | null {
  if (!x || typeof x !== "object" || Array.isArray(x)) return null;
  const o = x as Record<string, unknown>;
  const v = o.verdict as Record<string, unknown> | null;
  const ok = keysAre(o, ["device", "period", "read_on", "verdict", "blocks"]) && isText(o.device) && isText(o.period)
    && isText(o.read_on) && !!v && typeof v === "object" && keysAre(v, ["kind", "label"])
    && (v.kind === "clean" || v.kind === "check" || v.kind === "threat") && isText(v.label)
    && Array.isArray(o.blocks) && o.blocks.length <= LIST_MAX && o.blocks.every(isBlock)
    && o.blocks.length > 0 && "h" in (o.blocks[0] as object);
  return ok ? (o as unknown as ResearchReport) : null;
}
