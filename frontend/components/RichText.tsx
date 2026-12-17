import { ReactNode } from "react";

/**
 * Safe renderer for AI replies: paragraphs, "- " bullets, "1." steps, **bold** and links.
 * Builds React elements only (no dangerouslySetInnerHTML), so AI text can never inject HTML.
 */
export default function RichText({ text }: { text: string }) {
  const blocks: ReactNode[] = [];
  let items: string[] = [];
  let ordered = false;

  const flush = () => {
    if (!items.length) return;
    const children = items.map((item, i) => <li key={i}>{inline(item)}</li>);
    blocks.push(ordered ? <ol key={blocks.length}>{children}</ol> : <ul key={blocks.length}>{children}</ul>);
    items = [];
  };

  for (const line of text.split("\n")) {
    const bullet = line.match(/^\s*[-*•]\s+(.*)$/);
    const step = line.match(/^\s*\d+[.)]\s+(.*)$/);
    if (bullet || step) {
      const isOrdered = Boolean(step);
      if (items.length && isOrdered !== ordered) flush();
      ordered = isOrdered;
      items.push((bullet ?? step)![1]);
    } else {
      flush();
      if (line.trim()) blocks.push(<p key={blocks.length}>{inline(line)}</p>);
    }
  }
  flush();
  return <div className="rich">{blocks}</div>;
}

function inline(text: string): ReactNode[] {
  return text.split(/(\*\*[^*]+\*\*|https?:\/\/[^\s)]+)/g).map((part, i) => {
    if (/^\*\*[^*]+\*\*$/.test(part)) return <strong key={i}>{part.slice(2, -2)}</strong>;
    if (/^https?:\/\//.test(part)) {
      return <a key={i} href={part} target="_blank" rel="noopener noreferrer nofollow">{part}</a>;
    }
    return part;
  });
}
