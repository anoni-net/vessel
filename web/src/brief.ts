// The brief for organisations that may take over after an inspection, or work with us on it (toomore/anoni-net-ws#582):
// one file per language in brief/, loaded with the page (pages/brief.tsx). It is public, like all of this repository:
// nothing about who we are talking to, amounts of money, or how many people use Vessel goes in it.

/** A short name and what it says. */
export type Pair = readonly [title: string, body: string];

export interface Brief {
  first: { kicker: string; title: string; lead: string; steps: readonly [Pair, Pair, Pair]; foot: string };
  situations: { title: string; lead: string; cards: readonly Pair[]; not: { title: string; items: readonly Pair[] } };
  process: { title: string; lead: string; path: readonly [Pair, Pair, Pair, Pair, Pair]; research: Pair; notes: readonly string[] };
  access: { title: string; lead: string; head: readonly string[]; rows: readonly (readonly string[])[]; foot: string };
  limits: { title: string; lead: string; lists: readonly { title: string; items: readonly string[] }[]; foot: string };
  sample: { title: string; lead: string; item: string; rows: readonly Pair[]; foot: string; link: string };
  progress: { title: string; lead: string; rows: readonly Pair[]; ongoing: { title: string; items: readonly string[] } };
  next: { title: string; lead: string; steps: readonly [Pair, Pair, Pair]; ask: string; asks: readonly Pair[]; contact: string; method: string };
}
