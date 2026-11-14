"use client";

import { useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { Download02Icon } from "@hugeicons/core-free-icons";
import { ApiFailure } from "../lib/api/client.ts";
import { useSession } from "./session-provider";
import { Icon } from "./ui";
import {
  csvBytes,
  csvKey,
  csvSelection,
  type CsvRecord,
  type CsvResource,
} from "./csv-file.ts";

type Choices = {
  checked: (record: CsvRecord) => boolean;
  toggle: (record: CsvRecord) => void;
  busy: boolean;
};

export function CsvSelection({
  resource,
  records,
  children,
}: {
  resource: CsvResource;
  records: readonly CsvRecord[];
  children: (choices: Choices | undefined) => ReactNode;
}) {
  const { session, state } = useSession();
  const [selected, setSelected] = useState<ReadonlySet<string>>(new Set());
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>();
  const [notice, setNotice] = useState("");
  const active = useRef<AbortController | undefined>(undefined);
  const mounted = useRef(false);
  useLayoutEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
      active.current?.abort();
    };
  }, []);
  const allowed =
    state.status === "ready" &&
    (state.user?.role === "admin" || state.user?.role === "analyst");
  if (!allowed) return children(undefined);
  function choose(next: ReadonlySet<string>) {
    if (busy) return;
    setSelected(next);
    setError(undefined);
    setNotice("");
  }
  async function download() {
    if (active.current || !selected.size) return;
    const controller = new AbortController();
    const authority = session.getSnapshot();
    active.current = controller;
    setBusy(true);
    setError(undefined);
    setNotice("");
    try {
      const selection = csvSelection(
        resource,
        records.filter((row) => selected.has(csvKey(row))),
      );
      const file = await session.request(
        "prepare_export_api_v1_exports_post",
        { body: selection },
        controller.signal,
      );
      const bytes = await csvBytes(file, selection);
      if (
        !mounted.current ||
        controller.signal.aborted ||
        session.getSnapshot() !== authority
      )
        return;
      const url = URL.createObjectURL(
        new Blob([bytes], { type: file.media_type }),
      );
      const link = document.createElement("a");
      try {
        link.href = url;
        link.download = file.filename;
        document.body.append(link);
        link.click();
      } finally {
        link.remove();
        setTimeout(() => URL.revokeObjectURL(url), 0);
      }
      setNotice(
        "Download requested for " +
          file.row_count +
          (file.row_count === 1 ? " selected row. " : " selected rows. ") +
          "Check your browser's downloads.",
      );
    } catch (failure) {
      if (mounted.current && !controller.signal.aborted) setError(failure);
    } finally {
      if (active.current === controller) active.current = undefined;
      if (mounted.current) setBusy(false);
    }
  }
  return (
    <>
      <div
        className="csv-tools"
        role="group"
        aria-label="Selected metadata CSV"
      >
        <div className="csv-toolbar">
          <label className="checkbox-label">
            <input
              type="checkbox"
              checked={selected.size === records.length}
              disabled={busy}
              ref={(element) => {
                if (element)
                  element.indeterminate =
                    selected.size > 0 && selected.size < records.length;
              }}
              onChange={(event) =>
                choose(new Set(event.target.checked ? records.map(csvKey) : []))
              }
            />
            Select all rows on this page
          </label>
          <button
            type="button"
            className="button"
            disabled={busy || !selected.size}
            onClick={() => void download()}
          >
            <Icon icon={Download02Icon} />
            {busy ? "Preparing CSV…" : "Download selected CSV"}
          </button>
          <button
            type="button"
            className="button secondary"
            disabled={busy || !selected.size}
            onClick={() => choose(new Set())}
          >
            Clear selection
          </button>
        </div>
        <p className="small" role="status">
          {selected.size} of {records.length}{" "}
          {records.length === 1 ? "row" : "rows"} on this page selected.{" "}
          {notice}
        </p>
        <p className="small muted">
          Synthetic metadata. Preparation is audited; downloads create local
          copies. CSV values include text markers; other tools may reinterpret
          edited or reopened files.
        </p>
        {!!error && (
          <div className="action-error" role="alert">
            <strong>A download was not requested.</strong>
            <p>
              {error instanceof ApiFailure && error.outcome !== "unknown"
                ? error.message
                : "Preparation was not confirmed. A preparation audit may exist. Review this selection before another attempt."}
            </p>
          </div>
        )}
      </div>
      {children({
        checked: (record) => selected.has(csvKey(record)),
        busy,
        toggle: (record) => {
          const key = csvKey(record);
          const next = new Set(selected);
          if (next.has(key)) next.delete(key);
          else next.add(key);
          choose(next);
        },
      })}
    </>
  );
}
