import { site, type Lang } from "@/lib/strings";

/** The whole product in one scroll: seven loose chits (how a shop keeps its day) lift off the board and
 *  land as tidy rows in three columns that total themselves. The markup is the finished page, so without
 *  motion it is simply readable; Motion.tsx scatters the chits and brings them in.
 *  Every figure is the demo shop's book: 36,000 + 32,500 + 27,000 = 95,500 (tested in the backend). */
export function Chits({ lang = "hi" }: { lang?: Lang }) {
  const c = site(lang).chits;
  return (
    <section className="chits" aria-labelledby="chits-title">
      <div className="chits-pin">
        <div className="wrap chits-in">
          <div className="chits-heads">
            <p className="h-lg chits-before">{c.before}</p>
            <h2 id="chits-title" className="h-lg chits-after">{c.after}</h2>
          </div>
          <div className="chits-cols">
            {c.cols.map((col) => (
              <div key={col.head} className={`chits-col cat-edge-${col.cat}`}>
                <h3 className="chits-head">{col.head}</h3>
                <p className="chits-total" data-to={col.total} data-pre={col.pre} data-post={col.post}>{col.pre}{col.total.toLocaleString("en-IN")}{col.post}</p>
                <ul>
                  {col.rows.map((r) => (
                    <li key={r.name} className="chit">
                      <span className="chit-row"><span>{r.name}</span><strong>{r.value}</strong></span>
                      <span className="chit-note chalk-text" aria-hidden="true">{r.note}</span>
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </div>
          <p className="chits-end">{c.end}</p>
        </div>
      </div>
    </section>
  );
}
