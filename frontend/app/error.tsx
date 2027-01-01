"use client";
// Something on a screen failed to draw. The book is kept on the device or in the shop's account, so the way back is always here.
export default function ScreenError({ reset }: { error: Error; reset: () => void }) {
  return (
    <main className="not-found">
      <h1 className="page-title">This screen didn&apos;t open properly</h1>
      <p className="secondary">Your saved records are safe. Try again, or go back to Chat.</p>
      <div className="confirm-bar">
        <button type="button" className="btn btn-primary" onClick={reset}>Try again</button>
        <a href="/" className="btn btn-secondary">Go to Chat</a>
      </div>
    </main>
  );
}
