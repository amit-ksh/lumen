"use client";

import { useEffect, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Settings01Icon, RefreshIcon } from "@hugeicons/core-free-icons";
import { ApiFailure, type Outputs } from "../lib/api/client.ts";
import type { SessionState } from "../lib/session.ts";
import { useSession } from "./session-provider";
import { ErrorPanel, Icon, Loading, PageHeading, Time } from "./ui";
import { Facts, Reference } from "./investigation-common";
import { RetentionSettings } from "./retention-settings";
import { DnsSettingsPanel } from "./dns-panel";
import { TenantProfilePanel } from "./tenant-profile";
import { OidcProvidersPanel } from "./oidc";
import {
  ConfigurationConsent,
  ConfigurationDialog,
  useConfigurationFlow,
  useConfigurationGate,
} from "./configuration-dialog";
import {
  buildSettingsChange,
  checkedWorkspaceContext,
  checkedWorkspaceSettings,
  sendSettingsIntent,
  type SettingsIntent,
  type SettingsReceipt,
  type WorkspaceSettings,
} from "./workspace-settings-intent.ts";

const contextOperation = "workspace_context_api_v1_workspace_context_get";
const settingsOperation = "workspace_settings_api_v1_settings_get";
type Read = typeof contextOperation | typeof settingsOperation;
function key(state: SessionState, operation: Read, scope = "shared") {
  return [state.epoch, state.user?.tenant_id, state.user?.id, operation, scope];
}
function useWorkspaceRead<K extends Read>(
  operation: K,
  check: (value: Outputs[K], tenant: string) => Outputs[K],
  scope = "shared",
) {
  const { session, state } = useSession();
  return useQuery<Outputs[K], ApiFailure>({
    queryKey: key(state, operation, scope),
    queryFn: async ({ signal }) => {
      if (state.status !== "ready" || !state.user)
        throw new ApiFailure("session_required", "not_sent");
      if (operation === settingsOperation && state.user.role !== "admin")
        throw new ApiFailure("forbidden", "not_sent");
      return check(
        await session.request(operation, {}, signal),
        state.user.tenant_id,
      );
    },
    enabled:
      state.status === "ready" &&
      (operation === contextOperation || state.user?.role === "admin"),
  });
}
export function WorkspaceLabel() {
  const context = useWorkspaceRead(contextOperation, checkedWorkspaceContext);
  return (
    <div
      className="workspace-context"
      role="group"
      aria-label="Workspace context"
      aria-busy={context.isFetching}
    >
      {context.isFetching || context.isPending ? (
        <span className="muted">Loading workspace…</span>
      ) : context.isError ? (
        <>
          <span>Workspace label unavailable</span>
          <button
            className="icon-button"
            aria-label="Refresh workspace context"
            onClick={() => void context.refetch()}
          >
            <Icon icon={RefreshIcon} size={18} />
          </button>
        </>
      ) : (
        <span role="status" aria-label="Workspace label">
          <bdi>{context.data.display_label}</bdi>
        </span>
      )}
    </div>
  );
}
export function WorkspaceSettingsScreen() {
  const { state } = useSession();
  return state.user?.role === "admin" ? (
    <SettingsWorkspace key={state.epoch} />
  ) : (
    <p className="form-notice" role="alert">
      Administrator access is required for workspace settings.
    </p>
  );
}
function SettingsWorkspace() {
  const { session, state } = useSession();
  const current = useWorkspaceRead(settingsOperation, checkedWorkspaceSettings);
  const [editing, setEditing] = useState(false);
  const [receipt, setReceipt] = useState<WorkspaceSettings>();
  function refresh() {
    setEditing(false);
    setReceipt(undefined);
    void current.refetch();
    void session.queries.invalidateQueries({
      queryKey: key(state, contextOperation),
    });
  }
  function saved(value: SettingsReceipt) {
    session.queries.setQueryData(key(state, contextOperation), value.context);
    session.queries.setQueryData(key(state, settingsOperation), value.settings);
    setEditing(false);
    setReceipt(value.settings);
  }
  return (
    <>
      <PageHeading
        eyebrow="Workspace administration"
        title="Settings"
        actions={
          <button
            className="button secondary"
            disabled={current.isFetching}
            onClick={refresh}
          >
            <Icon icon={RefreshIcon} size={18} /> Refresh settings
          </button>
        }
      >
        Review the workspace label, retention policies, and application
        boundaries.
      </PageHeading>
      <div className="visibility-note">
        <Icon icon={Settings01Icon} size={40} />
        <div>
          <strong>Presentation preferences</strong>
          <p>
            A label helps identify this synthetic workspace. It changes no
            tenant authority, evidence, capture coverage or medical-device
            behavior.
          </p>
        </div>
      </div>
      <div className="bento-columns bento-masonry">
        {current.isPending || current.isFetching ? (
          <Loading text="Loading current workspace settings…" />
        ) : current.isError ? (
          <ErrorPanel error={current.error} retry={refresh} />
        ) : (
          <>
            {receipt && (
              <p className="form-notice" role="status">
                Workspace label confirmed at version {receipt.version}. Full
                settings and shared context agree.
              </p>
            )}
            <section className="panel" aria-label="Workspace presentation">
              <div className="panel-heading">
                <h2>Workspace label</h2>
                <button className="button" onClick={() => setEditing(true)}>
                  Edit workspace label
                </button>
              </div>
              <Facts
                values={[
                  [
                    "Current label",
                    <bdi key="label">{current.data.display_label}</bdi>,
                  ],
                  [
                    "Workspace reference",
                    <Reference key="tenant" value={current.data.tenant_id} />,
                  ],
                  ["Settings version", current.data.version],
                  [
                    "Label origin",
                    current.data.origin === "tenant_registration"
                      ? "Inherited from tenant registration"
                      : "Administrator override",
                  ],
                  [
                    "Update actor",
                    current.data.updated_by ? (
                      <Reference key="actor" value={current.data.updated_by} />
                    ) : (
                      "No override recorded"
                    ),
                  ],
                  [
                    "Recorded update time",
                    <Time key="time" value={current.data.updated_at} />,
                  ],
                ]}
              />
              <p className="small">
                Version 0 is inherited registration data. Reading settings does
                not create an approval.
              </p>
            </section>
            <TenantProfilePanel />
            {state.user?.role === "admin" && <OidcProvidersPanel />}
            <BoundaryPanel retention={current.data.boundaries.retention} />
          </>
        )}
        <RetentionSettings
          refreshBoundary={() => {
            void session.queries.invalidateQueries({
              queryKey: key(state, contextOperation),
            });
            void session.queries.invalidateQueries({
              queryKey: key(state, settingsOperation),
            });
          }}
        />
        <DnsSettingsPanel />
      </div>
      {editing && (
        <ConfigurationDialog
          title="Edit workspace label"
          close={() => setEditing(false)}
          reconcile={refresh}
          description="Review this cosmetic workspace preference. Registration identity and application boundaries remain separate."
        >
          <SettingsLoader saved={saved} />
        </ConfigurationDialog>
      )}
    </>
  );
}
const retentionLabels = {
  not_configured: "Not configured",
  source_retention_disabled: "Completed-source retention disabled",
  source_retention_enabled: "Completed-source retention enabled",
} satisfies Record<WorkspaceSettings["boundaries"]["retention"], string>;

function BoundaryPanel({
  retention,
}: {
  retention: WorkspaceSettings["boundaries"]["retention"];
}) {
  return (
    <section className="panel" aria-label="Read-only application boundaries">
      <h2>Application boundaries</h2>
      <p>Read-only information about this synthetic lab workspace.</p>
      <Facts
        values={[
          ["Data mode", "Synthetic network metadata only"],
          ["External AI", "Disabled pending review"],
          ["Source registration", "Reviewed fixtures only"],
          ["DNS and SNI", "Unavailable pending boundary review"],
          ["Theme", "Light"],
          ["Retention policy", retentionLabels[retention]],
        ]}
      />
      <p className="small">
        These boundaries apply to this workspace. Changing the label leaves them
        in place.
      </p>
    </section>
  );
}
function SettingsLoader({
  saved,
}: {
  saved: (value: SettingsReceipt) => void;
}) {
  const gate = useConfigurationGate();
  const current = useWorkspaceRead(
    settingsOperation,
    checkedWorkspaceSettings,
    "configuration-review",
  );
  if (current.isPending || current.isFetching)
    return <Loading text="Checking the latest workspace label…" />;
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
  return <SettingsForm source={current.data} saved={saved} />;
}
function SettingsForm({
  source,
  saved,
}: {
  source: WorkspaceSettings;
  saved: (value: SettingsReceipt) => void;
}) {
  const { session } = useSession(),
    gate = useConfigurationGate();
  const [label, setLabel] = useState(source.display_label);
  const form = useRef<HTMLFormElement>(null),
    heading = useRef<HTMLHeadingElement>(null);
  const flow = useConfigurationFlow(
    gate,
    (intent: SettingsIntent) => sendSettingsIntent(session, intent),
    saved,
  );
  useEffect(() => {
    if (flow.intent) heading.current?.focus();
    else form.current?.querySelector<HTMLInputElement>("input")?.focus();
  }, [flow.intent]);
  return flow.intent ? (
    <form
      className="settings-review"
      onSubmit={(event) => void flow.publish(event)}
    >
      <h3 ref={heading} tabIndex={-1}>
        Review workspace label
      </h3>
      <Facts
        values={[
          [
            "Workspace reference",
            <Reference key="tenant" value={flow.intent.source.tenant_id} />,
          ],
          ["Reviewed version", flow.intent.source.version],
          [
            "Current label",
            <bdi key="before">{flow.intent.source.display_label}</bdi>,
          ],
          [
            "Requested label",
            <bdi key="after">{flow.intent.args.body.display_label}</bdi>,
          ],
        ]}
      />
      <p>
        A changed label records your administrator approval. An unchanged label
        preserves the existing version and provenance.
      </p>
      <ConfigurationConsent
        approvalLabel="I approve this workspace label."
        pending={flow.pending}
        error={flow.error}
        label="Approve workspace label"
        edit={flow.edit}
        gate={gate}
      />
    </form>
  ) : (
    <form
      ref={form}
      onSubmit={(event) =>
        flow.prepare(event, () => buildSettingsChange(source, label))
      }
    >
      <p className="small">
        Workspace version {source.version}. The latest owned settings were read
        for this review.
      </p>
      <label>
        Workspace display label
        <input
          value={label}
          onChange={(event) => setLabel(event.target.value)}
          required
          maxLength={400}
          autoComplete="off"
        />
      </label>
      <p className="small">
        Use 1-100 readable characters. This changes presentation only.
      </p>
      {flow.validation && (
        <p className="form-notice" role="alert">
          {flow.validation}
        </p>
      )}
      <div className="dialog-actions">
        <button type="button" className="button secondary" onClick={gate.leave}>
          Cancel
        </button>
        <button className="button">Review label change</button>
      </div>
    </form>
  );
}
