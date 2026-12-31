// A rupee figure in a list: the paise are there but quiet, so the rupees read first.
// The text itself is untouched ("₹95,500.00"), for copying, searching and screen readers.
export function Amount({ children: v }: { children: string }) {
  const m = v.match(/^(.*₹[\d,]+)(\.\d\d)$/);
  return m ? <>{m[1]}<span className="paise">{m[2]}</span></> : <>{v}</>;
}
