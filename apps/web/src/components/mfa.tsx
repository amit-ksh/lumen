"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { ApiFailure, type Outputs } from "../lib/api/client.ts";
import { useSession } from "./session-provider";
import { Facts } from "./investigation-common";
import {
  ActionError,
  ErrorPanel,
  Loading,
  PageHeading,
  useResource,
} from "./ui";

type Enrollment = Outputs["enroll_api_v1_auth_mfa_enrollment_post"];

/**
 * The QR code is drawn from the module matrix the API computed, so the secret is never sent to a
 * third-party QR service. The same secret is printed below it for manual entry.
 */
export function QrCode({ rows }: { rows: readonly string[] }) {
  const size = rows.length;
  let path = "";
  rows.forEach((row, y) => {
    for (let x = 0; x < row.length; x++)
      if (row[x] === "1") path += `M${x} ${y}h1v1h-1z`;
  });
  return (
    <svg
      className="qr-code"
      viewBox={`-4 -4 ${size + 8} ${size + 8}`}
      role="img"
      aria-label="QR code for your authenticator app. The same secret is shown as text below."
      shapeRendering="crispEdges"
    >
      <rect x="-4" y="-4" width={size + 8} height={size + 8} fill="#fff" />
      <path d={path} fill="#000" />
    </svg>
  );
}

function groupSecret(secret: string) {
  return secret.replace(/(.{4})/g, "$1 ").trim();
}

function EnrollmentSetup({
  enrollment,
  submitLabel,
  busy,
  onSubmit,
  message,
  failure,
}: {
  enrollment: Enrollment;
  submitLabel: string;
  busy: boolean;
  onSubmit: (code: string) => Promise<void>;
  message?: string;
  failure?: unknown;
}) {
  const [code, setCode] = useState("");
  const [validation, setValidation] = useState("");
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    if (!/^[0-9]{6}$/.test(code.trim())) {
      setValidation("Enter the six digits shown in your authenticator app.");
      return;
    }
    setValidation("");
    void onSubmit(code.trim()).finally(() => setCode(""));
  }
  return (
    <form onSubmit={submit} className="mfa-enroll">
      <ol className="mfa-steps">
        <li>
          Scan this code with an authenticator app, or enter the setup key by
          hand.
        </li>
      </ol>
      <QrCode rows={enrollment.qr_rows} />
      <p>
        Setup key:{" "}
        <code className="mfa-secret" aria-label="Setup key">
          {groupSecret(enrollment.secret)}
        </code>
      </p>
      <p className="small">
        The key is shown only now. It protects your sign-in; keep it private.
      </p>
      <label>
        Six-digit code from the app
        <input
          value={code}
          onChange={(event) => setCode(event.target.value)}
          inputMode="numeric"
          autoComplete="one-time-code"
          maxLength={6}
          required
          spellCheck={false}
        />
      </label>
      {message && (
        <p className="form-notice" role="status">
          {message}
        </p>
      )}
      {validation && (
        <p className="form-notice" role="alert">
          {validation}
        </p>
      )}
      <ActionError error={failure} />
      <button className="button" disabled={busy}>
        {busy ? "Checking…" : submitLabel}
      </button>
    </form>
  );
}

export function RecoveryCodes({
  codes,
  done,
}: {
  codes: readonly string[];
  done: () => void;
}) {
  const heading = useRef<HTMLHeadingElement>(null);
  useEffect(() => heading.current?.focus(), []);
  return (
    <section className="panel recovery-codes" aria-label="Recovery codes">
      <h2 ref={heading} tabIndex={-1}>
        Save your recovery codes
      </h2>
      <p>
        Each code signs you in once if you lose your authenticator app. They are
        shown only now and cannot be displayed again.
      </p>
      <ul className="mfa-codes">
        {codes.map((code) => (
          <li key={code}>
            <code>{code}</code>
          </li>
        ))}
      </ul>
      <button className="button" onClick={done}>
        I have saved these codes
      </button>
    </section>
  );
}

/** Shown at the top of the workspace after enrollment through a required-MFA sign-in. */
export function RecoveryCodesBanner() {
  const { session, state } = useSession();
  if (!state.recoveryCodes) return null;
  return (
    <RecoveryCodes
      codes={state.recoveryCodes}
      done={session.acknowledgeRecoveryCodes}
    />
  );
}

/** The second sign-in step. No session exists while this is shown. */
export function MfaChallenge() {
  const { session, state } = useSession();
  const kind = state.challenge?.kind;
  const heading = useRef<HTMLHeadingElement>(null);
  const [busy, setBusy] = useState(false);
  const [enrollment, setEnrollment] = useState<Enrollment>();
  const [failure, setFailure] = useState<unknown>();
  useEffect(() => heading.current?.focus(), [kind, enrollment]);

  async function verify(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    const form = event.currentTarget;
    const code = String(new FormData(form).get("code")).trim();
    setBusy(true);
    try {
      await session.verifyMfa(code);
    } finally {
      form.reset();
      setBusy(false);
    }
  }
  async function begin() {
    if (busy) return;
    setBusy(true);
    setFailure(undefined);
    try {
      setEnrollment(await session.beginChallengeEnrollment());
    } catch (error) {
      setFailure(error);
    } finally {
      setBusy(false);
    }
  }
  async function confirm(code: string) {
    setBusy(true);
    try {
      await session.confirmChallengeEnrollment(code);
    } catch (error) {
      setFailure(error);
    } finally {
      setBusy(false);
    }
  }
  const startOver = (
    <button
      type="button"
      className="button secondary"
      onClick={session.showSignIn}
    >
      Start over
    </button>
  );

  if (kind === "enroll") {
    return (
      <div className="sign-in-form">
        <p className="eyebrow">Multi-factor authentication</p>
        <h2 ref={heading} tabIndex={-1}>
          Set up your authenticator app
        </h2>
        <p>
          Your workspace requires multi-factor authentication. Set up an
          authenticator app to finish signing in.
        </p>
        {state.message && (
          <p className="form-notice" role="status">
            {state.message}
          </p>
        )}
        {enrollment ? (
          <EnrollmentSetup
            enrollment={enrollment}
            submitLabel="Confirm and sign in"
            busy={busy}
            onSubmit={confirm}
            failure={failure}
          />
        ) : (
          <>
            <ActionError error={failure} />
            <div className="form-actions">
              <button
                className="button"
                onClick={() => void begin()}
                disabled={busy}
              >
                {busy ? "Preparing…" : "Set up authenticator app"}
              </button>
              {startOver}
            </div>
          </>
        )}
      </div>
    );
  }
  return (
    <form className="sign-in-form" onSubmit={(event) => void verify(event)}>
      <p className="eyebrow">Multi-factor authentication</p>
      <h2 ref={heading} tabIndex={-1}>
        Enter your authentication code
      </h2>
      <p id="mfa-hint">
        Enter the six-digit code from your authenticator app, or one of your
        recovery codes.
      </p>
      {state.message && (
        <p className="form-notice" role="status">
          {state.message}
        </p>
      )}
      <label>
        Authentication code
        <input
          name="code"
          autoComplete="one-time-code"
          aria-describedby="mfa-hint"
          required
          minLength={6}
          maxLength={32}
          spellCheck={false}
        />
      </label>
      <div className="form-actions">
        <button className="button" disabled={busy}>
          {busy ? "Verifying…" : "Verify"}
        </button>
        {startOver}
      </div>
    </form>
  );
}

/** The signed-in user's own authenticator, plus the workspace policy for administrators. */
export function MfaSettingsPanel() {
  const { session, state } = useSession();
  const admin = state.user?.role === "admin";
  const status = useResource(
    "status_api_v1_auth_mfa_get",
    {},
    true,
    "mfa-status",
  );
  const [enrollment, setEnrollment] = useState<Enrollment>();
  const [codes, setCodes] = useState<string[]>();
  const [removing, setRemoving] = useState(false);
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState<unknown>();
  const [notice, setNotice] = useState("");
  const heading = useRef<HTMLHeadingElement>(null);

  async function run(work: () => Promise<void>) {
    if (busy) return;
    setBusy(true);
    setFailure(undefined);
    try {
      await work();
    } catch (error) {
      setFailure(error);
    } finally {
      setBusy(false);
    }
  }
  const begin = () =>
    run(async () => {
      setNotice("");
      setEnrollment(
        await session.request("enroll_api_v1_auth_mfa_enrollment_post", {}),
      );
    });
  const confirm = (code: string) =>
    run(async () => {
      const result = await session.request(
        "enroll_confirm_api_v1_auth_mfa_enrollment_confirm_post",
        { body: { code } },
      );
      setEnrollment(undefined);
      setCodes(result.recovery_codes);
      await status.refetch();
    });
  function remove(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    void run(async () => {
      await session.request("remove_api_v1_auth_mfa_remove_post", {
        body: {
          password: String(data.get("password")),
          code: String(data.get("code")).trim(),
        },
      });
      form.reset();
      setRemoving(false);
      setNotice("Authenticator removed.");
      await status.refetch();
    });
  }

  const data = status.data;
  return (
    <section className="panel" aria-label="Multi-factor authentication">
      <div className="panel-heading">
        <h2 ref={heading} tabIndex={-1}>
          Multi-factor authentication
        </h2>
      </div>
      {status.isPending ? (
        <Loading text="Loading authentication settings…" />
      ) : status.isError || !data ? (
        <ErrorPanel
          error={status.error ?? new ApiFailure("invalid_response", "unknown")}
          retry={() => void status.refetch()}
        />
      ) : (
        <>
          {notice && (
            <p className="form-notice" role="status">
              {notice}
            </p>
          )}
          {codes ? (
            <RecoveryCodes
              codes={codes}
              done={() => {
                setCodes(undefined);
                setNotice(
                  "Recovery codes saved by you. They are not shown again.",
                );
              }}
            />
          ) : !data.available ? (
            <p>
              Multi-factor authentication is not configured on this lab server,
              so an authenticator cannot be set up.
            </p>
          ) : enrollment ? (
            <EnrollmentSetup
              enrollment={enrollment}
              submitLabel="Confirm authenticator"
              busy={busy}
              onSubmit={confirm}
              failure={failure}
            />
          ) : data.enrolled ? (
            <>
              <Facts
                values={[
                  ["Authenticator app", "Enrolled"],
                  [
                    "Recovery codes remaining",
                    String(data.recovery_codes_remaining),
                  ],
                  [
                    "Workspace policy",
                    data.policy_required
                      ? "Multi-factor authentication is required"
                      : "Optional",
                  ],
                ]}
              />
              {removing ? (
                <form onSubmit={remove}>
                  <p>
                    Removing your authenticator needs your password and a
                    current code or a recovery code.
                  </p>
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
                  <label>
                    Authentication code
                    <input
                      name="code"
                      autoComplete="one-time-code"
                      required
                      minLength={6}
                      maxLength={32}
                      spellCheck={false}
                    />
                  </label>
                  <ActionError error={failure} />
                  <div className="dialog-actions">
                    <button
                      type="button"
                      className="button secondary"
                      onClick={() => setRemoving(false)}
                    >
                      Cancel
                    </button>
                    <button className="button" disabled={busy}>
                      {busy ? "Removing…" : "Remove authenticator"}
                    </button>
                  </div>
                </form>
              ) : (
                <div className="form-actions">
                  <button
                    className="button secondary"
                    onClick={() => {
                      setNotice("");
                      setFailure(undefined);
                      setRemoving(true);
                    }}
                  >
                    Remove authenticator…
                  </button>
                </div>
              )}
            </>
          ) : (
            <>
              <p>
                Add an authenticator app (TOTP) so signing in needs a code as
                well as your password.
              </p>
              <ActionError error={failure} />
              <button
                className="button"
                onClick={() => void begin()}
                disabled={busy}
              >
                {busy ? "Preparing…" : "Set up authenticator app"}
              </button>
            </>
          )}
          {admin && <MfaPolicy enrolled={data.enrolled} />}
        </>
      )}
    </section>
  );
}

function MfaPolicy({ enrolled }: { enrolled: boolean }) {
  const { session } = useSession();
  const policy = useResource(
    "read_policy_api_v1_auth_mfa_policy_get",
    {},
    true,
    "mfa-policy",
  );
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState<unknown>();
  const [notice, setNotice] = useState("");
  if (policy.isPending) return <Loading text="Loading the policy…" />;
  if (policy.isError || !policy.data)
    return (
      <ErrorPanel
        error={policy.error ?? new ApiFailure("invalid_response", "unknown")}
        retry={() => void policy.refetch()}
      />
    );
  const required = policy.data.mfa_required;
  async function set(next: boolean) {
    if (busy) return;
    setBusy(true);
    setFailure(undefined);
    try {
      await session.request("write_policy_api_v1_auth_mfa_policy_put", {
        body: { mfa_required: next },
      });
      setNotice(
        next
          ? "Multi-factor authentication is now required for every user."
          : "Multi-factor authentication is now optional.",
      );
      await policy.refetch();
    } catch (error) {
      setFailure(error);
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="mfa-policy">
      <h3>Workspace policy</h3>
      <p>
        {required
          ? "Every user must set up an authenticator before they can sign in."
          : "Multi-factor authentication is optional for users."}
      </p>
      {!required && !enrolled && (
        <p className="small">
          Set up your own authenticator first, so the policy cannot lock you
          out.
        </p>
      )}
      {notice && (
        <p className="form-notice" role="status">
          {notice}
        </p>
      )}
      <ActionError error={failure} />
      <button
        className="button secondary"
        disabled={busy || (!required && !enrolled)}
        onClick={() => void set(!required)}
      >
        {required
          ? "Make multi-factor optional"
          : "Require multi-factor for all users"}
      </button>
    </div>
  );
}

/** Every role manages its own authenticator here; the settings page is administrator-only. */
export function AccountSecurity() {
  return (
    <>
      <PageHeading eyebrow="Your account" title="Account security">
        Sign in with a password plus a code from an authenticator app.
      </PageHeading>
      <MfaSettingsPanel />
    </>
  );
}
