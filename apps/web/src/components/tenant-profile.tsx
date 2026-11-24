"use client";

import { useState, type FormEvent } from "react";
import { ApiFailure, type Outputs } from "../lib/api/client.ts";
import { useSession } from "./session-provider";
import { Facts, Reference } from "./investigation-common";
import { ActionError, ErrorPanel, Loading, Time, useResource } from "./ui";

type Profile = Outputs["tenant_profile_api_v1_tenant_get"];

function validName(value: string) {
  const trimmed = value.trim();
  return (
    value.isWellFormed() &&
    trimmed.length > 0 &&
    [...trimmed].length <= 100 &&
    !/\p{Cc}/u.test(value)
  );
}

/**
 * The signed-in user's own tenant profile (F5). Administrators may change the display name only;
 * the workspace identifier, lifecycle state and everything else are operator-managed and shown
 * read-only. Operator commands (onboard, suspend, resume) are CLI-only and not offered here.
 */
export function TenantProfilePanel() {
  const { session, state } = useSession();
  const admin = state.user?.role === "admin";
  const profile = useResource(
    "tenant_profile_api_v1_tenant_get",
    {},
    true,
    "tenant-profile",
  );
  const [editing, setEditing] = useState(false);
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState<unknown>();
  const [notice, setNotice] = useState("");
  const [validation, setValidation] = useState("");

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    setValidation("");
    setFailure(undefined);
    if (!validName(name)) {
      setValidation("Use 1-100 readable characters without control codes.");
      return;
    }
    setBusy(true);
    try {
      await session.request("update_tenant_api_v1_tenant_patch", {
        body: { display_name: name.trim() },
      });
      setEditing(false);
      setNotice("Tenant name saved.");
      await profile.refetch();
    } catch (error) {
      setFailure(error);
    } finally {
      setBusy(false);
    }
  }

  const data: Profile | undefined = profile.data;
  const mismatch = data !== undefined && data.id !== state.user?.tenant_id;
  return (
    <section className="panel" aria-label="Tenant profile">
      <div className="panel-heading">
        <h2>Tenant profile</h2>
        {admin && data && !mismatch && !editing && (
          <button
            className="button"
            onClick={() => {
              setName(data.display_name);
              setNotice("");
              setEditing(true);
            }}
          >
            Edit tenant name
          </button>
        )}
      </div>
      {profile.isPending ? (
        <Loading text="Loading the tenant profile…" />
      ) : profile.isError ? (
        <ErrorPanel
          error={profile.error}
          retry={() => void profile.refetch()}
        />
      ) : !data || mismatch ? (
        <ErrorPanel
          error={new ApiFailure("invalid_response", "unknown")}
          retry={() => void profile.refetch()}
        />
      ) : (
        <>
          {notice && (
            <p className="form-notice" role="status">
              {notice}
            </p>
          )}
          <Facts
            values={[
              ["Display name", <bdi key="name">{data.display_name}</bdi>],
              ["Workspace identifier", <bdi key="slug">{data.slug}</bdi>],
              ["Tenant reference", <Reference key="id" value={data.id} />],
              [
                "Lifecycle state",
                data.lifecycle_state === "active" ? "Active" : "Suspended",
              ],
              ["Created", <Time key="created" value={data.created_at} />],
            ]}
          />
          {editing && (
            <form onSubmit={(event) => void save(event)}>
              <label>
                Tenant display name
                <input
                  value={name}
                  onChange={(event) => setName(event.target.value)}
                  required
                  maxLength={400}
                  autoComplete="off"
                  autoFocus
                />
              </label>
              <p className="small">
                Use 1-100 readable characters. Only the display name can be
                changed here.
              </p>
              {validation && (
                <p className="form-notice" role="alert">
                  {validation}
                </p>
              )}
              <ActionError error={failure} />
              <div className="dialog-actions">
                <button
                  type="button"
                  className="button secondary"
                  onClick={() => setEditing(false)}
                >
                  Cancel
                </button>
                <button className="button" disabled={busy}>
                  {busy ? "Saving…" : "Save tenant name"}
                </button>
              </div>
            </form>
          )}
          <p className="small">
            Tenant creation, suspension and resumption are local operator tasks
            and are not available in the browser. Suspension is an
            administrative state. It is not a finding about any device or
            network.
          </p>
        </>
      )}
    </section>
  );
}
