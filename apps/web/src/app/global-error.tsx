"use client";

import "./globals.css";
import "./status-page.css";

// Replaces the root layout, so it carries its own html and body.
export default function GlobalError({ reset }: { reset: () => void }) {
  return (
    <html lang="en">
      <body>
        <main className="status-page">
          <div className="status-card">
            <p className="eyebrow">Lumen</p>
            <h1>Lumen could not start</h1>
            <p>
              An unexpected problem stopped the application from loading.
              Nothing was changed. Try again; if it continues, contact the
              person who runs this lab workspace.
            </p>
            <button className="button" onClick={() => reset()}>
              Try again
            </button>
          </div>
        </main>
      </body>
    </html>
  );
}
