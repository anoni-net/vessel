// Built with `vite build --ssr` and run by scripts/prerender.mjs: the HTML of every page, before any script runs.
import { renderToString } from "preact-render-to-string";
import { App } from "./app.tsx";
export { ROUTE_PATHS } from "./app.tsx";
import { preloadBrief } from "./pages/brief.tsx";
import { preloadResearchSample } from "./pages/sample-research.tsx";
import { preloadLegal } from "./pages/simple.tsx";
import { LOCALES, PREFIX, type Locale } from "./i18n/index.ts";

export { HTML_LANG, messagesOf } from "./i18n/index.ts";
export { PRIVATE_PAGES, PUBLIC_PAGES, SITE, headTags, titleOf, urlOf } from "./seo.ts";
export { BUILT, REV, REV_URL } from "./rev.ts";
export { CLEARNET, ONION_SITE } from "./site.ts";
export { LOCALES, PREFIX };

export async function renderPage(locale: Locale, path: string): Promise<string> {
  await Promise.all([preloadLegal(locale, path), preloadResearchSample(locale, path), preloadBrief(locale, path)]);
  return renderToString(<App url={PREFIX[locale] + path} />);
}
