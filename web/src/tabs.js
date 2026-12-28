// The tabs in their order. The first is the entrance: a browser that has not been here before opens it.
export const TABS = [["about", "About"], ["runs", "Runs"], ["figure", "Figure"], ["results", "Results"], ["spectrum", "Spectrum"], ["mcmc", "MCMC"], ["latex", "LaTeX"]];

// The tab with this name, or the first one if there is none
export const known = (tab) => (TABS.some(([k]) => k === tab) ? tab : TABS[0][0]);
