"use client";

import Link from "next/link";
import { LandingPreview } from "./landing-preview";
import {
  Fragment,
  useEffect,
  useRef,
  useState,
  type FormEvent,
  type CSSProperties,
  type ReactNode,
} from "react";
import {
  ComputerIcon,
  Radar01Icon,
  Logout01Icon,
  RefreshIcon,
  ArrowRight01Icon,
  AlertCircleIcon,
  Search01Icon,
  Clock01Icon,
  Settings01Icon,
  SecurityLockIcon,
  DashboardSquare01Icon,
  HierarchySquare01Icon,
  Briefcase01Icon,
  DocumentValidationIcon,
  Activity01Icon,
  UserGroupIcon,
  NetworkIcon,
  ServerStack01Icon,
  InformationCircleIcon,
} from "@hugeicons/core-free-icons";
import type { Inputs } from "../lib/api/client.ts";
import { SessionProvider, useSession } from "./session-provider";
import { Devices } from "./devices";
import { Visibility } from "./visibility";
import { AccountSecurity, MfaChallenge, RecoveryCodesBanner } from "./mfa";
import { SsoSignIn } from "./oidc";
import { Icon, Loading, useModalFocusTrap } from "./ui";
import { LumenLogo } from "./lumen-logo";
import { ThemeToggle } from "./theme-toggle";
import { Overview } from "./overview";
import { Topology } from "./topology";
import { SystemStatus } from "./system-status";
import { ShellHelp } from "./shell-help";
import { AlertToast, useAlertWatch } from "./alert-watch";
import { Investigations } from "./investigations";
import { RelatedCases } from "./related-cases";
import { Events } from "./events";
import { Baselines } from "./baselines";
import { Users } from "./users";
import { Audit } from "./audit";
import { WorkspaceLabel, WorkspaceSettingsScreen } from "./workspace-settings";
import type { AlertRef } from "./investigation-common";
import "../app/landing.css";

type EventFilters = NonNullable<Inputs["events_api_v1_events_get"]["query"]>;
type Destination =
  | {
      view:
        | "overview"
        | "segments"
        | "topology"
        | "status"
        | "baselines"
        | "users"
        | "audit"
        | "settings"
        | "security";
    }
  | { view: "devices"; deviceId?: string }
  | { view: "sensors"; sensorId?: string }
  | { view: "alerts"; alert?: AlertRef; deviceId?: string }
  | { view: "incidents"; deviceId?: string }
  | { view: "events"; filters?: EventFilters };

const LUMEN_VERSION = process.env.NEXT_PUBLIC_LUMEN_VERSION ?? "0.0.0";
const LUMEN_BUILD = process.env.NEXT_PUBLIC_LUMEN_BUILD || "dev";

export default function MonitoringApp({ landing }: { landing?: ReactNode }) {
  return (
    <SessionProvider>
      <SessionGate landing={landing} />
    </SessionProvider>
  );
}
function SessionGate({ landing }: { landing?: ReactNode }) {
  const { session, state } = useSession();
  useEffect(() => {
    if (state.status !== "ready")
      document.title = "Lumen · Agentless visibility";
  }, [state.status]);
  if (state.status === "ready") return <Workspace key={state.epoch} />;
  return (
    <div className="landing lx">
      <div className="landing-shell">
        <header className="landing-header">
          <LumenLogo size={32} />
          <nav aria-label="Landing sections">
            <a href="#how">How it works</a>
            <a href="#qnx">QNX lab</a>
            <a href="#boundaries">Boundaries</a>
            <Link href="/security">Security</Link>
          </nav>
          <div className="lx-actions">
            <ThemeToggle />
            <a className="button" href="#sign-in">
              Sign in
            </a>
          </div>
        </header>
        <main>
          <section className="lx-hero" aria-labelledby="lx-title">
            <p
              className="lx-badge hero-in"
              style={{ "--g": 0 } as CSSProperties}
            >
              <span className="status-dot" aria-hidden="true" />
              Built alongside QNX 8.0 · Synthetic lab
            </p>
            <h1 id="lx-title">
              {"Network visibility without touching the device"
                .split(" ")
                .map((word, index) => (
                  <span
                    key={index}
                    className="hero-word"
                    style={{ "--w": index } as CSSProperties}
                  >
                    {word}
                  </span>
                ))}
            </h1>
            <p className="lx-sub hero-in" style={{ "--g": 2 } as CSSProperties}>
              No agent. No payloads. Every decision stays with a person.
            </p>
            <div
              className="lx-cta hero-in"
              style={{ "--g": 3 } as CSSProperties}
            >
              <a className="button" href="#sign-in">
                Sign in
                <Icon icon={ArrowRight01Icon} size={18} />
              </a>
              <a className="button secondary" href="#how">
                How it works
              </a>
            </div>
            <div
              className="lx-stage hero-in"
              style={{ "--g": 4 } as CSSProperties}
            >
              <LandingPreview />
            </div>
          </section>
          {landing}
          <section
            id="sign-in"
            className="lx-signin"
            aria-label="Workspace access"
          >
            <div className="sign-in-panel">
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
                    <button
                      className="button"
                      onClick={() => void session.refresh()}
                    >
                      Check session again
                    </button>
                    <button
                      className="button secondary"
                      onClick={session.showSignIn}
                    >
                      Sign in
                    </button>
                  </div>
                </div>
              ) : state.status === "suspended" ? (
                <SuspendedScreen />
              ) : state.status === "mfa" ? (
                <MfaChallenge />
              ) : (
                <Login />
              )}
            </div>
            <p className="demo-notice">
              <Icon icon={InformationCircleIcon} size={18} strokeWidth={2} />
              <span>
                <strong>Synthetic lab data only.</strong> Do not enter patient
                data, PHI or production captures.
              </span>
            </p>
          </section>
        </main>
        <footer className="landing-footer">
          <div className="lx-footer-brand">
            <LumenLogo size={28} />
            <span>Light on blind spots. Synthetic metadata only.</span>
          </div>
          <nav aria-label="Footer">
            <a href="#how">How it works</a>
            <a href="#boundaries">Boundaries</a>
            <Link href="/security">Security and boundaries</Link>
            <Link href="/prototype.html">Design preview</Link>
          </nav>
          <span className="lx-footer-note">
            Agentless · No clinical interpretation · Apache-2.0
          </span>
        </footer>
      </div>
    </div>
  );
}
function SuspendedScreen() {
  const { session } = useSession();
  const heading = useRef<HTMLHeadingElement>(null);
  useEffect(() => heading.current?.focus(), []);
  return (
    <div className="suspended-screen" role="alert">
      <p className="eyebrow">Workspace status</p>
      <h2 ref={heading} tabIndex={-1}>
        This workspace is suspended
      </h2>
      <p>
        Access to this workspace is paused by your lab operator, so sign-in and
        data collection are not available. Nothing in the workspace was changed
        or deleted.
      </p>
      <p>
        Suspension is an administrative state. It is not a finding about any
        device or network. Contact your lab operator to resume access.
      </p>
      <button className="button secondary" onClick={session.showSignIn}>
        Back to sign-in
      </button>
    </div>
  );
}
function Login() {
  const { session, state } = useSession();
  const [sending, setSending] = useState(false);
  const workspace = useRef<HTMLInputElement>(null);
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
      <p className="eyebrow">Welcome to Lumen</p>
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
          ref={workspace}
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
      <SsoSignIn workspace={workspace} />
      <p className="small">
        Synthetic lab data only. Lumen supports investigation of network
        metadata and does not establish clinical condition.
      </p>
    </form>
  );
}
function Workspace() {
  useModalFocusTrap();
  const { session, state } = useSession();
  const [route, setRoute] = useState<Destination>({ view: "overview" });
  const [navigation, setNavigation] = useState(0);
  const view = route.view;
  const content = useRef<HTMLElement>(null);
  const watch = useAlertWatch(route.view === "alerts");
  const mayReadEvents =
    state.user?.role === "admin" || state.user?.role === "analyst";
  useEffect(() => {
    // Keep the frame and top bar in view; move focus without scrolling.
    content.current?.focus({ preventScroll: true });
    window.scrollTo(0, 0);
  }, [route]);
  function go(destination: Destination) {
    setRoute(destination);
    setNavigation((value) => value + 1);
  }
  function openAlert(alert: AlertRef) {
    go({ view: "alerts", alert });
  }
  const admin = state.user?.role === "admin";
  const menu = [
    { id: "overview" as const, label: "Overview", icon: DashboardSquare01Icon },
    { id: "devices" as const, label: "Devices", icon: ComputerIcon },
    { id: "sensors" as const, label: "Sensors", icon: Radar01Icon },
    {
      id: "segments" as const,
      label: "Capture segments",
      icon: HierarchySquare01Icon,
    },
    { id: "topology" as const, label: "Topology", icon: NetworkIcon },
    { id: "alerts" as const, label: "Alerts", icon: AlertCircleIcon },
    { id: "incidents" as const, label: "Incidents", icon: Briefcase01Icon },
    {
      id: "baselines" as const,
      label: "Baselines",
      icon: DocumentValidationIcon,
    },
    ...(mayReadEvents
      ? [
          {
            id: "events" as const,
            label: "Network events",
            icon: Activity01Icon,
          },
        ]
      : []),
  ];
  const general = admin
    ? [
        { id: "users" as const, label: "Users", icon: UserGroupIcon },
        { id: "audit" as const, label: "Audit", icon: Clock01Icon },
        { id: "settings" as const, label: "Settings", icon: Settings01Icon },
      ]
    : [];
  const system = [
    { id: "status" as const, label: "System status", icon: ServerStack01Icon },
  ];
  const choices = [...menu, ...general, ...system];
  const pageLabel =
    view === "security"
      ? "Account security"
      : choices.find((item) => item.id === view)?.label;
  useEffect(() => {
    document.title = `Lumen · ${pageLabel ?? "Workspace"}`;
  }, [pageLabel]);
  const initials = (state.user?.display_name ?? "")
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase())
    .join("");
  return (
    <div className="workspace">
      <aside className="sidebar">
        <a className="skip-link" href="#main-content">
          Skip to main content
        </a>
        <LumenLogo size={34} className="sidebar-logo" />
        <div className="workspace-label">
          <span className="status-dot" />
          <WorkspaceLabel />
        </div>
        <nav aria-label="Main navigation">
          {[
            { heading: "Menu", items: menu },
            { heading: "General", items: [...general, ...system] },
          ]
            .filter((group) => group.items.length)
            .map((group) => (
              <div className="nav-group" key={group.heading}>
                <p className="nav-heading" aria-hidden="true">
                  {group.heading}
                </p>
                {group.items.map((item) => (
                  <button
                    key={item.id}
                    aria-current={view === item.id ? "page" : undefined}
                    onClick={() => go({ view: item.id })}
                  >
                    <Icon icon={item.icon} size={24} strokeWidth={2} />
                    {item.label}
                    {item.id === "alerts" && watch.unseen > 0 && (
                      <span className="nav-badge">
                        {watch.unseen > 99 ? "99+" : watch.unseen}
                        <span className="sr-only"> new</span>
                      </span>
                    )}
                  </button>
                ))}
              </div>
            ))}
        </nav>
        <div className="sidebar-footer">
          <p className="build-info">
            <span>
              Lumen v{LUMEN_VERSION} · {LUMEN_BUILD}
            </span>
            <span>Synthetic lab data</span>
            <Link href="/prototype.html">Design preview ↗</Link>
          </p>
        </div>
      </aside>
      <div className="workspace-body">
        <header className="topbar">
          <GoToPage choices={choices} go={(id) => go({ view: id })} />
          <div className="account-controls">
            <ThemeToggle />
            <ShellHelp go={(target) => go({ view: target })} />
            <button
              type="button"
              className="account-trigger"
              popoverTarget="account-menu"
              aria-label={`Account: ${state.user?.display_name ?? ""}`}
              title="Account"
            >
              <span className="monogram" aria-hidden="true">
                {initials}
              </span>
            </button>
            <div id="account-menu" className="account-menu" popover="auto">
              <div className="account-name">
                <strong>{state.user?.display_name}</strong>
                <small>{state.user?.role}</small>
              </div>
              <button
                type="button"
                className="menu-item"
                onClick={(event) => {
                  event.currentTarget
                    .closest<HTMLElement>("[popover]")
                    ?.hidePopover();
                  go({ view: "security" });
                }}
              >
                <Icon icon={SecurityLockIcon} size={19} strokeWidth={2} />
                Account security
              </button>
              <button
                type="button"
                className="menu-item"
                onClick={(event) => {
                  event.currentTarget
                    .closest<HTMLElement>("[popover]")
                    ?.hidePopover();
                  void session.refresh();
                }}
              >
                <Icon icon={RefreshIcon} size={19} strokeWidth={2} />
                Verify session again
              </button>
            </div>
            <button
              type="button"
              className="icon-button quiet"
              aria-label="Sign out"
              title="Sign out"
              onClick={() => void session.logout()}
            >
              <Icon icon={Logout01Icon} size={20} strokeWidth={2} />
            </button>
          </div>
        </header>
        <AlertToast
          count={watch.toast}
          open={() => go({ view: "alerts" })}
          dismiss={watch.dismiss}
        />
        <main
          ref={content}
          id="main-content"
          className="main-content"
          tabIndex={-1}
        >
          <RecoveryCodesBanner />
          <Fragment key={navigation}>
            {route.view === "overview" ? (
              <Overview
                openDevices={() => go({ view: "devices" })}
                openSensors={() => go({ view: "sensors" })}
                openAlerts={() => go({ view: "alerts" })}
                openIncidents={() => go({ view: "incidents" })}
                openAlert={openAlert}
              />
            ) : route.view === "devices" ? (
              <Devices
                initialId={route.deviceId}
                openAlert={openAlert}
                openAlerts={(deviceId) => go({ view: "alerts", deviceId })}
                openEvents={(filters) => go({ view: "events", filters })}
              />
            ) : route.view === "alerts" || route.view === "incidents" ? (
              <Investigations
                mode={route.view}
                RelatedCases={RelatedCases}
                initialSelection={
                  route.view === "alerts" && route.alert
                    ? { resource: "alert", target: route.alert }
                    : undefined
                }
                initialFilters={
                  route.deviceId
                    ? { kind: "network", device_id: route.deviceId }
                    : undefined
                }
              />
            ) : route.view === "status" ? (
              <SystemStatus />
            ) : route.view === "topology" ? (
              <Topology
                open={(kind, id) =>
                  go(
                    kind === "device"
                      ? { view: "devices", deviceId: id }
                      : kind === "sensor"
                        ? { view: "sensors", sensorId: id }
                        : { view: "segments" },
                  )
                }
              />
            ) : route.view === "baselines" ? (
              <Baselines />
            ) : route.view === "users" ? (
              <Users />
            ) : route.view === "audit" ? (
              <Audit />
            ) : route.view === "settings" ? (
              <WorkspaceSettingsScreen />
            ) : route.view === "security" ? (
              <AccountSecurity />
            ) : route.view === "events" ? (
              <Events initialFilters={route.filters} />
            ) : (
              <Visibility
                key={view}
                segments={view === "segments"}
                initialSensorId={
                  route.view === "sensors" ? route.sensorId : undefined
                }
              />
            )}
          </Fragment>
        </main>
        <footer className="workspace-footer">
          Lumen v{LUMEN_VERSION} · Build {LUMEN_BUILD} · Synthetic lab data{" "}
          <span>Agentless · Metadata only · Investigative signals</span>
        </footer>
      </div>
    </div>
  );
}

type NavChoice = {
  id: Destination["view"];
  label: string;
  icon: Parameters<typeof Icon>[0]["icon"];
};
/** Navigation only: filters this role's own destinations, never records. */
function GoToPage({
  choices,
  go,
}: {
  choices: NavChoice[];
  go: (id: Destination["view"]) => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [query, setQuery] = useState("");
  const [shortcut] = useState(() =>
    /Mac|iPhone|iPad/.test(navigator.platform) ? "⌘K" : "Ctrl K",
  );
  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setQuery("");
        if (!dialog.current?.open) dialog.current?.showModal();
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);
  const shown = choices.filter((item) =>
    item.label.toLowerCase().includes(query.trim().toLowerCase()),
  );
  function choose(id: Destination["view"]) {
    dialog.current?.close();
    go(id);
  }
  return (
    <>
      <button
        type="button"
        className="go-pill"
        aria-keyshortcuts="Control+K Meta+K"
        onClick={() => {
          setQuery("");
          dialog.current?.showModal();
        }}
      >
        <Icon icon={Search01Icon} size={18} />
        Go to page
        <kbd aria-hidden="true">{shortcut}</kbd>
      </button>
      <dialog
        ref={dialog}
        className="go-dialog"
        aria-labelledby="go-title"
        onClick={(event) => {
          if (event.target === dialog.current) dialog.current?.close();
        }}
      >
        <h2 id="go-title">Go to page</h2>
        <input
          type="search"
          aria-label="Filter pages"
          placeholder="Filter pages"
          autoComplete="off"
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === "Enter" && shown[0]) {
              event.preventDefault();
              choose(shown[0].id);
            }
          }}
        />
        <ul>
          {shown.map((item, index) => (
            <li
              key={item.id}
              data-first={index === 0 && query ? "true" : undefined}
            >
              <button type="button" onClick={() => choose(item.id)}>
                <Icon icon={item.icon} size={20} strokeWidth={2} />
                {item.label}
              </button>
            </li>
          ))}
        </ul>
        {shown.length === 0 && <p className="muted">No matching page.</p>}
      </dialog>
    </>
  );
}
