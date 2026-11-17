"use client";

import { useEffect, useId, useRef, useState, type FormEvent } from "react";
import { NoteEditIcon, ViewIcon } from "@hugeicons/core-free-icons";
import { NoteContent } from "./note-content";
import { ApiFailure } from "../lib/api/client.ts";
import { useSession } from "./session-provider";
import { ActionError, Icon } from "./ui";
import {
  Reference,
  statusLabels,
  type Alert,
  type Incident,
  type Receipt,
} from "./investigation-common";
import { AlertPicker, AssigneePicker, type Assignee } from "./workflow-pickers";
import {
  buildIntent,
  DraftValidation,
  normalizeWorkflowText,
  ReceiptMismatch,
  sendIntent,
  type WorkflowAction,
  type WorkflowIntent,
} from "./workflow-intent";

function title(action: WorkflowAction) {
  switch (action.type) {
    case "create":
      return "Create a manual investigation";
    case "note":
      return "Add an investigation note";
    case "attach":
      return "Attach an existing alert";
    case "assign":
      return "Change investigation assignment";
    case "reopen":
      return "Reopen this investigation";
    case "status":
      return action.status === "resolved"
        ? "Resolve this investigation"
        : "Mark as " + statusLabels[action.status].toLowerCase();
  }
}

function PlainField({
  name,
  label,
  maximum,
  multiline = false,
  initial = "",
}: {
  name: string;
  label: string;
  maximum: number;
  multiline?: boolean;
  initial?: string;
}) {
  const hint = useId();
  const control = useId();
  const [count, setCount] = useState(
    () => [...normalizeWorkflowText(initial)].length,
  );
  const common = {
    id: control,
    name,
    required: true,
    maxLength: 65_536,
    "aria-describedby": hint,
    autoComplete: "off",
    spellCheck: false,
    defaultValue: initial,
    onChange: (
      event: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>,
    ) => setCount([...normalizeWorkflowText(event.target.value)].length),
  };
  return (
    <div className="workflow-field">
      <label htmlFor={control}>{label}</label>
      {multiline ? (
        <textarea {...common} rows={name === "body" ? 6 : 4} />
      ) : (
        <input {...common} />
      )}
      <span
        id={hint}
        className={"small" + (count > maximum ? " field-invalid" : " muted")}
      >
        {count} / {maximum} normalized characters
      </span>
    </div>
  );
}

export function WorkflowDialog({
  action,
  target,
  saved,
  close,
  review,
  initialNote,
}: {
  action: WorkflowAction;
  target?: Incident;
  saved: (receipt: Receipt) => void;
  close: () => void;
  review: () => void;
  initialNote?: string;
}) {
  const { session, state } = useSession();
  const epoch = state.epoch;
  const dialog = useRef<HTMLDialogElement>(null);
  const form = useRef<HTMLFormElement>(null);
  const mounted = useRef(false);
  const locked = useRef(false);
  const original = useRef<WorkflowIntent | undefined>(undefined);
  const [frozen, setFrozen] = useState(false);
  const [operationReference, setOperationReference] = useState<string | null>(
    null,
  );
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<unknown>();
  const [validation, setValidation] = useState<DraftValidation>();
  const [alert, setAlert] = useState<Alert>();
  const [assignee, setAssignee] = useState<Assignee | null | undefined>();
  const [noteFormat, setNoteFormat] = useState<"plain_text" | "markdown">(
    "plain_text",
  );
  const [noteReview, setNoteReview] = useState<{
    body: string;
    body_format: "plain_text" | "markdown";
  }>();
  const reviewHeading = useRef<HTMLHeadingElement>(null);
  const formatControl = useId();
  const formatHint = useId();
  const previewHeading = useId();
  const heading = useId();
  useEffect(() => {
    if (noteReview) reviewHeading.current?.focus();
  }, [noteReview]);
  const uncertain = error instanceof ApiFailure && error.outcome === "unknown";
  const canEdit =
    error instanceof ApiFailure &&
    error.outcome !== "unknown" &&
    error.code !== "conflict";
  useEffect(() => {
    mounted.current = true;
    const element = dialog.current;
    const opener = document.activeElement;
    element?.showModal();
    return () => {
      mounted.current = false;
      element?.close();
      if (opener instanceof HTMLElement && opener.isConnected) opener.focus();
    };
  }, []);
  async function send(intent: WorkflowIntent) {
    if (locked.current) return;
    locked.current = true;
    setPending(true);
    try {
      const receipt = await sendIntent(session, intent);
      const current = session.getSnapshot();
      if (
        mounted.current &&
        current.status === "ready" &&
        current.epoch === epoch
      )
        saved(receipt);
    } catch (problem) {
      if (mounted.current && session.getSnapshot().epoch === epoch)
        setError(
          problem instanceof ApiFailure
            ? problem
            : new ApiFailure(
                problem instanceof ReceiptMismatch
                  ? "invalid_response"
                  : "network",
                "unknown",
              ),
        );
    } finally {
      locked.current = false;
      if (mounted.current) setPending(false);
    }
  }
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (locked.current || frozen) return;
    if (original.current) {
      if (noteReview) {
        setFrozen(true);
        void send(original.current);
      }
      return;
    }
    setValidation(undefined);
    setError(undefined);
    try {
      const intent = buildIntent(
        action,
        crypto.randomUUID(),
        target,
        new FormData(event.currentTarget),
        {
          alert: alert ? { kind: alert.kind, id: alert.id } : undefined,
          assignee: assignee === null ? null : assignee?.id,
        },
      );
      original.current = intent;
      setOperationReference(intent.args.body.operation_id);
      if (
        intent.operation ===
          "add_note_api_v1_incidents__incident_id__notes_post" &&
        (intent.args.body.body_format === "markdown" ||
          initialNote !== undefined)
      ) {
        setNoteReview({
          body: intent.args.body.body,
          body_format: intent.args.body.body_format ?? "plain_text",
        });
        return;
      }
      setFrozen(true);
      void send(intent);
    } catch (problem) {
      if (problem instanceof DraftValidation) {
        setValidation(problem);
        const field = form.current?.elements.namedItem(problem.field);
        if (field instanceof HTMLElement) field.focus();
        else document.getElementById(problem.field + "-picker-title")?.focus();
      } else setError(new ApiFailure("invalid_request", "not_sent"));
    }
  }
  function leave() {
    if (!locked.current) {
      if (frozen) review();
      else close();
    }
  }
  return (
    <dialog
      ref={dialog}
      className={
        "editor-dialog workflow-dialog" +
        (action.type === "attach" ? " workflow-dialog-wide" : "")
      }
      aria-labelledby={heading}
      onCancel={(event) => {
        event.preventDefault();
        leave();
      }}
    >
      <p className="eyebrow">Human investigation</p>
      <h2 id={heading}>{title(action)}</h2>
      <p>
        Synthetic operational metadata only. Do not enter patient or clinical
        information.
      </p>
      {target && (
        <p className="small">
          {target.title} · expected human version {target.version}
        </p>
      )}
      {validation && (
        <p className="form-notice" role="alert">
          {validation.message}
        </p>
      )}
      {(action.type === "attach" || action.type === "assign") && (
        <fieldset
          disabled={pending || frozen}
          className="workflow-fields"
          aria-label="Action selection"
        >
          {action.type === "attach" && (
            <AlertPicker selected={alert} choose={setAlert} />
          )}
          {action.type === "assign" && (
            <AssigneePicker
              selected={assignee}
              current={target?.assigned_user_id ?? null}
              choose={setAssignee}
            />
          )}
        </fieldset>
      )}
      <form ref={form} onSubmit={submit} aria-busy={pending}>
        <fieldset
          disabled={pending || frozen || !!noteReview}
          hidden={!!noteReview}
          className="workflow-fields"
          aria-label="Action details"
        >
          {action.type === "create" ? (
            <>
              <PlainField
                name="title"
                label="Investigation title"
                maximum={120}
              />
              <PlainField
                name="summary"
                label="Human investigation summary"
                maximum={600}
                multiline
              />
            </>
          ) : action.type === "note" ? (
            <>
              <div className="workflow-field note-format">
                <label htmlFor={formatControl}>
                  <Icon icon={NoteEditIcon} />
                  Note format
                </label>
                <select
                  id={formatControl}
                  name="body_format"
                  value={noteFormat}
                  aria-describedby={formatHint}
                  onChange={(event) =>
                    setNoteFormat(
                      event.target.value === "markdown"
                        ? "markdown"
                        : "plain_text",
                    )
                  }
                >
                  <option value="plain_text">Plain text</option>
                  <option value="markdown">Markdown</option>
                </select>
                <p id={formatHint} className="small muted">
                  {noteFormat === "markdown"
                    ? "Use headings, **bold**, *emphasis*, lists, quotes and `code`. Links display as text; HTML and images are hidden. Review before saving."
                    : "Text is saved and displayed literally, including Markdown characters."}
                </p>
              </div>
              <PlainField
                name="body"
                label="Investigation note"
                maximum={4000}
                multiline
                initial={initialNote}
              />
            </>
          ) : (
            <PlainField
              name="rationale"
              label={
                action.type === "status" && action.status === "resolved"
                  ? "Reason for resolution"
                  : "Reason for this action"
              }
              maximum={500}
            />
          )}
        </fieldset>
        {noteReview && (
          <div className="note-review">
            <h3 ref={reviewHeading} tabIndex={-1}>
              Review your note
            </h3>
            <p className="small">
              {noteReview.body_format === "markdown"
                ? "Markdown"
                : "Plain text"}{" "}
              · Immutable human annotation. Review this normalized source and
              its presentation before saving.
            </p>
            <p className="small">
              <strong>
                {noteReview.body_format === "markdown"
                  ? "Original Markdown source"
                  : "Original plain-text source"}
              </strong>
            </p>
            <pre className="note-source" tabIndex={0}>
              {noteReview.body}
            </pre>
            <section aria-labelledby={previewHeading}>
              <h3 id={previewHeading}>
                <Icon icon={ViewIcon} />
                Note preview
              </h3>
              <NoteContent {...noteReview} headingLevel={4} />
            </section>
          </div>
        )}
        {action.type === "note" && (
          <p className="small">
            Saved notes retain their author and history and cannot be edited or
            deleted.
          </p>
        )}
        {action.type === "status" && action.status === "resolved" && (
          <p className="small">
            Resolution records your investigation decision. New evidence or
            sensor recovery does not reopen it automatically.
          </p>
        )}
        {action.type === "reopen" && (
          <p className="small">
            This explicitly changes the human status to Open and preserves the
            earlier resolution history.
          </p>
        )}
        <ActionError error={error} />
        {pending && (
          <p className="small" role="status">
            Saving the original human action…
          </p>
        )}
        {uncertain && (
          <div className="form-notice">
            <p>
              The original action may already be saved. Retrying this exact
              action keeps its original reference and expected version.
            </p>
            <button
              type="button"
              className="button secondary"
              disabled={pending}
              onClick={() => {
                if (original.current) void send(original.current);
              }}
            >
              Retry original action
            </button>
            <details>
              <summary>Action reference</summary>
              <Reference value={operationReference} />
            </details>
          </div>
        )}
        {error instanceof ApiFailure &&
          error.retryAfterSeconds !== undefined && (
            <p className="small" role="status">
              Wait at least {error.retryAfterSeconds} seconds before another
              attempt.
            </p>
          )}
        <div className="form-actions">
          <button
            type="button"
            className="button secondary"
            disabled={pending}
            onClick={leave}
          >
            {frozen ? "Refresh and review" : "Cancel"}
          </button>
          {(canEdit || (!!noteReview && !frozen)) && (
            <button
              type="button"
              className="button secondary"
              disabled={pending}
              onClick={() => {
                original.current = undefined;
                setOperationReference(null);
                setFrozen(false);
                setNoteReview(undefined);
                setError(undefined);
                requestAnimationFrame(() => {
                  if (!mounted.current || session.getSnapshot().epoch !== epoch)
                    return;
                  const field = form.current?.elements.namedItem(
                    action.type === "note"
                      ? "body"
                      : action.type === "create"
                        ? "title"
                        : "rationale",
                  );
                  if (field instanceof HTMLElement) field.focus();
                });
              }}
            >
              Edit draft
            </button>
          )}
          <button type="submit" className="button" disabled={pending || frozen}>
            {pending
              ? "Saving action…"
              : noteReview
                ? "Save reviewed note"
                : action.type === "note" &&
                    (noteFormat === "markdown" || initialNote !== undefined)
                  ? "Review note"
                  : "Save human action"}
          </button>
        </div>
      </form>
    </dialog>
  );
}
