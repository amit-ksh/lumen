"use client";

import {
  useId,
  useLayoutEffect,
  useRef,
  useState,
  type FormEvent,
} from "react";
import { useQuery } from "@tanstack/react-query";
import { Bookmark01Icon, RefreshIcon } from "@hugeicons/core-free-icons";
import { ApiFailure } from "../lib/api/client.ts";
import { ConfigurationValidation } from "./configuration-values.ts";
import { useSession } from "./session-provider";
import { SavedFilterRetention } from "./saved-filter-retention";
import { ErrorPanel, Icon, Loading } from "./ui";
import {
  checkedSavedPage,
  freshSavedFilter,
  mutateSavedFilter,
  savedSelection,
  type SavedChange,
  type SavedPage,
  type SavedResource,
  type SavedSelection,
} from "./saved-filter-intent.ts";

export function SavedFilters({
  resource,
  filters,
  apply,
}: {
  resource: SavedResource;
  filters: Record<string, unknown>;
  apply: (selection: SavedSelection) => void;
}) {
  const { session, state } = useSession();
  const heading = useId();
  const status = useRef<HTMLParagraphElement>(null);
  const [notice, setNotice] = useState("");
  const [review, setReview] = useState(false);
  const [error, setError] = useState("");
  const key = [
    state.epoch,
    state.user?.tenant_id,
    state.user?.id,
    "private-saved-filters",
    resource,
  ];
  const allowed =
    state.status === "ready" &&
    !!state.user &&
    (resource !== "events" || state.user.role !== "viewer");
  const query = useQuery({
    queryKey: key,
    queryFn: async ({ signal }) => {
      if (!state.user) throw new ApiFailure("session_required", "not_sent");
      return checkedSavedPage(
        await session.request(
          "saved_filters_api_v1_saved_filters_get",
          { query: { resource } },
          signal,
        ),
        state.user,
        resource,
      );
    },
    enabled: allowed,
  });
  if (!allowed) return null;
  function refresh() {
    setNotice("");
    void query.refetch().then((result) => {
      if (result.isSuccess) {
        setReview(false);
        setError("");
        setNotice("Saved filters refreshed.");
        status.current?.focus();
      }
    });
  }
  function confirmed(page: SavedPage, action: SavedChange["action"]) {
    session.queries.setQueryData(key, page);
    setReview(false);
    setError("");
    setNotice(
      action === "delete"
        ? "Saved filter deletion confirmed."
        : "Saved filter confirmed.",
    );
    status.current?.focus();
  }
  function applied(selection: SavedSelection) {
    apply(selection);
    setNotice("Saved filter applied.");
    status.current?.focus();
  }
  return (
    <section className="panel saved-filters" aria-labelledby={heading}>
      <div className="saved-filter-heading">
        <Icon icon={Bookmark01Icon} size={36} />
        <div>
          <h2 id={heading}>Saved filters</h2>
          <p className="small muted">
            Private to your account for {resource}. Only applied filters are
            saved; draft fields and results are excluded. Time bounds stay
            fixed.
          </p>
        </div>
      </div>
      <button
        className="button secondary"
        disabled={query.isFetching}
        onClick={refresh}
      >
        <Icon icon={RefreshIcon} />
        Refresh saved filters
      </button>
      <SavedFilterRetention />
      <p className="small" role="status" tabIndex={-1} ref={status}>
        {notice}
      </p>
      {query.isFetching || query.isPending ? (
        <Loading text="Loading your private saved filters…" />
      ) : query.isError ? (
        <ErrorPanel error={query.error} retry={refresh} />
      ) : (
        <SavedFilterEditor
          key={
            resource +
            ":" +
            state.epoch +
            ":" +
            query.dataUpdatedAt +
            ":" +
            JSON.stringify(filters)
          }
          resource={resource}
          filters={filters}
          page={query.data}
          apply={applied}
          confirmed={confirmed}
          review={review}
          setReview={setReview}
          setError={setError}
        />
      )}
      {review && !error && (
        <p className="small">
          A change is pending or unconfirmed. Refresh saved filters before
          another attempt.
        </p>
      )}
      {!!error && (
        <div className="action-error" role="alert">
          <strong>Saved filter action needs review.</strong>
          <p>{error}</p>
          {review && (
            <p>
              Refresh saved filters and review the current list before another
              attempt. No change is retried automatically.
            </p>
          )}
        </div>
      )}
    </section>
  );
}
function SavedFilterEditor({
  resource,
  filters,
  page,
  apply,
  confirmed,
  review,
  setReview,
  setError,
}: {
  resource: SavedResource;
  filters: Record<string, unknown>;
  page: SavedPage;
  apply: (selection: SavedSelection) => void;
  confirmed: (page: SavedPage, action: SavedChange["action"]) => void;
  review: boolean;
  setReview: (value: boolean) => void;
  setError: (message: string) => void;
}) {
  const { session } = useSession();
  const [id, setId] = useState("");
  const [name, setName] = useState("");
  const [deleting, setDeleting] = useState(false);
  const [busy, setBusy] = useState(false);
  const mounted = useRef(false),
    active = useRef<AbortController | undefined>(undefined);
  const selected = page.items.find((row) => row.id === id);
  useLayoutEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
      active.current?.abort();
    };
  }, []);
  async function run(action: "apply" | SavedChange["action"]) {
    if (active.current || review || (action !== "create" && !selected)) return;
    const controller = new AbortController(),
      authority = session.getSnapshot();
    active.current = controller;
    setBusy(true);
    setError("");
    try {
      if (action === "apply") {
        const fresh = await freshSavedFilter(
          session,
          selected!,
          controller.signal,
        );
        if (
          mounted.current &&
          !controller.signal.aborted &&
          session.getSnapshot() === authority
        )
          apply(fresh.selection);
      } else {
        const change: SavedChange =
          action === "delete"
            ? { action, source: selected! }
            : action === "update"
              ? {
                  action,
                  source: selected!,
                  name,
                  selection: savedSelection(resource, filters),
                }
              : { action, name, selection: savedSelection(resource, filters) };
        setReview(true);
        const updated = await mutateSavedFilter(
          session,
          change,
          controller.signal,
        );
        if (
          mounted.current &&
          !controller.signal.aborted &&
          session.getSnapshot() === authority
        )
          confirmed(updated, action);
      }
    } catch (failure) {
      if (
        mounted.current &&
        !controller.signal.aborted &&
        session.getSnapshot() === authority
      ) {
        setError(
          failure instanceof ConfigurationValidation
            ? failure.message
            : failure instanceof ApiFailure && failure.outcome !== "unknown"
              ? failure.message
              : "The result was not confirmed. A change may have been saved.",
        );
        setReview(!(failure instanceof ConfigurationValidation));
      }
    } finally {
      if (active.current === controller) active.current = undefined;
      if (mounted.current) setBusy(false);
    }
  }
  function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void run("create");
  }
  return (
    <>
      <div className="saved-filter-choice">
        <label>
          Saved {resource} filter
          <select
            value={id}
            disabled={busy || review}
            onChange={(event) => {
              const next = page.items.find(
                (row) => row.id === event.target.value,
              );
              setId(next?.id ?? "");
              setName(next?.name ?? "");
              setDeleting(false);
              setError("");
            }}
          >
            <option value="">
              {page.items.length
                ? "Choose a private filter"
                : "No saved filters yet"}
            </option>
            {page.items.map((row) => (
              <option key={row.id} value={row.id}>
                {row.name}
              </option>
            ))}
          </select>
        </label>
        <button
          className="button secondary"
          disabled={busy || review || !selected}
          onClick={() => void run("apply")}
        >
          Apply saved filter
        </button>
      </div>
      <details>
        <summary>Save or manage a filter</summary>
        <form onSubmit={save}>
          <fieldset disabled={busy || review} className="saved-filter-fields">
            <legend className="sr-only">Private filter preferences</legend>
            <label>
              Filter name
              <input
                value={name}
                onChange={(event) => setName(event.target.value)}
                required
                maxLength={256}
                autoComplete="off"
                spellCheck={false}
              />
            </label>
            <p className="small muted">
              1 to 64 normalized characters. Up to 50 saved filters per
              resource.
            </p>
            <div className="form-actions">
              <button
                type="submit"
                className="button"
                disabled={page.items.length >= 50}
              >
                <Icon icon={Bookmark01Icon} />
                Save as new filter
              </button>
              <button
                type="button"
                className="button secondary"
                disabled={!selected}
                onClick={() => void run("update")}
              >
                Replace saved filter
              </button>
              <button
                type="button"
                className="button secondary"
                disabled={!selected}
                onClick={() => setDeleting(true)}
              >
                Delete saved filter
              </button>
            </div>
            {selected && (
              <p className="small">
                Replacement uses this name and the currently applied filters for
                the selected preference (version {selected.version}).
              </p>
            )}
            {deleting && selected && (
              <div className="form-notice">
                <p>
                  Delete the private filter <strong>{selected.name}</strong>?
                  Its saved predicates will be removed. Audit references and
                  backups may remain.
                </p>
                <div className="form-actions">
                  <button
                    type="button"
                    className="button"
                    onClick={() => void run("delete")}
                  >
                    Confirm filter deletion
                  </button>
                  <button
                    type="button"
                    className="button secondary"
                    onClick={() => setDeleting(false)}
                  >
                    Keep saved filter
                  </button>
                </div>
              </div>
            )}
          </fieldset>
        </form>
      </details>
      {busy && <p className="small">Checking the saved-filter result…</p>}
    </>
  );
}
