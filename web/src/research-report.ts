/**
 * A research inspection's report (toomore/anoni-net-ws#535, #559) as data: the parts tools/research/REPORT.md asks
 * for, in the order it gives them. Only the sample page (/sample-report/research/) shows one so far; how a delivered
 * report is sealed and sent is still open. Text is plain, with `code` and **bold** only, so nothing in a report can
 * add markup or links to the page.
 */
export type Inline = string;

/** One finding, in REPORT.md's four parts: what happened, what it means, what you can do, and the evidence. */
export interface ResearchItem {
  title: string;
  happened: Inline;
  means: Inline;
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
