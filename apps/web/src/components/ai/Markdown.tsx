import { Viz } from "../coach/visuals/Viz";
import { parseBlocks, parseInline } from "./logic";

function Inline({ text }: { text: string }) {
  return <>{parseInline(text).map((s, i) => (s.bold ? <strong key={i}>{s.text}</strong> : <span key={i}>{s.text}</span>))}</>;
}

/** Zeigt Antworttext sicher an (nur Absätze, Listen, fett; nie HTML). */
export function Markdown({ text }: { text: string }) {
  return (
    <div className="space-y-2 break-words text-sm leading-relaxed">
      {parseBlocks(text).map((b, i) =>
        b.kind === "viz" ? <Viz key={i} id={b.id} />
        : b.kind === "p" ? <p key={i} className="whitespace-pre-line"><Inline text={b.text} /></p>
        : b.kind === "ul" ? <ul key={i} className="list-disc space-y-1 pl-5">{b.items.map((x, j) => <li key={j}><Inline text={x} /></li>)}</ul>
        : <ol key={i} className="list-decimal space-y-1 pl-5">{b.items.map((x, j) => <li key={j}><Inline text={x} /></li>)}</ol>)}
    </div>
  );
}
