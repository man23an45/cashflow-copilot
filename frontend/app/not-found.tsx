import Link from "next/link";

// A wrong or old link inside the app: one line and the way back.
export default function NotFound() {
  return (
    <main className="not-found">
      <h1 className="page-title">This page isn&apos;t here</h1>
      <p className="secondary">The link may be old or mistyped. Your records are safe.</p>
      <Link href="/" className="btn btn-primary">Go to Chat</Link>
    </main>
  );
}
