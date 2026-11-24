"use client";

import { useState, type FormEvent } from "react";
import { type Outputs } from "../lib/api/client.ts";
import { useSession } from "./session-provider";
import { ActionError, ErrorPanel, Loading, Time, useResource } from "./ui";

type Issued =
  Outputs["issue_certificate_api_v1_sensors__sensor_id__certificates_post"];
type Certificate = Issued["certificate"];

const VALIDITY_LABEL: Record<Certificate["validity"], string> = {
  valid: "Valid",
  expired: "Expired",
  not_yet_valid: "Not yet valid",
  revoked: "Revoked",
};

function shortFingerprint(value: string) {
  return value.slice(0, 16) + "…";
}

/**
 * Sensor client certificates (F7; ADR-0053). Administrators issue a certificate from a
 * certificate signing request they generate on the sensor host (the private key never reaches
 * this page), watch expiry and revoke. Lab certificate authority only.
 */
export function SensorCertificates({ sensorId }: { sensorId: string }) {
  const { session } = useSession();
  const query = useResource(
    "list_certificates_api_v1_sensors__sensor_id__certificates_get",
    { path: { sensor_id: sensorId } },
  );
  const [csr, setCsr] = useState("");
  const [days, setDays] = useState("90");
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState<unknown>();
  const [issued, setIssued] = useState<Issued>();
  const [revoking, setRevoking] = useState<string>();
  const [rationale, setRationale] = useState("");
  const [notice, setNotice] = useState("");
  const [validation, setValidation] = useState("");

  async function run(action: () => Promise<void>) {
    if (busy) return;
    setBusy(true);
    setFailure(undefined);
    setNotice("");
    try {
      await action();
    } catch (error) {
      setFailure(error);
    } finally {
      setBusy(false);
    }
  }

  function issue(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setValidation("");
    if (!csr.includes("BEGIN CERTIFICATE REQUEST")) {
      setValidation("Paste a PEM certificate signing request.");
      return;
    }
    void run(async () => {
      const result = await session.request(
        "issue_certificate_api_v1_sensors__sensor_id__certificates_post",
        {
          path: { sensor_id: sensorId },
          body: { csr_pem: csr.trim() + "\n", validity_days: Number(days) },
        },
      );
      setIssued(result);
      setCsr("");
      setNotice("Certificate issued. Copy it to the sensor host.");
      await query.refetch();
    });
  }

  function revoke(event: FormEvent<HTMLFormElement>, certificateId: string) {
    event.preventDefault();
    void run(async () => {
      await session.request(
        "revoke_certificate_api_v1_sensors__sensor_id__certificates__certificate_id__revoke_post",
        {
          path: { sensor_id: sensorId, certificate_id: certificateId },
          body: { rationale: rationale.trim() },
        },
      );
      setRevoking(undefined);
      setRationale("");
      setNotice("Certificate revoked. The sensor can no longer present it.");
      await query.refetch();
    });
  }

  return (
    <section className="panel" aria-label="Sensor certificates">
      <h2>Sensor certificates</h2>
      <p>
        Lab certificate authority only. A certificate identifies the sensor to
        this server; it says nothing about the device or the network. Customer
        PKI, HSM custody and revocation distribution are not part of this lab.
      </p>
      {query.isPending ? (
        <Loading />
      ) : query.isError ? (
        <ErrorPanel error={query.error} retry={() => void query.refetch()} />
      ) : (
        <>
          <p className="small">
            Certificate mode: {query.data.mtls_mode}.{" "}
            {query.data.issuance_available
              ? "The lab authority is ready to issue."
              : "No lab authority is configured, so certificates cannot be issued."}
          </p>
          {query.data.items.length === 0 ? (
            <p>No certificates have been issued for this sensor.</p>
          ) : (
            <div
              className="table-scroll"
              role="region"
              aria-label="Certificates issued to this sensor"
              tabIndex={0}
            >
              <table>
                <caption className="sr-only">
                  Certificates issued to this sensor
                </caption>
                <thead>
                  <tr>
                    <th scope="col">Fingerprint</th>
                    <th scope="col">Key</th>
                    <th scope="col">Expires</th>
                    <th scope="col">State</th>
                    <th scope="col">Action</th>
                  </tr>
                </thead>
                <tbody>
                  {query.data.items.map((item) => (
                    <tr key={item.id}>
                      <td title={item.fingerprint}>
                        <code>{shortFingerprint(item.fingerprint)}</code>
                      </td>
                      <td>{item.key_algorithm}</td>
                      <td>
                        <Time value={item.not_after} />
                      </td>
                      <td>{VALIDITY_LABEL[item.validity]}</td>
                      <td>
                        {item.state === "active" &&
                          (revoking === item.id ? (
                            <form onSubmit={(event) => revoke(event, item.id)}>
                              <label>
                                Reason for revoking (10 to 500 characters)
                                <textarea
                                  value={rationale}
                                  onChange={(event) =>
                                    setRationale(event.target.value)
                                  }
                                  minLength={10}
                                  maxLength={500}
                                  required
                                />
                              </label>
                              <button
                                className="button quiet"
                                disabled={busy || rationale.trim().length < 10}
                              >
                                Confirm revoke{" "}
                                {shortFingerprint(item.fingerprint)}
                              </button>{" "}
                              <button
                                type="button"
                                className="button secondary"
                                onClick={() => setRevoking(undefined)}
                              >
                                Cancel
                              </button>
                            </form>
                          ) : (
                            <button
                              className="button quiet"
                              onClick={() => {
                                setRevoking(item.id);
                                setRationale("");
                              }}
                            >
                              Revoke certificate{" "}
                              {shortFingerprint(item.fingerprint)}
                            </button>
                          ))}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {query.data.issuance_available && (
            <form onSubmit={issue}>
              <h3>Issue a certificate</h3>
              <label>
                Certificate signing request (PEM)
                <textarea
                  value={csr}
                  onChange={(event) => setCsr(event.target.value)}
                  rows={6}
                  maxLength={4096}
                  spellCheck={false}
                />
              </label>
              <label>
                Validity
                <select
                  value={days}
                  onChange={(event) => setDays(event.target.value)}
                >
                  <option value="30">30 days</option>
                  <option value="90">90 days</option>
                  <option value="365">365 days</option>
                </select>
              </label>
              <p className="small">
                Elliptic curve P-256 or P-384, or RSA of at least 3072 bits.
                Generate the key on the sensor host; never paste a private key.
              </p>
              <button className="button secondary" disabled={busy}>
                Issue certificate
              </button>
            </form>
          )}
        </>
      )}
      {notice && (
        <p className="form-notice" role="status">
          {notice}
        </p>
      )}
      {validation && (
        <p className="form-error" role="alert">
          {validation}
        </p>
      )}
      <ActionError error={failure} />
      {issued && (
        <div>
          <h3>Issued certificate</h3>
          <label>
            Certificate (PEM)
            <textarea readOnly rows={6} value={issued.certificate_pem} />
          </label>
          <label>
            Issuing chain (PEM)
            <textarea readOnly rows={6} value={issued.chain_pem} />
          </label>
        </div>
      )}
    </section>
  );
}
