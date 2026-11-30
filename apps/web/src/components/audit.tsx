"use client";

import { useEffect, useState, type FormEvent } from "react";
import { useQuery } from "@tanstack/react-query";
import { Clock01Icon, ShieldKeyIcon } from "@hugeicons/core-free-icons";
import { EmptyState } from "./ui";
import { ApiFailure, type Inputs, type Outputs } from "../lib/api/client.ts";
import { AuditEpochPreview } from "./audit-epoch-preview";
import { useSession } from "./session-provider";
import { ErrorPanel, Icon, Loading, PageHeading, Time } from "./ui";
import {
  BackButton,
  Facts,
  RecordPager,
  Reference,
  usePages,
} from "./investigation-common";
import {
  checkedAuditPage,
  checkedAuditRecord,
  checkedAuditVerification,
  checkedAuditAnchors,
  auditFilters,
  type AuditFilters,
} from "./audit-read.ts";

type Read =
  | "audit_events_api_v1_audit_events_get"
  | "audit_event_detail_api_v1_audit_events__event_id__get"
  | "audit_verification_api_v1_audit_verify_get"
  | "audit_anchors_api_v1_audit_anchors_get";
function useAuditRead<K extends Read>(
  operation: K,
  args: Inputs[NoInfer<K>],
  check: (result: Outputs[K], tenant: string) => Outputs[K],
  enabled = true,
) {
  const { session, state } = useSession();
  return useQuery<Outputs[K], ApiFailure>({
    queryKey: [
      state.epoch,
      state.user?.tenant_id,
      state.user?.id,
      operation,
      args,
      "audit-review",
    ],
    queryFn: async ({ signal }) => {
      if (state.status !== "ready" || state.user?.role !== "admin")
        throw new ApiFailure("forbidden", "not_sent");
      return check(
        await session.request(operation, args, signal),
        state.user.tenant_id,
      );
    },
    enabled:
      enabled && state.status === "ready" && state.user?.role === "admin",
  });
}
export function Audit() {
  const { state } = useSession();
  return state.user?.role === "admin" ? (
    <AuditWorkspace />
  ) : (
    <p role="alert" className="form-notice">
      Administrator access is required for audit history.
    </p>
  );
}
function Caveat() {
  return (
    <div className="visibility-note">
      <Icon icon={Clock01Icon} size={40} />
      <div>
        <strong>Local application history · Synthetic lab</strong>
        <p>
          Reading an entry does not verify its integrity. A local chain check
          cannot rule out a privileged consistent rewrite without an independent
          anchor, or verify later appends. These records do not establish
          medical-device safety.
        </p>
      </div>
    </div>
  );
}
function AuditWorkspace() {
  const pages = usePages();
  const [filters, setFilters] = useState<AuditFilters>({});
  const [selected, setSelected] = useState<string>();
  useEffect(() => {
    if (!selected)
      document.querySelector<HTMLHeadingElement>("#main-content h1")?.focus();
  }, [selected]);
  const args = { ...filters, limit: 20, after: pages.after };
  const list = useAuditRead(
    "audit_events_api_v1_audit_events_get",
    { query: args },
    (value, tenant) => checkedAuditPage(value, tenant, args),
    !selected,
  );
  if (selected)
    return <AuditDetail id={selected} back={() => setSelected(undefined)} />;
  return (
    <>
      <PageHeading
        eyebrow="Workspace administration"
        title="Audit history"
        actions={
          <button
            className="button secondary"
            disabled={list.isFetching}
            onClick={() => void list.refetch()}
          >
            Refresh audit page
          </button>
        }
      >
        Recorded application actions, current tenant only. Newest sequence
        first.
      </PageHeading>
      <Caveat />
      <div className="bento-columns">
        <Verification />
        <section
          className="panel audit-controls"
          aria-label="Audit event filters"
        >
          <details className="audit-disclosure">
            <summary>
              Find an application action ·{" "}
              {Object.keys(filters).length
                ? "Filters applied"
                : "All recorded actions"}
            </summary>
            <AuditFilterForm
              filters={filters}
              apply={(value) => {
                pages.reset();
                setFilters(value);
              }}
            />
          </details>
        </section>
      </div>
      <AuditEpochPreview />
      <section className="panel" aria-label="Audit events">
        <h2>Recorded actions</h2>
        {list.isPending || list.isFetching ? (
          <Loading text="Loading recorded audit actions…" />
        ) : list.isError ? (
          <ErrorPanel error={list.error} retry={() => void list.refetch()} />
        ) : (
          <>
            {!list.data.items.length && (
              <EmptyState
                icon={Clock01Icon}
                title="No audit events match these filters."
                action={{
                  label: "Refresh",
                  run: () => void list.refetch(),
                }}
              >
                Widen the filters or the time range. An empty result is about
                these filters, not a statement that nothing happened.
              </EmptyState>
            )}
            <div className="table-scroll">
              <table>
                <caption className="sr-only">
                  Tenant application audit events, newest sequence first
                </caption>
                <thead>
                  <tr>
                    <th>Sequence</th>
                    <th>Action / resource</th>
                    <th>Actor</th>
                    <th>Recorded at</th>
                    <th>Review</th>
                  </tr>
                </thead>
                <tbody>
                  {list.data.items.map((row) => (
                    <tr key={row.id}>
                      <td>{row.sequence}</td>
                      <td>
                        <strong>{row.action}</strong>
                        <span className="cell-subtitle">
                          {row.resource_type}
                        </span>
                      </td>
                      <td>
                        {row.actor_type === "system" ? (
                          "System"
                        ) : (
                          <Reference value={row.actor_id} />
                        )}
                      </td>
                      <td>
                        <Time value={row.occurred_at} />
                      </td>
                      <td>
                        <button
                          className="text-button"
                          aria-label={"Review audit sequence " + row.sequence}
                          onClick={() => setSelected(row.id)}
                        >
                          Review →
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <RecordPager
              label="Audit events"
              pages={pages}
              next={list.data.next_cursor}
            />
          </>
        )}
      </section>
    </>
  );
}
const uuidPattern =
  "[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}";
function AuditFilterForm({
  apply,
  filters,
}: {
  apply: (filters: AuditFilters) => void;
  filters: AuditFilters;
}) {
  const [notice, setNotice] = useState("");
  const [draft, setDraft] = useState<Record<string, string>>({
    action: filters.action ?? "",
    resource_type: filters.resource_type ?? "",
    resource_id: filters.resource_id ?? "",
    actor_id: filters.actor_id ?? "",
  });
  const [error, setError] = useState("");
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setNotice("");
    setError("");
    try {
      apply(auditFilters(draft));
      setNotice("Filters applied.");
    } catch {
      setError(
        "Use a supported recorded action/type and complete UUID references.",
      );
    }
  }
  return (
    <form onSubmit={submit}>
      <div className="baseline-fields">
        <label>
          Exact audit action
          <input
            name="action"
            value={draft.action}
            onChange={(event) =>
              setDraft({ ...draft, action: event.target.value })
            }
            maxLength={64}
            pattern="[a-z][a-z0-9_.]{0,63}"
            placeholder="For example: user.created"
          />
        </label>
        <label>
          Exact resource type
          <input
            name="resource_type"
            value={draft.resource_type}
            onChange={(event) =>
              setDraft({ ...draft, resource_type: event.target.value })
            }
            maxLength={48}
            pattern="[a-z][a-z0-9_]{0,47}"
            placeholder="For example: user"
          />
        </label>
        <label>
          Resource reference
          <input
            name="resource_id"
            value={draft.resource_id}
            onChange={(event) =>
              setDraft({ ...draft, resource_id: event.target.value })
            }
            maxLength={36}
            pattern={uuidPattern}
            autoComplete="off"
          />
        </label>
        <label>
          Actor reference
          <input
            name="actor_id"
            value={draft.actor_id}
            onChange={(event) =>
              setDraft({ ...draft, actor_id: event.target.value })
            }
            maxLength={36}
            pattern={uuidPattern}
            autoComplete="off"
          />
        </label>
      </div>
      <p className="small">
        Use recorded action/type values and UUID references. Blank fields
        include all recorded values; unavailable fields are not guessed.
      </p>
      <div className="dialog-actions">
        <button
          type="button"
          className="button secondary"
          onClick={() => {
            apply({});
            setDraft({
              action: "",
              resource_type: "",
              resource_id: "",
              actor_id: "",
            });
            setError("");
            setNotice("Filters cleared.");
          }}
        >
          Clear audit filters
        </button>
        <button className="button">Apply audit filters</button>
      </div>
      {notice && <p role="status">{notice}</p>}
      {error && (
        <p role="alert" className="form-notice">
          {error}
        </p>
      )}
    </form>
  );
}
function Verification() {
  const [bound, setBound] = useState(10000);
  const check = useAuditRead(
    "audit_verification_api_v1_audit_verify_get",
    { query: { max_entries: bound } },
    (value, tenant) => checkedAuditVerification(value, tenant, bound),
    false,
  );
  const result = check.data;
  const anchors = useAuditRead(
    "audit_anchors_api_v1_audit_anchors_get",
    {},
    (value) => checkedAuditAnchors(value),
  );
  return (
    <section
      className="panel audit-controls chain-card"
      aria-label="Local audit verification"
    >
      <div className="chain-head">
        <Icon icon={ShieldKeyIcon} size={30} />
        <div>
          <strong>Local audit chain</strong>
          <p>
            {!check.isFetched || check.isError
              ? "Not yet checked in this session."
              : result?.status === "verified"
                ? "Last check passed at the recorded head. This is not an independent anchor."
                : result?.status === "invalid"
                  ? "Last check found an inconsistency. Review the result below."
                  : "Last check was incomplete. No integrity result is available."}
          </p>
        </div>
      </div>
      <AnchorStatus anchors={anchors} />
      <details className="audit-disclosure">
        <summary>Check the local chain · Read-only</summary>
        <p>
          Request a bounded read-only check. It does not repair history or
          create an independent anchor. Verification is limited to six requests
          per user per minute.
        </p>
        <label htmlFor="audit-check-bound">Maximum entries to check</label>
        <select
          id="audit-check-bound"
          value={bound}
          onChange={(event) => setBound(Number(event.target.value))}
          disabled={check.isFetching}
        >
          <option value={10000}>10,000 entries</option>
          <option value={1000}>1,000 entries</option>
          <option value={100}>100 entries</option>
          <option value={1}>1 entry</option>
        </select>
        <div className="case-actions">
          <button
            className="button"
            disabled={check.isFetching}
            onClick={() => void check.refetch()}
          >
            Run local chain check
          </button>
        </div>
        {check.isFetching ? (
          <Loading text="Checking the bounded local chain…" />
        ) : !check.isFetched ? (
          <p className="form-notice">
            No local check requested for this bound in this session.
          </p>
        ) : check.isError ? (
          <ErrorPanel error={check.error} retry={() => void check.refetch()} />
        ) : (
          result && (
            <div
              className="audit-check-result"
              aria-label="Last requested local check"
              role="status"
            >
              <h2>
                {result.status === "verified"
                  ? "Local chain verified at the recorded head"
                  : result.status === "invalid"
                    ? "Local chain check found an inconsistency"
                    : "Local chain check incomplete"}
              </h2>
              <p>
                {result.status === "verified"
                  ? "This result covers only the recorded head below, not subsequent actions or privileged consistent rewrites."
                  : result.status === "invalid"
                    ? "The local history does not match its recorded chain. Preserve the evidence and investigate Lumen audit storage and access; this does not establish a medical-device compromise."
                    : "The recorded head exceeds the requested bound. No complete integrity result is available; the limit is not evidence of tampering."}
              </p>
              <Facts
                values={[
                  [
                    "Checked at",
                    <Time key="checked-at" value={result.checked_at} />,
                  ],
                  ["Recorded head sequence", result.head_sequence],
                  ["Entries checked", String(result.checked_count)],
                  ["Requested bound", String(result.max_entries)],
                  [
                    "Result code",
                    result.failure_code ??
                      "No inconsistency found within this check",
                  ],
                  [
                    "Recorded head hash",
                    <Reference key="head-hash" value={result.head_hash} />,
                  ],
                ]}
              />
            </div>
          )
        )}
      </details>
    </section>
  );
}
const anchorText = {
  none: "No anchor has been recorded for this tenant.",
  current: "The recorded head matches the latest anchor.",
  behind: "Newer entries exist since the latest anchor.",
  truncated:
    "The recorded chain is shorter than the latest anchor. Preserve the evidence and investigate Lumen audit storage and access; this does not establish a medical-device compromise.",
  mismatch:
    "The entry at the anchored position differs from the anchor. Preserve the evidence and investigate Lumen audit storage and access; this does not establish a medical-device compromise.",
} as const;
function AnchorStatus({
  anchors,
}: {
  anchors: ReturnType<
    typeof useAuditRead<"audit_anchors_api_v1_audit_anchors_get">
  >;
}) {
  const data = anchors.data;
  return (
    <div className="audit-check-result" aria-label="Audit anchor status">
      <h2>Anchor status · Local lab; independent custody gated</h2>
      {anchors.isError ? (
        <p role="alert">
          Anchor status is unavailable. The chain check below is unaffected.
        </p>
      ) : !data ? (
        <p>Reading anchor status…</p>
      ) : (
        <>
          <p role="status">{anchorText[data.status.state]}</p>
          <p>
            Anchors are signed chain heads written to a lab object-lock bucket.
            They are recorded by an operator command; this page shows the
            database record, and the bucket itself is checked with the
            independent verifier command. Lab custody is not independent.
          </p>
          <Facts
            values={[
              ["Anchors recorded", String(data.status.anchor_count)],
              [
                "Latest anchored sequence",
                data.status.anchored_sequence ?? "None",
              ],
              [
                "Latest anchored at",
                data.status.anchored_at ? (
                  <Time key="anchored-at" value={data.status.anchored_at} />
                ) : (
                  "None"
                ),
              ],
              [
                "Retained until",
                data.status.retain_until ? (
                  <Time key="retain-until" value={data.status.retain_until} />
                ) : (
                  "None"
                ),
              ],
              [
                "Entries since latest anchor",
                data.status.events_since_anchor ?? "Not applicable",
              ],
            ]}
          />
        </>
      )}
    </div>
  );
}
function AuditDetail({ id, back }: { id: string; back: () => void }) {
  const query = useAuditRead(
    "audit_event_detail_api_v1_audit_events__event_id__get",
    { path: { event_id: id } },
    (value, tenant) => checkedAuditRecord(value, tenant, id),
  );
  useEffect(() => {
    document.querySelector<HTMLHeadingElement>("#main-content h1")?.focus();
  }, []);
  const row = query.data;
  return (
    <>
      <BackButton label="Back to audit history" back={back} />
      <PageHeading
        eyebrow="Recorded application action"
        title="Audit event"
        actions={
          <button
            className="button secondary"
            disabled={query.isFetching}
            onClick={() => void query.refetch()}
          >
            Refresh audit event
          </button>
        }
      >
        Original minimized metadata and chain references.
      </PageHeading>
      <Caveat />
      {query.isPending || query.isFetching ? (
        <Loading />
      ) : query.isError ? (
        <ErrorPanel error={query.error} retry={() => void query.refetch()} />
      ) : (
        row && (
          <section className="panel" aria-label="Audit event details">
            <h2>Recorded action</h2>
            <Facts
              values={[
                ["Sequence", row.sequence],
                ["Action", row.action],
                ["Recorded at", <Time key="at" value={row.occurred_at} />],
                ["Actor type", row.actor_type],
                [
                  "Actor reference",
                  row.actor_type === "system" ? (
                    "System actor"
                  ) : (
                    <Reference key="actor" value={row.actor_id} />
                  ),
                ],
                ["Resource type", row.resource_type],
                [
                  "Resource reference",
                  <Reference key="resource" value={row.resource_id} />,
                ],
                ["Outcome", row.metadata.outcome],
                ["Reason code", row.metadata.reason_code],
                [
                  "Changed field names",
                  row.metadata.fields_changed.join(", ") ||
                    "No field names recorded",
                ],
                ["Encoding version", String(row.encoding_version)],
                [
                  "Request reference",
                  <Reference key="request" value={row.request_id} />,
                ],
                ["Event reference", <Reference key="event" value={row.id} />],
                [
                  "Previous entry hash",
                  <Reference key="previous" value={row.previous_hash} />,
                ],
                [
                  "Recorded entry hash",
                  <Reference key="entry" value={row.entry_hash} />,
                ],
              ]}
            />
            {"investigation_retirement_sha256" in row.metadata && (
              <Facts
                values={[
                  [
                    "Retirement receipt hash",
                    <Reference
                      key="retirement"
                      value={row.metadata.investigation_retirement_sha256}
                    />,
                  ],
                ]}
              />
            )}
            {"audit_epoch_seal_sha256" in row.metadata && (
              <Facts
                values={[
                  [
                    "Audit epoch seal fingerprint",
                    <Reference
                      key="epoch-seal"
                      value={row.metadata.audit_epoch_seal_sha256}
                    />,
                  ],
                ]}
              />
            )}
            {"export" in row.metadata && (
              <>
                <h2>Prepared metadata CSV</h2>
                <Facts
                  values={[
                    ["Selected resource", row.metadata.export.resource],
                    ["Selected rows", String(row.metadata.export.record_count)],
                    [
                      "Column version",
                      String(row.metadata.export.columns_version),
                    ],
                    [
                      "Selection hash",
                      <Reference
                        key="selection"
                        value={row.metadata.export.selection_sha256}
                      />,
                    ],
                    [
                      "CSV content hash",
                      <Reference
                        key="csv"
                        value={row.metadata.export.content_sha256}
                      />,
                    ],
                  ]}
                />
                <p className="small">
                  Preparation was recorded. This does not confirm delivery or
                  deletion of a local file. Selected IDs and CSV content are not
                  stored in this audit.
                </p>
              </>
            )}
            <p className="small">
              Field names and reason codes describe the action. Original
              passwords, credentials, notes and request contents are not
              included.
            </p>
          </section>
        )
      )}
    </>
  );
}
