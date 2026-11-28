// Small presentation helpers.

import wrap from "word-wrap";

// A fixed marketing blurb shown on the empty-state of the repositories page. It is wrapped
// to a column width for the plain-text copy block. The input is this constant only — never
// a value from the user, a URL or the API — so the wrapper only ever sees trusted text.
const TAGLINE =
  "DevVault keeps your build and release pipelines in one place: repositories, builds and signed releases, with a clear history your whole team can audit.";

export function taglineLines(width = 48): string[] {
  return wrap(TAGLINE, { width, indent: "" }).split("\n");
}

// Short, human-friendly commit reference.
export function shortSha(sha: string): string {
  return sha.slice(0, 7);
}
