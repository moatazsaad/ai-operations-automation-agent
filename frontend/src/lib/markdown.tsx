// A deliberately small Markdown renderer for agent answers: headings,
// paragraphs, lists, tables, rules, **bold**, *italic* and `code`.
//
// It builds React elements and never sets innerHTML, so model output is
// always rendered as text - a model that writes <script> gets the literal
// characters on screen. Anything it doesn't recognise falls through as a
// plain paragraph, so nothing the agent says is ever dropped. That is the
// reason this isn't a Markdown library: no new dependency, no HTML path.
import { Fragment, type ReactNode } from "react";

type Block =
  | { kind: "heading"; level: number; text: string }
  | { kind: "paragraph"; text: string }
  | { kind: "list"; ordered: boolean; items: string[] }
  | { kind: "table"; header: string[]; rows: string[][] }
  | { kind: "rule" };

const TABLE_ROW = /^\s*\|.*\|\s*$/;
const TABLE_SEPARATOR = /^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$/;
const BULLET = /^\s*[-*+]\s+(.*)$/;
const NUMBERED = /^\s*\d+[.)]\s+(.*)$/;
const HEADING = /^(#{1,4})\s+(.*)$/;

function splitRow(line: string): string[] {
  return line
    .trim()
    .replace(/^\|/, "")
    .replace(/\|$/, "")
    .split("|")
    .map((cell) => cell.trim());
}

export function parseMarkdown(source: string): Block[] {
  const lines = source.replace(/\r\n/g, "\n").split("\n");
  const blocks: Block[] = [];
  let i = 0;

  while (i < lines.length) {
    const line = lines[i];

    if (!line.trim()) {
      i += 1;
      continue;
    }

    const heading = line.match(HEADING);
    if (heading) {
      blocks.push({ kind: "heading", level: heading[1].length, text: heading[2] });
      i += 1;
      continue;
    }

    if (/^\s*([-*_])\s*\1\s*\1[\s\-*_]*$/.test(line)) {
      blocks.push({ kind: "rule" });
      i += 1;
      continue;
    }

    if (TABLE_ROW.test(line) && i + 1 < lines.length && TABLE_SEPARATOR.test(lines[i + 1])) {
      const header = splitRow(line);
      const rows: string[][] = [];
      i += 2;
      while (i < lines.length && TABLE_ROW.test(lines[i])) {
        rows.push(splitRow(lines[i]));
        i += 1;
      }
      blocks.push({ kind: "table", header, rows });
      continue;
    }

    const bullet = line.match(BULLET);
    const numbered = line.match(NUMBERED);
    if (bullet || numbered) {
      const ordered = Boolean(numbered && !bullet);
      const pattern = ordered ? NUMBERED : BULLET;
      const items: string[] = [];
      while (i < lines.length) {
        const match = lines[i].match(pattern);
        if (match) {
          items.push(match[1]);
          i += 1;
        } else if (lines[i].trim() && /^\s{2,}/.test(lines[i]) && items.length) {
          // An indented continuation line belongs to the previous item.
          items[items.length - 1] += ` ${lines[i].trim()}`;
          i += 1;
        } else {
          break;
        }
      }
      blocks.push({ kind: "list", ordered, items });
      continue;
    }

    // A paragraph runs until a blank line or the start of another block.
    const text: string[] = [line.trim()];
    i += 1;
    while (
      i < lines.length &&
      lines[i].trim() &&
      !HEADING.test(lines[i]) &&
      !BULLET.test(lines[i]) &&
      !NUMBERED.test(lines[i]) &&
      !TABLE_ROW.test(lines[i])
    ) {
      text.push(lines[i].trim());
      i += 1;
    }
    blocks.push({ kind: "paragraph", text: text.join(" ") });
  }

  return blocks;
}

// Inline spans: `code`, **bold**, *italic* / _italic_. Unmatched markers are
// left as literal text.
export function renderInline(text: string): ReactNode[] {
  const out: ReactNode[] = [];
  const pattern = /(`[^`]+`|\*\*[^*]+\*\*|__[^_]+__|\*[^*\s][^*]*\*|_[^_\s][^_]*_)/g;
  let last = 0;
  let key = 0;
  for (const match of text.matchAll(pattern)) {
    const index = match.index ?? 0;
    if (index > last) out.push(text.slice(last, index));
    const token = match[0];
    if (token.startsWith("`")) {
      out.push(
        <code key={key++} className="rounded bg-muted px-1 py-0.5 font-mono text-[0.85em]">
          {token.slice(1, -1)}
        </code>
      );
    } else if (token.startsWith("**") || token.startsWith("__")) {
      out.push(
        <strong key={key++} className="font-semibold text-foreground">
          {token.slice(2, -2)}
        </strong>
      );
    } else {
      out.push(<em key={key++}>{token.slice(1, -1)}</em>);
    }
    last = index + token.length;
  }
  if (last < text.length) out.push(text.slice(last));
  return out;
}

// Right-align a column when every non-empty cell in it is a number, money
// or percentage - the way a finance table reads.
function numericColumns(header: string[], rows: string[][]): boolean[] {
  return header.map((_, col) => {
    const cells = rows.map((r) => r[col] ?? "").filter((c) => c !== "");
    return cells.length > 0 && cells.every((c) => /^[-+$€£]?\s?[\d,]+(\.\d+)?\s?%?$/.test(c.replace(/\*/g, "")));
  });
}

export function Markdown({ source }: { source: string }) {
  const blocks = parseMarkdown(source);

  return (
    <div className="space-y-3 text-[0.9375rem] leading-relaxed text-foreground/90">
      {blocks.map((block, index) => {
        switch (block.kind) {
          case "heading":
            return (
              <p key={index} className="pt-1 text-sm font-semibold text-foreground">
                {renderInline(block.text)}
              </p>
            );
          case "rule":
            return <hr key={index} className="border-hairline" />;
          case "list": {
            const ListTag = block.ordered ? "ol" : "ul";
            return (
              <ListTag
                key={index}
                className={`space-y-1 pl-5 marker:text-muted-foreground ${block.ordered ? "list-decimal" : "list-disc"}`}
              >
                {block.items.map((item, j) => (
                  <li key={j}>{renderInline(item)}</li>
                ))}
              </ListTag>
            );
          }
          case "table": {
            const numeric = numericColumns(block.header, block.rows);
            return (
              // Focusable, so a keyboard user can scroll a wide table.
              <div
                key={index}
                role="region"
                aria-label="Table"
                tabIndex={0}
                className="scrollbar-thin overflow-x-auto rounded-lg border border-hairline focus-visible:-outline-offset-2"
              >
                <table className="w-full text-left text-xs">
                  <thead className="bg-sunken">
                    <tr>
                      {block.header.map((cell, j) => (
                        <th
                          key={j}
                          scope="col"
                          className={`whitespace-nowrap px-2.5 py-1.5 font-medium text-muted-foreground ${numeric[j] ? "text-right" : ""}`}
                        >
                          {renderInline(cell)}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {block.rows.map((row, r) => (
                      <tr key={r} className="border-t border-hairline">
                        {block.header.map((_, j) => (
                          <td key={j} className={`px-2.5 py-1.5 align-top ${numeric[j] ? "tabular text-right whitespace-nowrap" : "min-w-[8rem]"}`}>
                            {renderInline(row[j] ?? "")}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            );
          }
          default:
            return (
              <p key={index}>
                <Fragment>{renderInline(block.text)}</Fragment>
              </p>
            );
        }
      })}
    </div>
  );
}
