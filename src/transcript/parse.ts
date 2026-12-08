// Turns a pasted or uploaded transcript into a list of turns.
//
// Supported formats (one turn per line):
//   Speaker: what they said
//   [00:01:23] Speaker: what they said      (timestamps are optional)
//   00:01:23 Speaker: what they said
//   CSV with columns speaker,text  (and optionally time)
//
// A line without "Speaker:" is treated as a continuation of the previous turn.

export type Turn = {
  index: number; // position in the conversation, starting at 0
  speaker: string;
  text: string;
  time?: string; // the timestamp as written in the file, if there was one
};

const TIME = String.raw`\[?(\d{1,2}:\d{2}(?::\d{2})?(?:[.,]\d+)?)\]?`;
// Optional timestamp, then a speaker name of up to 40 characters, then a colon.
const LINE = new RegExp(String.raw`^\s*(?:${TIME}\s*[-–]?\s*)?([^:\[\]]{1,40}?)\s*:\s+(.*)$`);

export function parseTranscript(raw: string): Turn[] {
  const text = raw.replace(/^﻿/, ""); // remove a byte-order mark some editors add
  if (looksLikeCsv(text)) return parseCsv(text);

  const turns: Turn[] = [];
  for (const line of text.split(/\r?\n/)) {
    if (!line.trim()) continue;
    const m = LINE.exec(line);
    if (m) {
      const [, time, speaker, said] = m;
      turns.push({ index: turns.length, speaker: speaker.trim(), text: said.trim(), time });
    } else if (turns.length > 0) {
      turns[turns.length - 1].text += " " + line.trim();
    }
  }
  return turns.filter((t) => t.text.length > 0).map((t, i) => ({ ...t, index: i }));
}

// ---- CSV ----

function looksLikeCsv(text: string): boolean {
  const header = text.split(/\r?\n/, 1)[0].toLowerCase();
  const cols = splitCsvLine(header).map((c) => c.trim());
  return cols.includes("speaker") && (cols.includes("text") || cols.includes("utterance"));
}

function parseCsv(text: string): Turn[] {
  const rows = splitCsvRows(text);
  const header = rows[0].map((c) => c.trim().toLowerCase());
  const s = header.indexOf("speaker");
  const t = header.includes("text") ? header.indexOf("text") : header.indexOf("utterance");
  const time = ["time", "timestamp", "start"].map((n) => header.indexOf(n)).find((i) => i >= 0);
  const turns: Turn[] = [];
  for (const row of rows.slice(1)) {
    const said = (row[t] ?? "").trim();
    if (!said) continue;
    turns.push({
      index: turns.length,
      speaker: (row[s] ?? "").trim() || "Unknown",
      text: said,
      time: time !== undefined ? row[time]?.trim() || undefined : undefined,
    });
  }
  return turns;
}

// Splits CSV text into rows of cells, handling quotes ("a, b") and quoted newlines.
function splitCsvRows(text: string): string[][] {
  const rows: string[][] = [];
  let row: string[] = [];
  let cell = "";
  let quoted = false;
  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    if (quoted) {
      if (c === '"' && text[i + 1] === '"') { cell += '"'; i++; }
      else if (c === '"') quoted = false;
      else cell += c;
    } else if (c === '"') quoted = true;
    else if (c === ",") { row.push(cell); cell = ""; }
    else if (c === "\n" || c === "\r") {
      if (c === "\r" && text[i + 1] === "\n") i++;
      row.push(cell); cell = "";
      if (row.some((x) => x.trim())) rows.push(row);
      row = [];
    } else cell += c;
  }
  row.push(cell);
  if (row.some((x) => x.trim())) rows.push(row);
  return rows;
}

function splitCsvLine(line: string): string[] {
  return splitCsvRows(line)[0] ?? [];
}

// The model was trained with the two previous turns as context,
// joined with " </s> " (the separator token DistilRoBERTa uses).
export function contextFor(turns: Turn[], i: number, size = 2): string {
  return turns.slice(Math.max(0, i - size), i).map((t) => t.text).join(" </s> ");
}
