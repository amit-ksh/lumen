"use client";

import { useState } from "react";
import {
  InformationCircleIcon,
  UserGroupIcon,
} from "@hugeicons/core-free-icons";
import { EmptyState } from "./ui";
import { useSession } from "./session-provider";
import {
  ErrorPanel,
  Icon,
  Loading,
  PageHeading,
  Pagination,
  useResource,
} from "./ui";
import { UserEditor } from "./user-editor";
import type { UserAction, UserReceipt } from "./user-intent.ts";

export function Users() {
  const { state } = useSession();
  return state.user?.role === "admin" ? (
    <UserWorkspace />
  ) : (
    <p className="form-notice" role="alert">
      Administrator access is required for workspace users.
    </p>
  );
}
function UserWorkspace() {
  const { session } = useSession();
  const [cursors, setCursors] = useState<(string | undefined)[]>([undefined]);
  const [selected, setSelected] = useState<string>();
  const [create, setCreate] = useState(false);
  const list = useResource(
    "users_api_v1_users_get",
    { query: { limit: 20, after: cursors.at(-1) } },
    !selected,
  );
  function refresh() {
    setCreate(false);
    void session.queries.invalidateQueries({ refetchType: "none" });
    if (cursors.length === 1) void list.refetch();
    setCursors([undefined]);
  }
  function saved(receipt: UserReceipt) {
    setCreate(false);
    void session.queries.invalidateQueries({ refetchType: "none" });
    setSelected(receipt.user.id);
  }
  if (selected)
    return <UserDetail id={selected} back={() => setSelected(undefined)} />;
  return (
    <>
      <PageHeading
        eyebrow="Workspace administration"
        title="Users"
        actions={
          <div className="heading-actions">
            <button
              className="button secondary"
              disabled={list.isFetching}
              onClick={refresh}
            >
              Refresh users
            </button>
            <button className="button" onClick={() => setCreate(true)}>
              Create workspace user
            </button>
          </div>
        }
      >
        Manage synthetic lab accounts and browser access.
      </PageHeading>
      <div className="bento-users">
        <section className="panel">
          <h2>Workspace accounts</h2>
          {list.isPending || list.isFetching ? (
            <Loading />
          ) : list.isError ? (
            <ErrorPanel error={list.error} retry={refresh} />
          ) : (
            <>
              {!list.data.items.length && (
                <EmptyState
                  icon={UserGroupIcon}
                  title="No accounts on this page."
                  action={{ label: "Refresh", run: refresh }}
                >
                  Create an account to give someone access. Roles decide what
                  each person can read or change.
                </EmptyState>
              )}
              <div className="table-scroll">
                <table>
                  <caption className="sr-only">
                    Registered workspace users
                  </caption>
                  <thead>
                    <tr>
                      <th>Account</th>
                      <th>Role</th>
                      <th>Access</th>
                      <th>Version</th>
                      <th>Review</th>
                    </tr>
                  </thead>
                  <tbody>
                    {list.data.items.map((user) => (
                      <tr key={user.id}>
                        <td>
                          <strong>{user.display_name}</strong>
                          <span className="cell-subtitle">{user.username}</span>
                        </td>
                        <td>{user.role}</td>
                        <td>{user.active ? "Active" : "Inactive"}</td>
                        <td>{user.version}</td>
                        <td>
                          <button
                            className="text-button"
                            aria-label={"Review user " + user.username}
                            onClick={() => setSelected(user.id)}
                          >
                            Review →
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <Pagination
                label="Workspace user pages"
                hasNext={!!list.data.next_cursor}
                hasPrevious={cursors.length > 1}
                next={() => setCursors([...cursors, list.data.next_cursor!])}
                previous={() => setCursors(cursors.slice(0, -1))}
              />
            </>
          )}
        </section>
        <aside className="users-side" aria-label="Workspace permissions">
          <div className="visibility-note">
            <Icon icon={InformationCircleIcon} size={40} />
            <div>
              <strong>Workspace permissions</strong>
              <p>
                Roles control access to Lumen records. They do not grant
                medical-device control. Keep at least one active administrator.
              </p>
            </div>
          </div>
          {list.data && (
            <section className="panel role-mix">
              <h2>Accounts on this page</h2>
              <dl>
                <dt>Administrator accounts</dt>
                <dd>
                  {list.data.items.filter((u) => u.role === "admin").length}
                </dd>
                <dt>Analyst accounts</dt>
                <dd>
                  {list.data.items.filter((u) => u.role === "analyst").length}
                </dd>
                <dt>Viewer accounts</dt>
                <dd>
                  {list.data.items.filter((u) => u.role === "viewer").length}
                </dd>
                <dt>Inactive accounts</dt>
                <dd>{list.data.items.filter((u) => !u.active).length}</dd>
              </dl>
              <p className="small muted">Counts cover the loaded page only.</p>
            </section>
          )}
        </aside>
      </div>
      {create && (
        <UserEditor
          close={() => setCreate(false)}
          refresh={refresh}
          saved={saved}
        />
      )}
    </>
  );
}
function UserDetail({ id, back }: { id: string; back: () => void }) {
  const { session, state } = useSession();
  const query = useResource("user_detail_api_v1_users__user_id__get", {
    path: { user_id: id },
  });
  const [editing, setEditing] = useState<UserAction>();
  const [receipt, setReceipt] = useState<UserReceipt>();
  function refresh() {
    setEditing(undefined);
    void session.queries.invalidateQueries({ refetchType: "none" });
    void query.refetch();
  }
  function saved(result: UserReceipt) {
    setReceipt(result);
    refresh();
  }
  const user = query.data;
  return (
    <>
      <button className="text-button back-link" onClick={back}>
        ← Back to users
      </button>
      <PageHeading
        eyebrow="Workspace account"
        title={user?.display_name ?? "User review"}
        actions={
          <button
            className="button secondary"
            disabled={query.isFetching}
            onClick={refresh}
          >
            Refresh user record
          </button>
        }
      >
        {user?.username ?? "Current permissions and session access"}
      </PageHeading>
      {receipt && (
        <p className="form-notice" role="status">
          {receipt.kind === "revoke"
            ? "Session revocation response acknowledged for this account. No per-session count is supplied; active accounts may sign in again."
            : "Account permissions confirmed at version " +
              receipt.user.version +
              "."}
        </p>
      )}
      {query.isPending || query.isFetching ? (
        <Loading />
      ) : query.isError || !user ? (
        <ErrorPanel error={query.error} retry={refresh} />
      ) : (
        <section className="panel" aria-label="Workspace user details">
          <h2>Account permissions</h2>
          <dl className="record-facts">
            <div>
              <dt>Display name</dt>
              <dd>{user.display_name}</dd>
            </div>
            <div>
              <dt>Username</dt>
              <dd>{user.username}</dd>
            </div>
            <div>
              <dt>Role</dt>
              <dd>{user.role}</dd>
            </div>
            <div>
              <dt>Access state</dt>
              <dd>{user.active ? "Active" : "Inactive"}</dd>
            </div>
            <div>
              <dt>Account version</dt>
              <dd>{user.version}</dd>
            </div>
            <div>
              <dt>Account reference</dt>
              <dd className="break-id">{user.id}</dd>
            </div>
          </dl>
          {user.id === state.user?.id && (
            <p className="form-notice">
              This is your current account. Changed permissions or session
              revocation require sign-in again.
            </p>
          )}
          <p>
            A changed role or active state revokes existing sessions. Session
            revocation alone does not prevent new sign-in for an active account.
            Passwords are never returned by this view.
          </p>
          <div className="case-actions">
            {user.version < 2 ** 31 - 1 && (
              <button
                className="button secondary"
                onClick={() => setEditing("access")}
              >
                Change user access
              </button>
            )}
            <button
              className="button quiet"
              onClick={() => setEditing("revoke")}
            >
              Revoke user sessions
            </button>
          </div>
          {editing && (
            <UserEditor
              user={user}
              action={editing}
              close={() => setEditing(undefined)}
              refresh={refresh}
              saved={saved}
            />
          )}
        </section>
      )}
    </>
  );
}
