import type { Metadata } from "next";
import Link from "next/link";
import { LumenLogo } from "../components/lumen-logo";
import "./status-page.css";

export const metadata: Metadata = { title: "Page not found" };

export default function NotFound() {
  return (
    <main className="status-page">
      <div className="status-card">
        <LumenLogo size={34} />
        <p className="eyebrow">Error 404</p>
        <h1>This page does not exist</h1>
        <p>
          The address may have changed or been mistyped. Nothing in your
          workspace was affected.
        </p>
        <Link className="button" href="/">
          Back to Lumen
        </Link>
      </div>
    </main>
  );
}
