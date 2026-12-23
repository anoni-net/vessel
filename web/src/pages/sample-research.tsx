import { useEffect, useState } from "preact/hooks";
import { useCtx } from "../context.ts";
import type { Locale } from "../i18n/index.ts";
import type { ResearchReport } from "../research-report.ts";
import { ResearchReportView } from "./research-report.tsx";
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
        <p class="small"><a href={href("/research/")} data-testid="sample-research-recruit">{t["researchPage.more"]}</a></p>
        <p class="small"><a href={href("/inspection/")}>{t["method.link"]}</a></p>
        <p class="small"><a href={href("/privacy/#research")}>{t["sampleResearch.start.privacy"]}</a></p>
      </div>
    </section>
  );
}
