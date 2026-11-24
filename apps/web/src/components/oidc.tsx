"use client";

import { useEffect, useState, type FormEvent, type RefObject } from "react";
import type { Outputs } from "../lib/api/client.ts";
import { useSession } from "./session-provider";
import { ActionError, ErrorPanel, Loading, useResource } from "./ui";

type PublicProvider =
  Outputs["public_providers_api_v1_auth_oidc_providers_get"]["items"][number];
type Provider =
  Outputs["list_providers_api_v1_oidc_providers_get"]["items"][number];

const failures: Record<string, string> = {
  invalid: "Single sign-on was not accepted. Try again or use your password.",
  role_unmapped:
    "Your identity provider account has no access to this workspace. Ask your administrator.",
  suspended: "This workspace is suspended. Contact your lab operator.",
  unavailable: "The identity provider could not be reached. Try again later.",
};

/** Reads (and removes) the fixed failure code the callback appends to the address. */
function useCallbackError() {
  const [message, setMessage] = useState("");
  useEffect(() => {
    const url = new URL(window.location.href);
    const code = url.searchParams.get("oidc_error");
    if (code === null) return;
    url.searchParams.delete("oidc_error");
    window.history.replaceState(null, "", url.pathname + url.search + url.hash);
    queueMicrotask(() => setMessage(failures[code] ?? failures.invalid!));
  }, []);
  return message;
}

/** Single sign-on entry on the sign-in form: lists the workspace's enabled providers. */
export function SsoSignIn({
  workspace,
}: {
  workspace: RefObject<HTMLInputElement | null>;
}) {
  const { session } = useSession();
  const callback = useCallbackError();
  const [providers, setProviders] = useState<PublicProvider[]>();
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");

  async function find() {
    const slug = workspace.current?.value.trim() ?? "";
    if (!/^[a-z][a-z0-9-]{1,62}$/.test(slug)) {
      setMessage("Enter your workspace above first.");
      workspace.current?.focus();
      return;
    }
    setBusy(true);
    setMessage("");
    try {
      const result = await session.publicRequest(
        "public_providers_api_v1_auth_oidc_providers_get",
        { query: { tenant_slug: slug } },
      );
      setProviders(result.items);
      if (result.items.length === 0)
        setMessage("No single sign-on is set up for this workspace.");
    } catch {
      setMessage("Single sign-on could not be checked. Try again later.");
    } finally {
      setBusy(false);
    }
  }
  async function start(provider: PublicProvider) {
    const slug = workspace.current?.value.trim() ?? "";
    setBusy(true);
    setMessage("");
    try {
      const result = await session.publicRequest(
        "start_api_v1_auth_oidc_start_post",
        { body: { tenant_slug: slug, provider_id: provider.id } },
      );
      window.location.assign(result.authorization_url);
    } catch {
      setMessage("Single sign-on is not available right now.");
      setBusy(false);
    }
  }
  return (
    <div className="sso" role="group" aria-label="Single sign-on">
      {callback && (
        <p className="form-notice" role="alert">
          {callback}
        </p>
      )}
      <button
        type="button"
        className="button secondary sso-button"
        onClick={() => void find()}
        disabled={busy}
      >
        {busy && !providers ? "Checking…" : "Use single sign-on"}
      </button>
      {message && (
        <p className="small" role="status">
          {message}
        </p>
      )}
      {providers && providers.length > 0 && (
        <ul className="sso-providers">
          {providers.map((provider) => (
            <li key={provider.id}>
              <button
                type="button"
                className="button"
                disabled={busy}
                onClick={() => void start(provider)}
              >
                Continue with <bdi>{provider.name}</bdi>
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

const roleLines = (mapping: Provider["role_mapping"]) =>
  Object.entries(mapping)
    .map(([group, role]) => `${group}=${role}`)
    .join("\n");

function parseMapping(text: string): Provider["role_mapping"] | string {
  const result: Provider["role_mapping"] = {};
  for (const line of text.split("\n")) {
    const trimmed = line.trim();
    if (!trimmed) continue;
    const [group, role, ...rest] = trimmed
      .split("=")
      .map((part) => part.trim());
    if (!group || rest.length > 0 || (role !== "analyst" && role !== "viewer"))
      return "Use one group=role line each, where role is analyst or viewer. Administrator is never mapped.";
    result[group] = role;
  }
  return result;
}

/** Administrator CRUD for the workspace's lab OIDC providers (loopback issuers only). */
export function OidcProvidersPanel() {
  const { session } = useSession();
  const list = useResource(
    "list_providers_api_v1_oidc_providers_get",
    {},
    true,
    "oidc-providers",
  );
  const [adding, setAdding] = useState(false);
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState<unknown>();
  const [validation, setValidation] = useState("");
  const [notice, setNotice] = useState("");

  async function run(work: () => Promise<void>) {
    if (busy) return;
    setBusy(true);
    setFailure(undefined);
    try {
      await work();
      await list.refetch();
    } catch (error) {
      setFailure(error);
    } finally {
      setBusy(false);
    }
  }
  function create(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const mapping = parseMapping(String(data.get("mapping")));
    if (typeof mapping === "string") {
      setValidation(mapping);
      return;
    }
    setValidation("");
    const domains = String(data.get("domains"))
      .split(/[\s,]+/)
      .map((domain) => domain.trim().toLowerCase())
      .filter(Boolean);
    void run(async () => {
      await session.request("create_provider_api_v1_oidc_providers_post", {
        body: {
          name: String(data.get("name")).trim(),
          issuer: String(data.get("issuer")).trim(),
          client_id: String(data.get("client_id")).trim(),
          client_secret_ref: String(data.get("secret_ref")).trim(),
          allowed_domains: domains,
          groups_claim: String(data.get("groups_claim")).trim() || "groups",
          role_mapping: mapping,
        },
      });
      setAdding(false);
      setNotice("Provider added.");
    });
  }
  return (
    <section className="panel" aria-label="Single sign-on providers">
      <div className="panel-heading">
        <h2>Single sign-on providers</h2>
        {!adding && (
          <button
            className="button"
            onClick={() => {
              setNotice("");
              setFailure(undefined);
              setAdding(true);
            }}
          >
            Add provider
          </button>
        )}
      </div>
      <p className="small">
        Lab scope: issuers must be local loopback addresses. Customer identity
        providers and SAML are not available. The client secret is read from a
        secret reference, never stored here. An identity provider can never
        grant the administrator role.
      </p>
      {notice && (
        <p className="form-notice" role="status">
          {notice}
        </p>
      )}
      {adding && (
        <form onSubmit={create}>
          <label>
            Display name
            <input name="name" required maxLength={80} autoComplete="off" />
          </label>
          <label>
            Issuer address
            <input
              name="issuer"
              required
              maxLength={512}
              placeholder="http://127.0.0.1:9100/lab-idp"
              spellCheck={false}
            />
          </label>
          <label>
            Client identifier
            <input
              name="client_id"
              required
              maxLength={256}
              spellCheck={false}
            />
          </label>
          <label>
            Client secret reference
            <input
              name="secret_ref"
              required
              maxLength={512}
              placeholder="env:LAB_OIDC_CLIENT_SECRET"
              spellCheck={false}
            />
          </label>
          <label>
            Allowed email domains
            <input
              name="domains"
              required
              placeholder="lab.example"
              spellCheck={false}
            />
          </label>
          <label>
            Groups claim
            <input
              name="groups_claim"
              defaultValue="groups"
              maxLength={64}
              spellCheck={false}
            />
          </label>
          <label>
            Role mapping (group=role per line, analyst or viewer)
            <textarea
              name="mapping"
              rows={3}
              placeholder={"lab-viewers=viewer"}
              spellCheck={false}
            />
          </label>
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
              onClick={() => setAdding(false)}
            >
              Cancel
            </button>
            <button className="button" disabled={busy}>
              {busy ? "Saving…" : "Save provider"}
            </button>
          </div>
        </form>
      )}
      {list.isPending ? (
        <Loading text="Loading providers…" />
      ) : list.isError ? (
        <ErrorPanel error={list.error} retry={() => void list.refetch()} />
      ) : list.data.items.length === 0 ? (
        <p>No single sign-on providers are set up for this workspace.</p>
      ) : (
        <ul className="provider-list">
          {list.data.items.map((provider) => (
            <ProviderRow
              key={provider.id}
              provider={provider}
              busy={busy}
              run={run}
            />
          ))}
        </ul>
      )}
      {!adding && <ActionError error={failure} />}
    </section>
  );
}

function ProviderRow({
  provider,
  busy,
  run,
}: {
  provider: Provider;
  busy: boolean;
  run: (work: () => Promise<void>) => Promise<void>;
}) {
  const { session } = useSession();
  const [linking, setLinking] = useState(false);
  const identities = useResource(
    "list_identities_api_v1_oidc_providers__provider_id__identities_get",
    { path: { provider_id: provider.id } },
    true,
    "oidc-identities",
  );
  const users = useResource(
    "users_api_v1_users_get",
    { query: { limit: 100 } },
    linking,
    "oidc-link-users",
  );
  const named = new Map(
    users.data?.items.map((user) => [user.id, user.username]),
  );
  function link(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    void run(async () => {
      await session.request(
        "link_identity_api_v1_oidc_providers__provider_id__identities_post",
        {
          path: { provider_id: provider.id },
          body: {
            user_id: String(data.get("user")),
            subject: String(data.get("subject")).trim(),
          },
        },
      );
      setLinking(false);
      await identities.refetch();
    });
  }
  return (
    <li className="provider-row">
      <h3>
        <bdi>{provider.name}</bdi>{" "}
        <span className="muted">
          {provider.enabled ? "Enabled" : "Disabled"}
        </span>
      </h3>
      <p className="small">
        Issuer <bdi>{provider.issuer}</bdi> · Domains{" "}
        <bdi>{provider.allowed_domains.join(", ")}</bdi> · Role mapping{" "}
        {Object.keys(provider.role_mapping).length === 0 ? (
          "none (existing users only)"
        ) : (
          <bdi>{roleLines(provider.role_mapping).replace(/\n/g, ", ")}</bdi>
        )}
      </p>
      <div className="form-actions">
        <button
          className="button secondary"
          disabled={busy}
          onClick={() =>
            void run(async () => {
              await session.request(
                "update_provider_api_v1_oidc_providers__provider_id__patch",
                {
                  path: { provider_id: provider.id },
                  body: {
                    version: provider.version,
                    enabled: !provider.enabled,
                  },
                },
              );
            })
          }
        >
          {provider.enabled ? "Disable" : "Enable"}
          <span className="sr-only"> {provider.name}</span>
        </button>
        <button
          className="button secondary"
          disabled={busy}
          onClick={() => setLinking((value) => !value)}
        >
          Link a user
          <span className="sr-only"> to {provider.name}</span>
        </button>
        <button
          className="button secondary"
          disabled={busy}
          onClick={() =>
            void run(async () => {
              await session.request(
                "delete_provider_api_v1_oidc_providers__provider_id__delete",
                { path: { provider_id: provider.id } },
              );
            })
          }
        >
          Delete
          <span className="sr-only"> {provider.name}</span>
        </button>
      </div>
      {linking && (
        <form onSubmit={link}>
          <label>
            User
            <select name="user" required defaultValue="">
              <option value="" disabled>
                Choose a user
              </option>
              {users.data?.items.map((user) => (
                <option key={user.id} value={user.id}>
                  {user.username} ({user.role})
                </option>
              ))}
            </select>
          </label>
          <label>
            Subject at the identity provider
            <input name="subject" required maxLength={255} spellCheck={false} />
          </label>
          <button className="button" disabled={busy}>
            Link identity
          </button>
        </form>
      )}
      {identities.data && identities.data.items.length > 0 && (
        <ul className="identity-list">
          {identities.data.items.map((identity) => (
            <li key={identity.id}>
              <bdi>{identity.subject}</bdi> linked to{" "}
              <bdi>{named.get(identity.user_id) ?? identity.user_id}</bdi>{" "}
              <button
                className="button secondary"
                disabled={busy}
                onClick={() =>
                  void run(async () => {
                    await session.request(
                      "unlink_identity_api_v1_oidc_providers__provider_id__identities__external_identity_id__delete",
                      {
                        path: {
                          provider_id: provider.id,
                          external_identity_id: identity.id,
                        },
                      },
                    );
                    await identities.refetch();
                  })
                }
              >
                Unlink
                <span className="sr-only"> {identity.subject}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </li>
  );
}
