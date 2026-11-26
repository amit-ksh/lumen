"use client";

import { useEffect, useId, useRef, useState } from "react";
import { NoteEditIcon } from "@hugeicons/core-free-icons";
import { ApiFailure } from "../lib/api/client.ts";
import { AlertRecord } from "./alert-record";
import {
  pollAssistance,
  prepareAssistance,
  type Assistance,
  type AssistanceTarget,
  type Generation,
} from "./assistance-draft.ts";
import { failureText, isWorking, pollDelay } from "./assistance-poll.ts";
import { Reference, type AlertRef } from "./investigation-common";
import { useSession } from "./session-provider";
import { ErrorPanel, Icon, Loading, Time } from "./ui";
import { normalizeWorkflowText } from "./workflow-intent";

type Local = Assistance["bundle"]["local_references"][number];
const sourceLabels: Record<Local["resource"], string> = {
  incident: "Investigation",
  alert: "Rule alert",
  event: "Source event",
  evaluation: "Original rule match",
  failure_snapshot: "Original failure window",
  sensor_episode: "Sensor contact episode",
};

function Sources({
  references,
  local,
  openAlert,
}: {
  references: string[];
  local: Map<string, Local>;
  openAlert: (target: AlertRef) => void;
}) {
  return (
    <details className="assistance-citations">
      <summary>Source references ({references.length})</summary>
      <ul>
        {references.map((ref) => {
          const source = local.get(ref);
          if (!source)
            return (
              <li key={ref}>
                Source reference unavailable: <Reference value={ref} />
              </li>
            );
          const alert =
            source.kind !== "manual"
              ? source.resource === "alert"
                ? { kind: source.kind, id: source.record_id }
                : source.parent_alert_id
                  ? { kind: source.kind, id: source.parent_alert_id }
                  : undefined
              : undefined;
          return (
            <li key={ref}>
              <span>
                {sourceLabels[source.resource]} ·{" "}
                <Reference value={source.record_id} />
              </span>
              {alert && (
                <button
                  type="button"
                  className="button secondary"
                  onClick={() => openAlert(alert)}
                >
                  Open {alert.kind} alert evidence
                </button>
              )}
            </li>
          );
        })}
      </ul>
    </details>
  );
}

export function AssistancePanel({
  target,
  reviewDraft,
  refreshTarget,
}: {
  target: AssistanceTarget;
  reviewDraft: (draft: string, version: number) => void;
  refreshTarget: () => void;
}) {
  const { session } = useSession();
  const [result, setResult] = useState<Assistance>();
  // The AI summary is offered, never swapped in: text changes only when the analyst asks.
  const [generation, setGeneration] = useState<Generation>();
  const [showAi, setShowAi] = useState(false);
  const targetRef = useRef(target);
  useEffect(() => {
    targetRef.current = target;
  }, [target]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>();
  const [source, setSource] = useState<AlertRef>();
  const sourceHeading = useRef<HTMLHeadingElement>(null);
  const sourceTitle = useId();
  const pending = useRef<AbortController | null>(null);
  const prepareButton = useRef<HTMLButtonElement>(null);
  const resultHeading = useRef<HTMLHeadingElement>(null);
  const heading = useId();
  useEffect(
    () => () => {
      pending.current?.abort();
      pending.current = null;
    },
    [],
  );
  useEffect(() => {
    if (result) resultHeading.current?.focus();
  }, [result]);
  useEffect(() => {
    if (source) sourceHeading.current?.focus();
  }, [source]);
  const working = !!generation && isWorking(generation.state);
  useEffect(() => {
    if (!result || !working) return;
    const stop = new AbortController();
    let timer: number | undefined;
    let attempt = 0;
    const onVisible = () => void poll();
    function schedule() {
      const delay = pollDelay(attempt);
      if (delay === null) return;
      timer = window.setTimeout(() => void poll(), delay);
    }
    async function poll() {
      if (stop.signal.aborted) return;
      if (document.hidden) {
        document.addEventListener("visibilitychange", onVisible, {
          once: true,
        });
        return;
      }
      attempt++;
      try {
        const next = await pollAssistance(
          session,
          targetRef.current,
          stop.signal,
        );
        if (stop.signal.aborted || !result) return;
        // Changed evidence is a different summary; leave what the analyst reads alone.
        if (next.bundle.facts_sha256 !== result.bundle.facts_sha256) return;
        setGeneration(next.generation);
        if (isWorking(next.generation.state)) schedule();
      } catch {
        if (!stop.signal.aborted)
          setGeneration({
            state: "failed",
            reason: "unavailable",
            ai_analysis: null,
          });
      }
    }
    schedule();
    return () => {
      stop.abort();
      window.clearTimeout(timer);
      document.removeEventListener("visibilitychange", onVisible);
    };
  }, [result, working, session]);

  async function prepare() {
    if (pending.current) return;
    const request = new AbortController();
    pending.current = request;
    setResult(undefined);
    setGeneration(undefined);
    setShowAi(false);
    setSource(undefined);
    setError(undefined);
    setBusy(true);
    try {
      const value = await prepareAssistance(session, target, request.signal);
      if (pending.current === request) {
        setResult(value);
        setGeneration(value.generation);
      }
    } catch (problem) {
      if (pending.current === request && !request.signal.aborted)
        setError(problem);
    } finally {
      if (pending.current === request) {
        pending.current = null;
        setBusy(false);
      }
    }
  }
  function discard() {
    const request = pending.current;
    pending.current = null;
    request?.abort();
    setBusy(false);
    setResult(undefined);
    setGeneration(undefined);
    setShowAi(false);
    setSource(undefined);
    setError(undefined);
    requestAnimationFrame(() => prepareButton.current?.focus());
  }
  const local = new Map(
    result?.bundle.local_references.map((source) => [source.ref, source]),
  );
  const shown =
    result && showAi && generation?.ai_analysis
      ? generation.ai_analysis
      : result?.analysis;
  const groups = shown
    ? ([
        ["Observed facts", shown.observed_facts],
        ["Original rule explanations", shown.explanations],
        ["Unverified hypotheses", shown.hypotheses],
        ["Missing evidence and limitations", shown.missing_evidence],
        ["Read-only investigative checks", shown.recommended_checks],
      ] as const)
    : [];
  const noteLength = shown ? [...normalizeWorkflowText(shown.draft)].length : 0;
  return (
    <section className="panel assistance-panel" aria-labelledby={heading}>
      <div className="panel-heading">
        <div>
          <h2 id={heading}>
            <Icon icon={NoteEditIcon} size={36} /> Investigation assistance
          </h2>
          <p>
            Prepare a cited explanation of this evidence, then review your own
            note.
          </p>
          <p className="small">
            Preparation does not change the investigation. Saving a note
            requires your review and confirmation.
          </p>
        </div>
        <button
          ref={prepareButton}
          type="button"
          className="button secondary"
          disabled={busy}
          onClick={() => void prepare()}
        >
          Prepare investigation draft
        </button>
      </div>
      {busy && (
        <>
          <Loading text="Preparing the current evidence explanation…" />
          <button type="button" className="button secondary" onClick={discard}>
            Cancel preparation
          </button>
        </>
      )}
      {!!error &&
        (error instanceof ApiFailure && error.code === "conflict" ? (
          <div className="state-panel error-panel" role="alert">
            <div>
              <strong>Investigation evidence changed</strong>
              <p>Refresh the investigation before preparing another draft.</p>
              <button
                type="button"
                className="button secondary"
                onClick={refreshTarget}
              >
                Refresh investigation
              </button>
            </div>
          </div>
        ) : (
          <ErrorPanel error={error} retry={() => void prepare()} />
        ))}
      {result && shown && (
        <div className="assistance-result">
          <h3 ref={resultHeading} tabIndex={-1}>
            Prepared investigation explanation
          </h3>
          <p role="status">
            {shown.mode === "deterministic"
              ? "Local deterministic explanation"
              : "AI-assisted investigative draft"}
          </p>
          {generation && generation.state !== "disabled" && (
            <div className="assistance-generation">
              <p role="status" aria-live="polite" className="small">
                {isWorking(generation.state)
                  ? "AI summary generating…"
                  : generation.state === "succeeded"
                    ? showAi
                      ? "Showing the AI-assisted summary. It is checked against the evidence but is not a finding."
                      : "AI-assisted summary available"
                    : generation.state === "not_requested"
                      ? ""
                      : failureText(generation.reason)}
              </p>
              {generation.state === "succeeded" && (
                <button
                  type="button"
                  className="button secondary"
                  onClick={() => setShowAi(!showAi)}
                >
                  {showAi
                    ? "Show deterministic explanation"
                    : "Show AI summary"}
                </button>
              )}
            </div>
          )}
          {result.analysis.reason === "disabled" && (
            <p className="small">
              External AI is disabled. This explanation was prepared locally.
            </p>
          )}
          <p className="small">
            Human version {result.bundle.minimized_evidence.case.version} ·
            Prepared <Time value={result.bundle.prepared_at} />
          </p>
          <div
            className="assistance-summary"
            role="region"
            aria-label="Prepared explanation text"
            tabIndex={0}
          >
            {shown.summary}
          </div>
          <details className="assistance-structure">
            <summary>Cited facts and investigative checks</summary>
            {groups.map(
              ([title, items]) =>
                items.length > 0 && (
                  <section key={title}>
                    <h4>{title}</h4>
                    <ul className="assistance-items">
                      {items.map((item, index) => (
                        <li key={index}>
                          <p className="assistance-text">{item.text}</p>
                          <Sources
                            references={item.references}
                            local={local}
                            openAlert={setSource}
                          />
                        </li>
                      ))}
                    </ul>
                  </section>
                ),
            )}
          </details>
          {source && (
            <section
              className="assistance-source"
              aria-labelledby={sourceTitle}
            >
              <h4 id={sourceTitle} ref={sourceHeading} tabIndex={-1}>
                Cited alert evidence
              </h4>
              <p className="small">
                Current source evidence is shown below. Your prepared snapshot
                remains above.
              </p>
              <AlertRecord
                target={source}
                backLabel="Back to prepared draft"
                back={() => {
                  setSource(undefined);
                  resultHeading.current?.focus();
                }}
                relatedCases={null}
              />
            </section>
          )}
          <p className="small">
            Verify the original sources and limitations. Review and edit the
            draft before saving it as a human note.
          </p>
          {noteLength > 4000 && (
            <p className="form-notice">
              This draft has {noteLength.toLocaleString()} normalized
              characters. Edit it to 4,000 or fewer before saving. The complete
              draft will be retained in the editor.
            </p>
          )}
          <div className="form-actions">
            <button
              type="button"
              className="button"
              onClick={() =>
                reviewDraft(
                  shown.draft,
                  result.bundle.minimized_evidence.case.version,
                )
              }
            >
              Review and edit as note
            </button>
            <button
              type="button"
              className="button secondary"
              onClick={discard}
            >
              Discard draft
            </button>
          </div>
        </div>
      )}
    </section>
  );
}
