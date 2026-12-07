import React from "react";

function renderInline(text: string, keyPrefix: string): React.ReactNode[] {
  const parts: React.ReactNode[] = [];
  const tokenRegex = /(\*\*[^*]+\*\*|`[^`]+`)/g;
  let lastIndex = 0;
  let match: RegExpExecArray | null;
  let idx = 0;

  while ((match = tokenRegex.exec(text)) !== null) {
    if (match.index > lastIndex) {
      parts.push(text.slice(lastIndex, match.index));
    }
    const token = match[0];
    if (token.startsWith("**") && token.endsWith("**")) {
      parts.push(
        React.createElement(
          "strong",
          { key: `${keyPrefix}-b-${idx}` },
          token.slice(2, -2),
        ),
      );
    } else if (token.startsWith("`") && token.endsWith("`")) {
      parts.push(
        React.createElement(
          "code",
          { key: `${keyPrefix}-c-${idx}` },
          token.slice(1, -1),
        ),
      );
    }
    idx += 1;
    lastIndex = match.index + token.length;
  }

  if (lastIndex < text.length) {
    parts.push(text.slice(lastIndex));
  }
  return parts;
}

export function renderSafeMarkdown(markdown: string): React.ReactElement {
  const lines = markdown.replace(/\r\n/g, "\n").split("\n");
  const blocks: React.ReactNode[] = [];
  let i = 0;
  let blockKey = 0;

  while (i < lines.length) {
    const line = lines[i];

    if (!line.trim()) {
      i += 1;
      continue;
    }

    if (line.startsWith("```")) {
      const codeLines: string[] = [];
      i += 1;
      while (i < lines.length && !lines[i].startsWith("```")) {
        codeLines.push(lines[i]);
        i += 1;
      }
      i += 1;
      blocks.push(
        React.createElement(
          "pre",
          { key: `b-${blockKey++}`, className: "md-pre" },
          React.createElement("code", null, codeLines.join("\n")),
        ),
      );
      continue;
    }

    if (line.startsWith("### ")) {
      blocks.push(
        React.createElement(
          "h3",
          { key: `b-${blockKey++}` },
          renderInline(line.slice(4), `h3-${blockKey}`),
        ),
      );
      i += 1;
      continue;
    }

    if (line.startsWith("## ")) {
      blocks.push(
        React.createElement(
          "h2",
          { key: `b-${blockKey++}` },
          renderInline(line.slice(3), `h2-${blockKey}`),
        ),
      );
      i += 1;
      continue;
    }

    if (line.startsWith("# ")) {
      blocks.push(
        React.createElement(
          "h1",
          { key: `b-${blockKey++}` },
          renderInline(line.slice(2), `h1-${blockKey}`),
        ),
      );
      i += 1;
      continue;
    }

    if (line.startsWith("- ") || line.startsWith("* ")) {
      const items: React.ReactNode[] = [];
      while (
        i < lines.length &&
        (lines[i].startsWith("- ") || lines[i].startsWith("* "))
      ) {
        const itemText = lines[i].slice(2);
        items.push(
          React.createElement(
            "li",
            { key: `li-${i}` },
            renderInline(itemText, `li-${i}`),
          ),
        );
        i += 1;
      }
      blocks.push(
        React.createElement("ul", { key: `b-${blockKey++}` }, items),
      );
      continue;
    }

    const paraLines: string[] = [];
    while (
      i < lines.length &&
      lines[i].trim() !== "" &&
      !lines[i].startsWith("#") &&
      !lines[i].startsWith("- ") &&
      !lines[i].startsWith("* ") &&
      !lines[i].startsWith("```")
    ) {
      paraLines.push(lines[i]);
      i += 1;
    }
    blocks.push(
      React.createElement(
        "p",
        { key: `b-${blockKey++}` },
        renderInline(paraLines.join(" "), `p-${blockKey}`),
      ),
    );
  }

  return React.createElement("div", { className: "md-body" }, blocks);
}
