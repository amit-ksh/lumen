"use client";

import {
  createContext,
  useContext,
  useEffect,
  useId,
  useRef,
  useState,
  type FormEvent,
  type ReactNode,
} from "react";
import { useSession } from "./session-provider";
import { ActionError } from "./ui";
import { ConfigurationValidation } from "./configuration-values.ts";

export type ConfigurationGate = {
  begin: () => boolean;
  finish: () => void;
  leave: () => void;
  review: () => void;
};
const ConfigurationContext = createContext<ConfigurationGate | null>(null);
export function useConfigurationGate() {
  const gate = useContext(ConfigurationContext);
  if (!gate) throw new Error("Configuration dialog required");
  return gate;
}

export function ConfigurationDialog({
  title,
  close,
  reconcile,
  children,
  focusTitle = false,
  eyebrow = "Administrator configuration",
  description = "Synthetic lab metadata only. Scope documentation and static approvals do not establish capture coverage or hardware identity.",
}: {
  title: string;
  close: () => void;
  reconcile: () => void;
  children: ReactNode;
  description?: string;
  eyebrow?: string;
  focusTitle?: boolean;
}) {
  const element = useRef<HTMLDialogElement>(null);
  const locked = useRef(false),
    sent = useRef(false);
  const heading = useId();
  useEffect(() => {
    const dialog = element.current;
    const opener = document.activeElement;
    dialog?.showModal();
    if (focusTitle) dialog?.querySelector("h2")?.focus();
    return () => {
      dialog?.close();
      if (opener instanceof HTMLElement && opener.isConnected) opener.focus();
    };
  }, [focusTitle]);
  const gate: ConfigurationGate = {
    begin() {
      if (locked.current || sent.current) return false;
      locked.current = sent.current = true;
      return true;
    },
    finish() {
      locked.current = false;
    },
    leave() {
      if (!locked.current) {
        if (sent.current) reconcile();
        else close();
      }
    },
    review() {
      if (!locked.current) reconcile();
    },
  };
  return (
    <dialog
      ref={element}
      aria-labelledby={heading}
      className="editor-dialog baseline-editor configuration-dialog"
      onCancel={(event) => {
        event.preventDefault();
        gate.leave();
      }}
    >
      <p className="eyebrow">{eyebrow}</p>
      <h2 id={heading} tabIndex={focusTitle ? -1 : undefined}>
        {title}
      </h2>
      <p>{description}</p>
      <ConfigurationContext.Provider value={gate}>
        {children}
      </ConfigurationContext.Provider>
    </dialog>
  );
}

export function useConfigurationFlow<T, R>(
  gate: ConfigurationGate,
  send: (intent: T) => Promise<R>,
  saved: (result: R) => void,
  initial?: T,
) {
  const { session, state } = useSession();
  const epoch = state.epoch;
  const [intent, setIntent] = useState<T | undefined>(initial);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<unknown>();
  const [validation, setValidation] = useState<string>();
  const mounted = useRef(false);
  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);
  function prepare(event: FormEvent, build: () => T) {
    event.preventDefault();
    setValidation(undefined);
    try {
      setIntent(build());
    } catch (problem) {
      setValidation(
        problem instanceof ConfigurationValidation
          ? problem.message
          : "The configuration could not be checked.",
      );
    }
  }
  async function publish(event: FormEvent) {
    event.preventDefault();
    if (intent === undefined || !gate.begin()) return;
    setPending(true);
    setError(undefined);
    try {
      const result = await send(intent);
      if (
        mounted.current &&
        session.getSnapshot().status === "ready" &&
        session.getSnapshot().epoch === epoch
      )
        saved(result);
    } catch (problem) {
      if (mounted.current && session.getSnapshot().epoch === epoch)
        setError(problem);
    } finally {
      gate.finish();
      if (mounted.current) setPending(false);
    }
  }
  return {
    intent,
    pending,
    error,
    validation,
    prepare,
    publish,
    edit: () => setIntent(undefined),
  };
}

export function ConfigurationConsent({
  pending,
  error,
  label,
  edit,
  gate,
  approvalLabel = "I approve this scope, configuration and timing.",
}: {
  pending: boolean;
  error: unknown;
  label: string;
  edit?: () => void;
  gate: ConfigurationGate;
  approvalLabel?: string;
}) {
  return (
    <>
      {!!error && <ActionError error={error} />}
      <label className="radio-choice">
        <input type="checkbox" required disabled={pending || !!error} />
        {approvalLabel}
      </label>
      <div className="dialog-actions">
        <button
          type="button"
          className="button secondary"
          disabled={pending}
          onClick={gate.leave}
        >
          {error ? "Close and review records" : "Cancel"}
        </button>
        {!error && (
          <>
            {edit && (
              <button
                type="button"
                className="button secondary"
                disabled={pending}
                onClick={edit}
              >
                Edit draft
              </button>
            )}
            <button className="button" disabled={pending}>
              {pending ? "Saving…" : label}
            </button>
          </>
        )}
        {!!error && (
          <button
            type="button"
            className="button"
            disabled={pending}
            onClick={gate.review}
          >
            Refresh and review
          </button>
        )}
      </div>
      {!!error && (
        <p className="small">
          No retry is performed here. Review current records before preparing
          another change.
        </p>
      )}
    </>
  );
}
