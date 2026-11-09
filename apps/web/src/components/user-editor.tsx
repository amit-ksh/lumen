"use client";

import { useEffect, useRef, useState } from "react";
import { useSession } from "./session-provider";
import { ErrorPanel, Loading, useResource } from "./ui";
import {
  ConfigurationConsent,
  ConfigurationDialog,
  useConfigurationFlow,
  useConfigurationGate,
} from "./configuration-dialog";
import {
  buildUserChange,
  buildUserCreate,
  sameUserIdentity,
  sendUserIntent,
  type UserAction,
  type UserIntent,
  type UserReceipt,
  type UserRecord,
} from "./user-intent.ts";

export function UserEditor({
  user,
  action,
  close,
  refresh,
  saved,
}: (
  { user: UserRecord; action: UserAction } | { user?: never; action?: never }
) & {
  close: () => void;
  refresh: () => void;
  saved: (receipt: UserReceipt) => void;
}) {
  return (
    <ConfigurationDialog
      title={
        !user
          ? "Create workspace user"
          : action === "access"
            ? "Change user access"
            : "Revoke user sessions"
      }
      description="Synthetic lab workspace access only. Review the account and permissions before approving a change."
      close={close}
      reconcile={refresh}
    >
      {user && action ? (
        <UserLoader selected={user} action={action} saved={saved} />
      ) : (
        <UserForm saved={saved} />
      )}
    </ConfigurationDialog>
  );
}
function UserLoader({
  selected,
  action,
  saved,
}: {
  selected: UserRecord;
  action: UserAction;
  saved: (receipt: UserReceipt) => void;
}) {
  const { state } = useSession(),
    gate = useConfigurationGate();
  const current = useResource(
    "user_detail_api_v1_users__user_id__get",
    { path: { user_id: selected.id } },
    true,
    "configuration-review",
  );
  if (current.isError)
    return (
      <>
        <ErrorPanel
          error={current.error}
          retry={() => void current.refetch()}
        />
        <button className="button secondary" onClick={gate.leave}>
          Cancel
        </button>
      </>
    );
  if (current.isPending || current.isFetching)
    return <Loading text="Checking current account permissions…" />;
  if (
    current.data.tenant_id !== state.user?.tenant_id ||
    !sameUserIdentity(current.data, selected) ||
    current.data.version < selected.version ||
    current.data.version > 2 ** 31 - 1 ||
    (action === "access" && current.data.version === 2 ** 31 - 1)
  )
    return (
      <>
        <p role="alert" className="form-notice">
          The current account identity or version could not be confirmed.
        </p>
        <button className="button" onClick={gate.review}>
          Refresh and review
        </button>
      </>
    );
  return <UserForm source={current.data} action={action} saved={saved} />;
}
function UserForm({
  source,
  action,
  saved,
}: {
  source?: UserRecord;
  action?: UserAction;
  saved: (receipt: UserReceipt) => void;
}) {
  const { session, state } = useSession(),
    gate = useConfigurationGate();
  const [username, setUsername] = useState(""),
    [display, setDisplay] = useState("");
  const [role, setRole] = useState<UserRecord["role"] | "">(source?.role ?? "");
  const [active, setActive] = useState(source?.active ?? true);
  const editor = useRef<HTMLFormElement>(null),
    heading = useRef<HTMLHeadingElement>(null);
  const flow = useConfigurationFlow(
    gate,
    (intent: UserIntent) => sendUserIntent(session, intent),
    saved,
  );
  useEffect(() => {
    if (flow.intent) heading.current?.focus();
    else editor.current?.querySelector<HTMLInputElement>("input")?.focus();
  }, [flow.intent]);
  const self = source?.id === state.user?.id;
  return (
    <>
      {source && (
        <div className="form-notice">
          <strong>
            {source.display_name} · {source.username}
          </strong>
          <p>
            Account version {source.version}. Current role: {source.role};{" "}
            {source.active ? "active" : "inactive"}.
          </p>
        </div>
      )}
      {flow.validation && (
        <p role="alert" className="form-notice">
          {flow.validation}
        </p>
      )}
      {flow.intent ? (
        <form onSubmit={flow.publish} aria-busy={flow.pending}>
          <h3 ref={heading} tabIndex={-1}>
            Review workspace user change
          </h3>
          <dl className="record-facts">
            <div>
              <dt>Workspace reference</dt>
              <dd className="break-id">{state.user?.tenant_id}</dd>
            </div>
            <div>
              <dt>Operation</dt>
              <dd>
                {flow.intent.kind === "create"
                  ? "Create account"
                  : flow.intent.kind === "access"
                    ? "Change permissions"
                    : "Revoke existing sessions"}
              </dd>
            </div>
            <div>
              <dt>Username</dt>
              <dd>{source?.username ?? username.trim()}</dd>
            </div>
            <div>
              <dt>Display name</dt>
              <dd>{source?.display_name ?? display.trim()}</dd>
            </div>
            <div>
              <dt>Selected role</dt>
              <dd>{flow.intent.kind === "revoke" ? source?.role : role}</dd>
            </div>
            <div>
              <dt>Account state</dt>
              <dd>
                {(flow.intent.kind === "revoke" ? source?.active : active)
                  ? "Active"
                  : "Inactive"}
              </dd>
            </div>
            <div>
              <dt>Expected version</dt>
              <dd>{source ? source.version : "New account · version 1"}</dd>
            </div>
          </dl>
          {flow.intent.kind === "create" && (
            <p>
              The initial password is supplied for this account, is not shown in
              this review and cannot be retrieved later. Username and display
              name cannot be edited through the current API.
            </p>
          )}
          {flow.intent.kind === "access" && (
            <p>
              A changed role or active state revokes the existing account
              sessions. Unchanged permissions may preserve the current version.
              Inactive accounts cannot sign in.
            </p>
          )}
          {flow.intent.kind === "revoke" && (
            <p>
              This revokes existing browser sessions for the account. An active
              user can sign in again. The response acknowledges the operation;
              it supplies no session count or per-session receipt.
            </p>
          )}
          {self && (
            <p className="form-notice">
              This is your current account. A permission change or session
              revocation will hide this workspace and require sign-in again.
            </p>
          )}
          {flow.intent.kind !== "create" && (
            <p>
              The server requires at least one active administrator. It checks
              current state and may reject a competing or last-administrator
              change.
            </p>
          )}
          <ConfigurationConsent
            approvalLabel="I approve this account and access change."
            pending={flow.pending}
            error={flow.error}
            label={
              flow.intent.kind === "create"
                ? "Approve user creation"
                : flow.intent.kind === "access"
                  ? "Approve access change"
                  : "Approve session revocation"
            }
            edit={flow.edit}
            gate={gate}
          />
        </form>
      ) : (
        <form
          ref={editor}
          onSubmit={(event) => {
            const form = event.currentTarget;
            flow.prepare(event, () => {
              if (source && action)
                return buildUserChange(
                  source,
                  action,
                  role as UserRecord["role"],
                  active,
                );
              const fields = new FormData(form);
              const intent = buildUserCreate(
                state.user!.tenant_id,
                username,
                display,
                role,
                String(fields.get("initial-password")),
                String(fields.get("confirm-password")),
              );
              form
                .querySelectorAll<HTMLInputElement>('input[type="password"]')
                .forEach((input) => {
                  input.value = "";
                });
              return intent;
            });
          }}
        >
          {!source && (
            <>
              <div className="baseline-fields">
                <label>
                  New username
                  <input
                    value={username}
                    onChange={(event) => setUsername(event.target.value)}
                    required
                    maxLength={254}
                    pattern="[a-z0-9][a-z0-9_.@+\-]*"
                    autoComplete="off"
                    spellCheck={false}
                  />
                </label>
                <label>
                  New display name
                  <input
                    value={display}
                    onChange={(event) => setDisplay(event.target.value)}
                    required
                    maxLength={400}
                  />
                </label>
              </div>
              <div className="baseline-fields">
                <label>
                  Initial password
                  <input
                    name="initial-password"
                    type="password"
                    autoComplete="new-password"
                    required
                    minLength={12}
                    maxLength={1024}
                  />
                </label>
                <label>
                  Confirm initial password
                  <input
                    name="confirm-password"
                    type="password"
                    autoComplete="new-password"
                    required
                    minLength={12}
                    maxLength={1024}
                  />
                </label>
              </div>
              <p className="small">
                Use a unique synthetic lab password of 12–512 characters. It is
                cleared from these fields when the review is prepared. Editing
                the draft requires entering it again.
              </p>
            </>
          )}
          {action !== "revoke" && (
            <label>
              Workspace role
              <select
                required
                value={role}
                onChange={(event) =>
                  setRole(event.target.value as UserRecord["role"] | "")
                }
              >
                <option value="">Choose a role</option>
                <option value="viewer">
                  Viewer · selected monitoring records
                </option>
                <option value="analyst">
                  Analyst · evidence and investigations
                </option>
                <option value="admin">
                  Administrator · configuration and access
                </option>
              </select>
            </label>
          )}
          {source && action === "access" && (
            <label className="radio-choice">
              <input
                type="checkbox"
                checked={active}
                onChange={(event) => setActive(event.target.checked)}
              />
              Account active
            </label>
          )}
          {action === "revoke" && (
            <p>
              Review the current account before revoking its browser sessions.
              No password or sensor credential changes.
            </p>
          )}
          <div className="dialog-actions">
            <button
              type="button"
              className="button secondary"
              onClick={gate.leave}
            >
              Cancel
            </button>
            <button className="button">Review user change</button>
          </div>
        </form>
      )}
    </>
  );
}
