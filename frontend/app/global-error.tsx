"use client";
import "./globals.css";

// The last resort, when even the page around the screens failed.
export default function GlobalError({ reset }: { error: Error; reset: () => void }) {
  return (
    <html lang="en-IN">
      <body>
        <main className="not-found">
          <h1 className="page-title">The app didn&apos;t open properly</h1>
          <p className="secondary">Your saved records are safe. Please try again.</p>
          <button type="button" className="btn btn-primary" onClick={reset}>Try again</button>
        </main>
      </body>
    </html>
  );
}
