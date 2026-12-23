import { useCtx } from "../context.ts";
import { fmt } from "../i18n/index.ts";

// The research inspection's pilot, for anyone (toomore/anoni-net-ws#559): who is invited, what the research report
// gives back, why the pilot, the steps and what to know before agreeing. What is kept, who reads it and ending early
// say what the inspection page's consent says, in its own words (inspect.research.*), so the two cannot part. The
// numbers follow api/app/policy.py: a page rendered ahead of time cannot ask for them, nor for whether places are
// left, which the inspection page says when someone asks for one.
const DAYS = 7; // INSPECT_DAYS and INSPECT_REPORT_DAYS
const RESEARCH_DAYS = 30; // RESEARCH_REPORT_DAYS
const GET = ["1", "2", "3", "4"] as const;
const STEPS = ["1", "2", "3", "4", "5"] as const;

export function Research() {
  const { t, href } = useCtx();
  return (
    <section class="wrap narrow stack research-recruit">
      <h1>{t["researchPage.title"]}</h1>
      <p class="lead">{t["researchPage.lead"]}</p>
      <p class="card card--tint card--flat" data-testid="research-slots">{t["researchPage.slots"]}</p>
      <div class="actions">
        <a class="nb-button nb-button--primary" href={href("/devices/")}>{t["home.devices"]}</a>
        <a class="nb-button" href={href("/sample-report/research/")}>{t["sample.start.research"]}</a>
      </div>
      {/* the page is public: someone without an account yet is told how to get one, and when they can join */}
      <div class="stack" data-testid="research-no-account">
        <p>{t["researchPage.noAccount"]}</p>
        <p class="small"><a href={href("/pickup/")}>{t["pickup.title"]}</a> · <a href={href("/redeem/")}>{t["home.invite"]}</a></p>
      </div>

      <h2 id="research-get">{t["researchPage.get.title"]}</h2>
      <p>{t["researchPage.get.lead"]}</p>
      <ul>
        {GET.map((n) => <li>{t[`researchPage.get.${n}`]}</li>)}
      </ul>

      <h2 id="research-why">{t["researchPage.why.title"]}</h2>
      <p>{t["researchPage.why.1"]}</p>
      <p>{t["researchPage.why.2"]}</p>

      <h2 id="research-steps">{t["researchPage.steps.title"]}</h2>
      <ol data-testid="research-steps">
        {STEPS.map((n) => <li>{t[`researchPage.steps.${n}`]}</li>)}
      </ol>
      <p class="small"><a href={href("/feedback/?from=research")}>{t["feedback.link"]}</a></p>

      <h2 id="research-before">{t["researchPage.before.title"]}</h2>
      <p>{t["inspect.research.collect.sealed"]}</p>
      <p>{t["inspect.research.collect.plain"]}</p>
      <dl class="spec" data-testid="research-terms">
        <dt>{t["inspect.research.kept"]}</dt><dd>{fmt(t["inspect.research.keptValue"], { days: RESEARCH_DAYS })}</dd>
        <dt>{t["inspect.research.readers"]}</dt><dd>{t["inspect.compare.readers.research"]}</dd>
        <dt>{t["inspect.handling.stop"]}</dt><dd>{fmt(t["inspect.research.stopValue"], { days: DAYS })}</dd>
      </dl>
      <p class="small"><a href={href("/inspection/")}>{t["method.link"]}</a></p>
      <p class="small"><a href={href("/privacy/#research")}>{t["sampleResearch.start.privacy"]}</a></p>
      <div class="actions">
        <a class="nb-button nb-button--primary" href={href("/devices/")}>{t["home.devices"]}</a>
      </div>
    </section>
  );
}
