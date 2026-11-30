"use client";

import Link from "next/link";
import { LumenLogo } from "../components/lumen-logo";
import "./status-page.css";

export default function ErrorPage({ reset }: { reset: () => void }) {
  // The error and its digest are intentionally not rendered.
  return (
    <main className="status-page">
      <div className="status-card">
        <LumenLogo size={34} />
        <p className="eyebrow">Something went wrong</p>
        <h1>This page could not be shown</h1>
        <p>
          An unexpected problem stopped the page from loading. Your data was not
          changed. Try again, or return to the start page.
        </p>
        <div className="form-actions">
          <button className="button" onClick={() => reset()}>
            Try again
          </button>
          <Link className="button secondary" href="/">
            Back to Lumen
          </Link>
        </div>
      </div>
    </main>
  );
}
