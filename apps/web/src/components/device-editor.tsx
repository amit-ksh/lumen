"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import type { components } from "../lib/api/generated/schema.d.ts";
import { ApiFailure } from "../lib/api/client.ts";
import { useSession } from "./session-provider";
import { ActionError, profileLabels } from "./ui";

type Device = components["schemas"]["DeviceView"];
export function DeviceEditor({
  device,
  archive = false,
  close,
}: {
  device?: Device;
  archive?: boolean;
  close: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const { session } = useSession();
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<unknown>();
  const reconcile =
    error instanceof ApiFailure &&
    (error.outcome === "unknown" || error.code === "conflict");
  useEffect(() => {
    const element = dialog.current;
    const opener = document.activeElement;
    element?.showModal();
    return () => {
      element?.close();
      if (opener instanceof HTMLElement && opener.isConnected) opener.focus();
    };
  }, []);
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (pending || reconcile) return;
    const data = new FormData(event.currentTarget);
    setPending(true);
    setError(undefined);
    try {
      if (archive && device) {
        await session.request(
          "archive_device_api_v1_devices__device_id__archive_post",
          {
            path: { device_id: device.id },
            body: {
              version: device.version,
              rationale: String(data.get("rationale")),
            },
          },
        );
      } else {
        const fields = {
          name: String(data.get("name")).trim(),
          profile: String(data.get("profile")) as Device["profile"],
          description: String(data.get("description")).trim(),
        };
        if (device)
          await session.request(
            "update_device_api_v1_devices__device_id__patch",
            {
              path: { device_id: device.id },
              body: { version: device.version, ...fields },
            },
          );
        else
          await session.request("create_device_api_v1_devices_post", {
            body: {
              asset_tag: String(data.get("asset_tag")).trim(),
              ...fields,
            },
          });
      }
      close();
      await session.queries.invalidateQueries();
    } catch (problem) {
      setError(problem);
    } finally {
      setPending(false);
    }
  }
  return (
    <dialog
      ref={dialog}
      aria-labelledby="editor-heading"
      className="editor-dialog"
      onCancel={(event) => {
        if (pending) event.preventDefault();
        else close();
      }}
    >
      <form onSubmit={submit}>
        <p className="eyebrow">Inventory administration</p>
        <h2 id="editor-heading">
          {archive
            ? "Archive inventory record"
            : device
              ? "Edit inventory record"
              : "Register a device"}
        </h2>
        <p className="muted">
          {archive
            ? "The inventory record will be archived. Its configuration and investigation history remain available."
            : "Describe the fictional asset and its inventory profile. Registration does not establish network visibility or device health."}
        </p>
        {archive ? (
          <label>
            Reason for archiving
            <textarea
              name="rationale"
              minLength={10}
              maxLength={500}
              required
              rows={4}
            />
          </label>
        ) : (
          <>
            {!device && (
              <label>
                Asset tag
                <input
                  name="asset_tag"
                  required
                  minLength={2}
                  maxLength={64}
                  pattern={"[A-Z0-9][A-Z0-9_\\-]*"}
                  placeholder="LAB-DEVICE-01"
                />
              </label>
            )}
            <label>
              Device name
              <input
                name="name"
                required
                maxLength={100}
                defaultValue={device?.name ?? ""}
              />
            </label>
            <label>
              Profile
              <select name="profile" defaultValue={device?.profile ?? "other"}>
                {Object.entries(profileLabels).map(([value, text]) => (
                  <option key={value} value={value}>
                    {text}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Description
              <textarea
                name="description"
                maxLength={500}
                rows={3}
                defaultValue={device?.description ?? ""}
              />
            </label>
          </>
        )}
        <ActionError error={error} />
        {reconcile && (
          <button
            className="button secondary"
            type="button"
            onClick={() => {
              close();
              void session.queries.invalidateQueries();
            }}
          >
            Refresh and review
          </button>
        )}
        <div className="form-actions">
          <button
            className="button secondary"
            type="button"
            onClick={close}
            disabled={pending}
          >
            Cancel
          </button>
          <button className="button" disabled={pending || reconcile}>
            {pending
              ? "Saving…"
              : archive
                ? "Archive record"
                : "Save inventory"}
          </button>
        </div>
      </form>
    </dialog>
  );
}
