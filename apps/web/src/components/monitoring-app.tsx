"use client";

import Link from "next/link";
import { useState, type FormEvent } from "react";
import {
  Shield01Icon,
  ComputerIcon,
  Radar01Icon,
  Layers01Icon,
  Logout01Icon,
  RefreshIcon,
  ArrowRight01Icon,
} from "@hugeicons/core-free-icons";
import { SessionProvider, useSession } from "./session-provider";
import { Devices } from "./devices";
import { Visibility } from "./visibility";
import { Icon, Loading } from "./ui";

export default function MonitoringApp() {
  return (
    <SessionProvider>
      <SessionGate />
    </SessionProvider>
  );
}
function SessionGate() {
  const { session, state } = useSession();
  if (state.status === "ready") return <Workspace key={state.epoch} />;
  return (
    <main className="sign-in-layout">
      <section className="welcome-panel">
        <div className="brand-lockup">
          <span className="brand-mark">
            <Icon icon={Shield01Icon} size={38} />
          </span>
          <strong>MediGuard</strong>
        </div>
        <div className="welcome-copy">
          <p className="eyebrow">Agentless network monitoring</p>
          <h1>
            A clear view.
            <br />A considered response.
          </h1>
          <p>
            Review approved inventory and network configuration. Keep evidence,
            visibility and human decisions in focus.
          </p>
          <div className="network-figure" aria-hidden="true">
            <span>
              <Icon icon={ComputerIcon} size={44} />
            </span>
            <i />
            <span className="network-hub">
              <Icon icon={Shield01Icon} size={54} />
            </span>
            <i />
            <span>
              <Icon icon={Radar01Icon} size={44} />
            </span>
          </div>
        </div>
        <p className="welcome-footnote">
          Synthetic lab workspace · Metadata only · Human investigation
        </p>
      </section>
      <section className="sign-in-panel" aria-label="Workspace access">
        {state.status === "checking" ? (
          <div>
            <h2>Checking your session</h2>
            <Loading text="Verifying workspace access…" />
          </div>
        ) : state.status === "unavailable" ? (
          <div>
            <h2>Session unavailable</h2>
            <p role="alert">{state.message}</p>
            <div className="form-actions">
              <button className="button" onClick={() => void session.refresh()}>
                Check session again
              </button>
              <button className="button secondary" onClick={session.showSignIn}>
                Sign in
              </button>
            </div>
          </div>
        ) : (
          <Login />
        )}
        <Link className="design-link" href="/prototype.html">
          Explore the design preview <Icon icon={ArrowRight01Icon} size={17} />
        </Link>
      </section>
    </main>
  );
}
function Login() {
  const { session, state } = useSession();
  const [sending, setSending] = useState(false);
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (sending) return;
    const form = event.currentTarget;
    const data = new FormData(form);
    setSending(true);
    try {
      await session.login({
        tenant_slug: String(data.get("workspace")).trim(),
        username: String(data.get("username")).trim(),
        password: String(data.get("password")),
      });
    } finally {
      form.reset();
      setSending(false);
    }
  }
  return (
    <form className="sign-in-form" onSubmit={submit}>
      <p className="eyebrow">Welcome to MediGuard</p>
      <h2>Sign in to your workspace</h2>
      <p>Use the account provided by your lab administrator.</p>
      {state.message && (
        <p className="form-notice" role="status">
          {state.message}
        </p>
      )}
      <label>
        Workspace
        <input
          name="workspace"
          autoComplete="organization"
          placeholder="synthetic-lab"
          pattern={"[a-z][a-z0-9\\-]*"}
          minLength={2}
          maxLength={63}
          required
          spellCheck={false}
        />
      </label>
      <label>
        Username
        <input
          name="username"
          autoComplete="username"
          required
          maxLength={254}
          pattern="[a-z0-9][a-z0-9_.@+\-]*"
          spellCheck={false}
        />
      </label>
      <label>
        Password
        <input
          name="password"
          type="password"
          autoComplete="current-password"
          required
          maxLength={512}
        />
      </label>
      <button className="button sign-in-button" disabled={sending}>
        {sending ? "Signing in…" : "Sign in"}
        <Icon icon={ArrowRight01Icon} size={20} />
      </button>
      <p className="small">
        Synthetic lab data only. MediGuard supports investigation of network
        metadata and does not establish clinical condition.
      </p>
    </form>
  );
}
function Workspace() {
  const { session, state } = useSession();
  const [view, setView] = useState<"devices" | "sensors" | "segments">(
    "devices",
  );
  const choices = [
    { id: "devices" as const, label: "Devices", icon: ComputerIcon },
    { id: "sensors" as const, label: "Sensors", icon: Radar01Icon },
    { id: "segments" as const, label: "Capture segments", icon: Layers01Icon },
  ];
  return (
    <div className="workspace">
      <a className="skip-link" href="#main-content">
        Skip to main content
      </a>
      <aside className="sidebar">
        <div className="brand-lockup">
          <span className="brand-mark">
            <Icon icon={Shield01Icon} size={30} />
          </span>
          <strong>MediGuard</strong>
        </div>
        <div className="workspace-label">
          <span className="status-dot" />
          Synthetic lab
        </div>
        <p className="nav-heading">Workspace</p>
        <nav aria-label="Main navigation">
          {choices.map((item) => (
            <button
              key={item.id}
              aria-current={view === item.id ? "page" : undefined}
              onClick={() => setView(item.id)}
            >
              <Icon icon={item.icon} size={24} />
              {item.label}
            </button>
          ))}
        </nav>
        <div className="sidebar-footer">
          <div className="sidebar-caveat">
            <Icon icon={Shield01Icon} size={30} />
            <strong>Evidence for human review</strong>
            <p>Capture coverage and device availability are unverified.</p>
          </div>
          <Link href="/prototype.html">Design preview ↗</Link>
        </div>
      </aside>
      <div className="workspace-body">
        <header className="topbar">
          <span>
            Workspace <span className="muted">/</span>{" "}
            <strong>{choices.find((item) => item.id === view)?.label}</strong>
          </span>
          <div className="account-controls">
            <div className="account-name">
              <strong>{state.user?.display_name}</strong>
              <small>{state.user?.role}</small>
            </div>
            <button
              className="icon-button"
              aria-label="Verify session again"
              title="Verify session again"
              onClick={() => void session.refresh()}
            >
              <Icon icon={RefreshIcon} size={21} />
            </button>
            <button
              className="button secondary sign-out"
              onClick={() => void session.logout()}
            >
              <Icon icon={Logout01Icon} size={19} />
              Sign out
            </button>
          </div>
        </header>
        <main id="main-content" className="main-content" tabIndex={-1}>
          {view === "devices" ? (
            <Devices />
          ) : (
            <Visibility key={view} segments={view === "segments"} />
          )}
        </main>
        <footer className="workspace-footer">
          MediGuard · Synthetic metadata only{" "}
          <span>Agentless · No clinical interpretation</span>
        </footer>
      </div>
    </div>
  );
}
