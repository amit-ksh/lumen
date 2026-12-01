"use client";

import Link from "next/link";
import {
  Fragment,
  useEffect,
  useRef,
  useState,
  type ChangeEvent,
  type Dispatch,
  type FormEvent,
  type SetStateAction,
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
  CpuIcon,
  PlayIcon,
  SecurityCheckIcon,
  Cancel01Icon,
  Calendar03Icon,
} from "@hugeicons/core-free-icons";
import type { Inputs } from "../lib/api/client.ts";
import { SessionProvider, useSession } from "./session-provider";
import { SIGN_IN_PROMPT } from "../lib/session.ts";
import { Devices } from "./devices";
import { Visibility } from "./visibility";
import { AccountSecurity, MfaChallenge, RecoveryCodesBanner } from "./mfa";
import { SsoSignIn } from "./oidc";
import { Icon, Loading, readableDate, useModalFocusTrap } from "./ui";
import { LumenLogo } from "./lumen-logo";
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
// Public demo video (YouTube); until it is set, the hero card scrolls to "How it works".
const DEMO_URL = process.env.NEXT_PUBLIC_LUMEN_DEMO_URL || "";

export default function MonitoringApp({
  landing,
  footer,
}: {
  landing?: ReactNode;
  footer?: ReactNode;
}) {
  return (
    <SessionProvider>
      <SessionGate landing={landing} footer={footer} />
    </SessionProvider>
  );
}
type LoginDraft = { workspace: string; username: string; password: string };
const EMPTY_LOGIN: LoginDraft = { workspace: "", username: "", password: "" };
function SessionGate({
  landing,
  footer,
}: {
  landing?: ReactNode;
  footer?: ReactNode;
}) {
  const { session, state } = useSession();
  const dialog = useRef<HTMLDialogElement>(null);
  const [asked, setAsked] = useState(false);
  // Typed sign-in values live here, not in the form: a focus or visibility recheck briefly
  // swaps the form for "Checking your session", and that must not empty the fields.
  const [draft, setDraft] = useState<LoginDraft>(EMPTY_LOGIN);
  // A dismissal holds for the state it was made in; a new state may open the dialog again.
  const stateKey = state.status + "|" + (state.message ?? "");
  const [dismissedFor, setDismissedFor] = useState<string | null>(null);
  const ask = () => {
    setDismissedFor(null);
    setAsked(true);
  };
  const close = () => {
    setAsked(false);
    setDismissedFor(stateKey);
  };
  // Moving to the sign-in form from inside the dialog keeps the dialog open.
  const toSignIn = () => {
    setAsked(true);
    session.showSignIn();
  };
  useEffect(() => {
    if (state.status !== "ready")
      document.title = "Lumen · Agentless visibility";
  }, [state.status]);
  // The dialog opens on request, and on its own whenever the session needs the person:
  // a sign-out or expiry message, an unavailable check, a suspended workspace or MFA.
  const needsPerson =
    state.status === "mfa" ||
    state.status === "unavailable" ||
    state.status === "suspended" ||
    (state.status === "anonymous" &&
      !!state.message &&
      state.message !== SIGN_IN_PROMPT);
  const open =
    state.status !== "ready" &&
    dismissedFor !== stateKey &&
    (asked || needsPerson);
  useEffect(() => {
    const node = dialog.current;
    if (!node) return;
    if (open && !node.open) node.showModal();
    if (!open && node.open) node.close();
  }, [open]);
  useEffect(() => {
    // Links anywhere on the landing (including server-rendered sections) open the dialog.
    const fromHash = () => {
      if (location.hash === "#sign-in") {
        ask();
        history.replaceState(null, "", location.pathname + location.search);
      }
    };
    fromHash();
    addEventListener("hashchange", fromHash);
    return () => removeEventListener("hashchange", fromHash);
  }, []);
  if (state.status === "ready") return <Workspace key={state.epoch} />;
  return (
    <div className="lp">
      <main>
        <div className="lp-hero-shell">
          <section className="lp-hero" aria-labelledby="lp-title">
            <div className="lp-nav">
              <LumenLogo size={34} />
              <nav aria-label="Landing sections">
                <a href="#top" aria-current="page">
                  Home
                </a>
                <a href="#why">Why Lumen</a>
                <a href="#how">How it works</a>
                <a href="#qnx">QNX lab</a>
                <Link href="/security">Security</Link>
              </nav>
              <div className="lp-nav-end">
                <button type="button" className="button accent" onClick={ask}>
                  Open the lab
                  <Icon icon={ArrowRight01Icon} size={18} />
                </button>
              </div>
            </div>
            <div className="lp-hero-main" id="top">
              <div className="lp-hero-copy">
                <span
                  className="lp-badge"
                  style={{ "--i": 0 } as CSSProperties}
                >
                  <span className="lp-badge-icon">
                    <Icon icon={CpuIcon} size={14} strokeWidth={2} />
                  </span>
                  Built alongside QNX 8.0
                </span>
                <h1 id="lp-title" style={{ "--i": 1 } as CSSProperties}>
                  Every device, seen.
                  <br />
                  <span className="accent">Nothing installed.</span>
                </h1>
                <p style={{ "--i": 2 } as CSSProperties}>
                  Lumen gives clinical engineering and security teams clear,
                  explained visibility into medical-device networks, without
                  agents, without payloads and without guesswork.
                </p>
                <div className="lp-ctas" style={{ "--i": 3 } as CSSProperties}>
                  <button
                    type="button"
                    className="button accent large"
                    onClick={ask}
                  >
                    Open the live lab
                    <Icon icon={ArrowRight01Icon} size={20} />
                  </button>
                  <a className="lp-play-link" href="#how">
                    <span className="lp-ring">
                      <Icon icon={PlayIcon} size={18} strokeWidth={2} />
                    </span>
                    See how it works
                  </a>
                </div>
              </div>
              <div className="lp-hero-visual">
                <a
                  className="lp-video"
                  href={DEMO_URL || "#how"}
                  {...(DEMO_URL ? { target: "_blank", rel: "noreferrer" } : {})}
                >
                  <span className="lp-video-bar" aria-hidden="true">
                    <i />
                    <i />
                    <i />
                    <span>lumen · synthetic lab</span>
                  </span>
                  {/* eslint-disable-next-line @next/next/no-img-element -- static poster, no optimisation needed */}
                  <img
                    src="/landing/product-tour.webp"
                    alt="The Lumen workspace: retained alerts, investigations, devices and a network-events chart for the synthetic lab"
                    width={1440}
                    height={900}
                  />
                  <span className="lp-video-play">
                    <span className="lp-video-ring">
                      <Icon icon={PlayIcon} size={20} strokeWidth={2} />
                    </span>
                    <span>
                      <b>
                        {DEMO_URL ? "Watch the demo" : "Take the product tour"}
                      </b>
                      <small>Dashboard, alerts and the QNX lab</small>
                    </span>
                  </span>
                </a>
                <div className="lp-float lp-float-a" aria-hidden="true">
                  <span className="lp-tile">
                    <Icon icon={SecurityCheckIcon} size={18} strokeWidth={2} />
                  </span>
                  <span>
                    <b>0 B payload</b>
                    <small>stored, ever</small>
                  </span>
                </div>
                <div className="lp-float lp-float-b" aria-hidden="true">
                  <span className="lp-tile neutral">
                    <Icon icon={AlertCircleIcon} size={18} strokeWidth={2} />
                  </span>
                  <span>
                    <b>Every alert explained</b>
                    <small>rule, evidence, threshold</small>
                  </span>
                </div>
              </div>
            </div>
            <div className="lp-hero-foot">
              <a className="lp-glass lp-watch" href="#how">
                <span className="lp-watch-art" aria-hidden="true">
                  <Icon icon={PlayIcon} size={18} strokeWidth={2} />
                </span>
                <span>
                  <b>See it run</b>
                  <small>From device to decision in four steps</small>
                </span>
              </a>
              <div className="lp-glass lp-stats">
                <div>
                  <span className="lp-tile">
                    <Icon icon={ComputerIcon} size={18} strokeWidth={2} />
                  </span>
                  <span>
                    <b>0</b>
                    <small>agents on devices</small>
                  </span>
                </div>
                <div>
                  <span className="lp-tile">
                    <Icon icon={SecurityCheckIcon} size={18} strokeWidth={2} />
                  </span>
                  <span>
                    <b>0 B</b>
                    <small>payload stored</small>
                  </span>
                </div>
                <div>
                  <span className="lp-tile">
                    <Icon
                      icon={DocumentValidationIcon}
                      size={18}
                      strokeWidth={2}
                    />
                  </span>
                  <span>
                    <b>8</b>
                    <small>explainable rules</small>
                  </span>
                </div>
              </div>
              <a className="lp-glass lp-proof" href="#qnx">
                <span>
                  <b>Proven on QNX 8.0</b>
                  <small>A real-time workload, watched from outside.</small>
                </span>
                <span className="lp-go" aria-hidden="true">
                  <Icon icon={ArrowRight01Icon} size={18} />
                </span>
              </a>
            </div>
          </section>
        </div>
        {landing}
      </main>
      {footer}
      <dialog
        ref={dialog}
        className="lp-dialog"
        aria-label="Workspace access"
        onClose={close}
        onClick={(event) => {
          if (event.target === event.currentTarget) close();
        }}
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
                <button className="button secondary" onClick={toSignIn}>
                  Sign in
                </button>
              </div>
            </div>
          ) : state.status === "suspended" ? (
            <SuspendedScreen onSignIn={toSignIn} />
          ) : state.status === "mfa" ? (
            <MfaChallenge />
          ) : (
            <Login draft={draft} onDraft={setDraft} />
          )}
          <p className="demo-notice">
            <Icon icon={InformationCircleIcon} size={18} strokeWidth={2} />
            <span>
              <strong>Synthetic lab data only.</strong> Do not enter patient
              data, PHI or production captures.
            </span>
          </p>
          <button
            type="button"
            className="icon-button lp-dialog-close"
            aria-label="Close"
            onClick={close}
          >
            <Icon icon={Cancel01Icon} size={18} />
          </button>
        </div>
      </dialog>
    </div>
  );
}
function SuspendedScreen({ onSignIn }: { onSignIn: () => void }) {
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
      <button className="button secondary" onClick={onSignIn}>
        Back to sign-in
      </button>
    </div>
  );
}
function Login({
  draft,
  onDraft,
}: {
  draft: LoginDraft;
  onDraft: Dispatch<SetStateAction<LoginDraft>>;
}) {
  const { session, state } = useSession();
  const [sending, setSending] = useState(false);
  const workspace = useRef<HTMLInputElement>(null);
  const field =
    (name: keyof LoginDraft) => (event: ChangeEvent<HTMLInputElement>) => {
      const value = event.currentTarget.value;
      onDraft((current) => ({ ...current, [name]: value }));
    };
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (sending) return;
    setSending(true);
    try {
      await session.login({
        tenant_slug: draft.workspace.trim(),
        username: draft.username.trim(),
        password: draft.password,
      });
    } finally {
      // The password is never kept after an attempt; workspace and username stay for a retry.
      onDraft((current) => ({ ...current, password: "" }));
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
          value={draft.workspace}
          onChange={field("workspace")}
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
          value={draft.username}
          onChange={field("username")}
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
          value={draft.password}
          onChange={field("password")}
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
            <UtcClock />
            <ShellHelp go={(target) => go({ view: target })} />
            <button
              type="button"
              className="account-trigger"
              popoverTarget="account-menu"
              title="Account"
            >
              <span className="monogram">{initials}</span>
              <span className="sr-only">
                Account: {state.user?.display_name ?? ""}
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
/** The current date and time in UTC, the clock every record in Lumen uses. */
function UtcClock() {
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    const timer = setInterval(() => setNow(new Date()), 30_000);
    return () => clearInterval(timer);
  }, []);
  const iso = now.toISOString();
  const day = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"][
    now.getUTCDay()
  ];
  return (
    <time
      className="date-pill"
      dateTime={iso}
      title="Coordinated Universal Time"
    >
      <Icon icon={Calendar03Icon} size={17} strokeWidth={2} />
      {day}, {readableDate(iso.slice(0, 10))} · {iso.slice(11, 16)} UTC
    </time>
  );
}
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
