/** Section label in curly braces: the braces are the visual system, the words are what's read. */
export function Brace({ children }: { children: React.ReactNode }) {
  return (
    <p className="brace" data-brace>
      <span className="brace-b" aria-hidden="true">{"{"}</span>
      <span className="brace-t">{children}</span>
      <span className="brace-b" aria-hidden="true">{"}"}</span>
    </p>
  );
}
