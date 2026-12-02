// A tiny, safe subset of markdown for chat bubbles: **bold** and line breaks. Nothing else is interpreted.
//
// The model's text is untrusted. This never produces HTML, links, images or anything tappable: it only splits text into
// plain runs, each flagged bold or not. Everything else the model typed (a link, a tag, a `#`) is shown as the plain
// text it is. A stray `**` that does not close is dropped, so no raw asterisks pile up in a bubble.

export type Run = { text: string; bold: boolean };

const BOLD = /\*\*([^*\n]+?)\*\*/g;

/** One line of text as runs. The runs joined back together are the line without its `**` markers. */
export function parseLine(line: string): Run[] {
  const runs: Run[] = [];
  let at = 0;
  for (const m of line.matchAll(BOLD)) {
    if (m.index > at) runs.push({ text: line.slice(at, m.index), bold: false });
    runs.push({ text: m[1], bold: true });
    at = m.index + m[0].length;
  }
  if (at < line.length) runs.push({ text: line.slice(at), bold: false });
  // an unmatched ** (the model cut off, or opened it and never closed it) is noise, not text
  return runs.map((r) => ({ ...r, text: r.text.replace(/\*\*/g, '') })).filter((r) => r.text !== '');
}

/** The text as lines of runs. Line breaks are kept exactly; a blank line stays a blank line. */
export function parseMarkdown(text: string): Run[][] {
  return text.replace(/\r\n?/g, '\n').split('\n').map(parseLine);
}

/** The text without the markers: for the screen reader label and for copying. */
export function plainMarkdown(text: string): string {
  return parseMarkdown(text)
    .map((runs) => runs.map((r) => r.text).join(''))
    .join('\n');
}
