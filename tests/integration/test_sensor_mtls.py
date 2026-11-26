"""Sensor mTLS lab (F7; ADR-0053): certificate issue and revocation, and the proxy-signed header.

Synthetic lab keys only. The proxy's TLS behavior is covered in `test_mtls_proxy.py`; here the
API side is exercised with a client whose direct peer is the configured loopback address.
"""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest
from alembic import command
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, rsa
from cryptography.x509.oid import NameOID
from fastapi.testclient import TestClient
from mediguard_api.audit.service import verify_chain
from mediguard_api.db import MIGRATION_HEAD, transaction
from mediguard_api.mfa.models import UserMfaFactor
from mediguard_api.mfa.reseal import reseal_all
from mediguard_api.mfa.vault import MfaVault
from mediguard_api.sensors import pki
from mediguard_api.sensors.certificate_models import SensorCertificate
from mediguard_api.sensors.certificates import validity_of
from mediguard_api.sensors.mtls import SensorMtls, sign_client_headers
from sqlalchemy import select, text

from scripts.lab_ca import create
from tests.conftest import migration_config
from tests.integration.auth_support import mutation_headers, signin
from tests.integration.mfa_support import VAULT_KEY, enroll
from tests.integration.sensor_support import (
    SensorEnvironment,
    heartbeat_body,
    sensor_body,
)

pytestmark = pytest.mark.postgres

PROXY_KEY = b"synthetic-proxy-signing-key-0123456789abcdef"  # pragma: allowlist secret
BEAT = "/api/v1/sensor/heartbeat"


@dataclass
class MtlsEnvironment:
    sensors: SensorEnvironment
    ca: pki.IssuingCa
    proxy: TestClient  # its direct peer is the configured loopback proxy address
    other: dict  # a second sensor in the same tenant, with its token


def csr_for(key, cn="ignored-subject") -> str:
    request = (
        x509.CertificateSigningRequestBuilder()
        .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, cn)]))
        .sign(key, hashes.SHA256())
    )
    return request.public_bytes(serialization.Encoding.PEM).decode()


def new_key():
    return ec.generate_private_key(ec.SECP256R1())


@pytest.fixture
def mtls_env(sensor_env: SensorEnvironment, tmp_path) -> MtlsEnvironment:
    env = sensor_env
    create(tmp_path / "pki", env.auth.clock())
    ca = pki.IssuingCa(
        (tmp_path / "pki" / "issuing-chain.pem").read_bytes(),
        (tmp_path / "pki" / "issuing-ca.key").read_bytes(),
    )
    env.auth.app.state.sensor_mtls = SensorMtls(mode="required", proxy_key=PROXY_KEY, ca=ca)
    other = env.auth.client.post(
        "/api/v1/sensors",
        headers=mutation_headers(env.info),
        json=sensor_body(env, slug="fixture-sensor-b", name="Fictional second sensor"),
    )
    assert other.status_code == 201, other.text
    proxy = TestClient(env.auth.app, client=("127.0.0.1", 50000))
    return MtlsEnvironment(
        env, ca, proxy, {**other.json()["sensor"], "token": other.json()["token"]}
    )


def issue(env: MtlsEnvironment, sensor_id: str, *, days: int = 30, key=None, client=None):
    response = (client or env.sensors.auth.client).post(
        f"/api/v1/sensors/{sensor_id}/certificates",
        headers=mutation_headers(env.sensors.info),
        json={"csr_pem": csr_for(key or new_key()), "validity_days": days},
    )
    return response


def cert_headers(env: MtlsEnvironment, fingerprint: str, *, key: bytes = PROXY_KEY, path=BEAT):
    stamp = int(env.sensors.auth.clock().timestamp())
    return {
        "x-mediguard-client-fingerprint": fingerprint,
        "x-mediguard-client-timestamp": str(stamp),
        "x-mediguard-client-signature": sign_client_headers(key, fingerprint, stamp, "POST", path),
    }


def beat(env: MtlsEnvironment, token: str, headers: dict | None = None, *, client=None):
    return (client or env.proxy).post(
        BEAT,
        headers={"Authorization": "Bearer " + token, **(headers or {})},
        json=heartbeat_body(),
    )


def issued_fingerprint(env: MtlsEnvironment, sensor_id: str) -> str:
    response = issue(env, sensor_id)
    assert response.status_code == 201, response.text
    return response.json()["certificate"]["fingerprint"]


# ------------------------------------------------------------------ issue, list, revoke


def test_admin_issues_lists_and_revokes_a_certificate_with_audit(mtls_env) -> None:
    env, auth = mtls_env, mtls_env.sensors.auth
    sensor_id = env.sensors.sensor["id"]
    key = new_key()
    response = issue(env, sensor_id, key=key)
    assert response.status_code == 201, response.text
    body = response.json()
    view = body["certificate"]
    certificate = x509.load_pem_x509_certificate(body["certificate_pem"].encode())
    assert view["state"] == "active" and view["validity"] == "valid"
    assert view["key_algorithm"] == "ec-p256" and view["sensor_id"] == sensor_id
    assert (
        certificate.subject.get_attributes_for_oid(NameOID.COMMON_NAME)[0].value
        == "fixture-sensor-a"
    )
    assert certificate.public_key().public_numbers() == key.public_key().public_numbers()
    assert "PRIVATE" not in response.text and body["chain_pem"].count("BEGIN CERTIFICATE") == 2
    listed = auth.client.get(f"/api/v1/sensors/{sensor_id}/certificates")
    assert listed.status_code == 200 and listed.json()["issuance_available"] is True
    assert listed.json()["mtls_mode"] == "required" and len(listed.json()["items"]) == 1
    revoked = auth.client.post(
        f"/api/v1/sensors/{sensor_id}/certificates/{view['id']}/revoke",
        headers=mutation_headers(env.sensors.info),
        json={"rationale": "Synthetic lab certificate revocation"},
    )
    assert revoked.status_code == 200 and revoked.json()["state"] == "revoked"
    assert revoked.json()["validity"] == "revoked" and revoked.json()["revoked_at"]
    again = auth.client.post(
        f"/api/v1/sensors/{sensor_id}/certificates/{view['id']}/revoke",
        headers=mutation_headers(env.sensors.info),
        json={"rationale": "A different later rationale"},
    )
    assert again.json()["revocation_reason"] == "Synthetic lab certificate revocation"
    with transaction(auth.engine) as session:
        actions = list(
            session.execute(
                text(
                    "SELECT action FROM audit_events WHERE action LIKE 'sensor_certificate.%' "
                    "ORDER BY occurred_at, id"
                )
            ).scalars()
        )
        assert actions == ["sensor_certificate.issued", "sensor_certificate.revoked"]
        assert verify_chain(session, auth.scope).valid


def test_certificate_endpoints_are_admin_only_and_csrf_protected(mtls_env) -> None:
    env, auth = mtls_env, mtls_env.sensors.auth
    sensor_id = env.sensors.sensor["id"]
    cert_id = issue(env, sensor_id).json()["certificate"]["id"]
    path = f"/api/v1/sensors/{sensor_id}/certificates"
    payload = {"csr_pem": csr_for(new_key())}
    revoke = {"rationale": "Synthetic lab certificate revocation"}
    for role in ("analyst", "viewer"):
        auth.client.cookies.clear()
        info = signin(auth, role)
        headers = mutation_headers(info)
        assert auth.client.get(path).status_code == 403
        assert auth.client.post(path, headers=headers, json=payload).status_code == 403
        assert (
            auth.client.post(f"{path}/{cert_id}/revoke", headers=headers, json=revoke).status_code
            == 403
        )
    auth.client.cookies.clear()
    info = signin(auth)
    assert auth.client.post(path, json=payload).status_code in {400, 403}
    assert (
        auth.client.post(
            path,
            headers={"Origin": "https://evil.test", "X-CSRF-Token": info["csrf_token"]},
            json=payload,
        ).status_code
        == 403
    )
    auth.client.cookies.clear()
    assert auth.client.get(path).status_code == 401


def test_other_tenant_cannot_list_issue_or_revoke(mtls_env) -> None:
    env, auth = mtls_env, mtls_env.sensors.auth
    sensor_id = env.sensors.sensor["id"]
    cert_id = issue(env, sensor_id).json()["certificate"]["id"]
    foreign_client = TestClient(auth.app)
    foreign = signin(auth, "foreign", client=foreign_client, tenant="lab-b")
    headers = mutation_headers(foreign)
    path = f"/api/v1/sensors/{sensor_id}/certificates"
    assert foreign_client.get(path).status_code == 404
    assert (
        foreign_client.post(path, headers=headers, json={"csr_pem": csr_for(new_key())}).status_code
        == 404
    )
    revoke = foreign_client.post(
        f"{path}/{cert_id}/revoke", headers=headers, json={"rationale": "Foreign tenant attempt"}
    )
    assert revoke.status_code == 404
    with transaction(auth.engine) as session:
        assert (
            session.scalar(
                select(SensorCertificate.state).where(SensorCertificate.id == UUID(cert_id))
            )
            == "active"
        )


def test_weak_malformed_and_oversize_requests_are_refused(mtls_env) -> None:
    env, auth = mtls_env, mtls_env.sensors.auth
    path = f"/api/v1/sensors/{env.sensors.sensor['id']}/certificates"
    headers = mutation_headers(env.sensors.info)
    weak = [
        csr_for(rsa.generate_private_key(65537, 2048)),
        csr_for(ec.generate_private_key(ec.SECP521R1())),
        "-----BEGIN CERTIFICATE REQUEST-----\nAAAA\n-----END CERTIFICATE REQUEST-----\n"
        + "A" * 100,
    ]
    for pem in weak:
        response = auth.client.post(path, headers=headers, json={"csr_pem": pem})
        assert response.status_code == 422, response.text
        assert response.json()["error"]["code"] in {"csr_rejected", "invalid_request"}
    assert auth.client.post(path, headers=headers, json={"csr_pem": "x" * 4097}).status_code == 422
    assert auth.client.post(path, headers=headers, json={"csr_pem": "x" * 9000}).status_code == 413
    for days in (0, 366):
        assert (
            auth.client.post(
                path, headers=headers, json={"csr_pem": csr_for(new_key()), "validity_days": days}
            ).status_code
            == 422
        )
    ok = auth.client.post(
        path, headers=headers, json={"csr_pem": csr_for(rsa.generate_private_key(65537, 3072))}
    )
    assert ok.status_code == 201 and ok.json()["certificate"]["key_algorithm"] == "rsa-3072"


def test_issuance_is_unavailable_without_a_configured_ca(mtls_env) -> None:
    env = mtls_env
    env.sensors.auth.app.state.sensor_mtls = SensorMtls(mode="off")
    response = issue(env, env.sensors.sensor["id"])
    assert response.status_code == 503 and response.json()["error"]["code"] == "ca_unavailable"
    listed = env.sensors.auth.client.get(f"/api/v1/sensors/{env.sensors.sensor['id']}/certificates")
    assert listed.json()["issuance_available"] is False


# ------------------------------------------------------------------ the sensor mode


def test_required_mode_needs_both_certificate_and_bearer(mtls_env) -> None:
    env, token = mtls_env, mtls_env.sensors.token
    fingerprint = issued_fingerprint(env, env.sensors.sensor["id"])
    refused = beat(env, token)
    assert (
        refused.status_code == 401
        and refused.json()["error"]["code"] == "sensor_certificate_required"
    )
    assert beat(env, token, cert_headers(env, fingerprint)).status_code == 200
    # A certificate alone grants nothing: the bearer is still required.
    no_bearer = env.proxy.post(BEAT, headers=cert_headers(env, fingerprint), json=heartbeat_body())
    assert no_bearer.status_code == 401
    assert no_bearer.json()["error"]["code"] == "sensor_unauthenticated"
    wrong = beat(env, token[:-4] + "AAAA", cert_headers(env, fingerprint))
    assert wrong.status_code == 401


def test_certificate_for_another_sensor_or_tenant_is_a_mismatch(mtls_env) -> None:
    env, auth = mtls_env, mtls_env.sensors.auth
    other_fingerprint = issued_fingerprint(env, env.other["id"])
    mismatch = beat(env, env.sensors.token, cert_headers(env, other_fingerprint))
    assert mismatch.status_code == 401
    assert mismatch.json()["error"]["code"] == "sensor_certificate_mismatch"
    assert beat(env, env.other["token"], cert_headers(env, other_fingerprint)).status_code == 200
    # A certificate belonging to a sensor in a different tenant.
    foreign_client = TestClient(auth.app)
    foreign = signin(auth, "foreign", client=foreign_client, tenant="lab-b")
    segment = foreign_client.post(
        "/api/v1/capture-segments",
        headers=mutation_headers(foreign),
        json={
            "slug": "foreign-seg",
            "name": "Fictional",
            "capture_scope": "Synthetic fixture only",
        },
    ).json()
    sensor = foreign_client.post(
        "/api/v1/sensors",
        headers=mutation_headers(foreign),
        json={
            "slug": "foreign-sensor",
            "name": "Fictional foreign sensor",
            "capture_segment_id": segment["id"],
            "capture_mode": "fixture",
        },
    ).json()["sensor"]
    cert = foreign_client.post(
        f"/api/v1/sensors/{sensor['id']}/certificates",
        headers=mutation_headers(foreign),
        json={"csr_pem": csr_for(new_key())},
    )
    assert cert.status_code == 201, cert.text
    cross = beat(
        env, env.sensors.token, cert_headers(env, cert.json()["certificate"]["fingerprint"])
    )
    assert (
        cross.status_code == 401 and cross.json()["error"]["code"] == "sensor_certificate_mismatch"
    )


def test_expired_not_yet_valid_revoked_and_unknown_certificates_are_refused(mtls_env) -> None:
    env, auth = mtls_env, mtls_env.sensors.auth
    sensor_id = env.sensors.sensor["id"]
    token = env.sensors.token
    response = issue(env, sensor_id, days=2)
    view = response.json()["certificate"]
    headers = cert_headers(env, view["fingerprint"])
    assert beat(env, token, headers).status_code == 200
    # Not yet valid: the server clock is behind the certificate's start.
    auth.clock.now = auth.clock.now - timedelta(hours=1)
    early = beat(env, token, cert_headers(env, view["fingerprint"]))
    assert (
        early.status_code == 401 and early.json()["error"]["code"] == "sensor_certificate_invalid"
    )
    # Expired.
    auth.clock.now = auth.clock.now + timedelta(days=3)
    late = beat(env, token, cert_headers(env, view["fingerprint"]))
    assert late.status_code == 401 and late.json()["error"]["code"] == "sensor_certificate_invalid"
    with transaction(auth.engine) as session:
        row = session.scalar(
            select(SensorCertificate).where(SensorCertificate.id == UUID(view["id"]))
        )
        assert row.state == "active" and validity_of(row, auth.clock()) == "expired"
    auth.clock.now = datetime(2026, 11, 5, 12, 0, tzinfo=UTC)
    # Revoked.
    fresh = issue(env, sensor_id).json()["certificate"]
    assert beat(env, token, cert_headers(env, fresh["fingerprint"])).status_code == 200
    auth.client.post(
        f"/api/v1/sensors/{sensor_id}/certificates/{fresh['id']}/revoke",
        headers=mutation_headers(env.sensors.info),
        json={"rationale": "Synthetic lab certificate revocation"},
    )
    gone = beat(env, token, cert_headers(env, fresh["fingerprint"]))
    assert gone.status_code == 401 and gone.json()["error"]["code"] == "sensor_certificate_invalid"
    # A certificate from a foreign CA is unknown to the registry even if a proxy vouched for it.
    unknown = beat(env, token, cert_headers(env, "ee" * 32))
    assert (
        unknown.status_code == 401
        and unknown.json()["error"]["code"] == "sensor_certificate_invalid"
    )


def test_forged_or_badly_signed_header_never_counts_as_a_certificate(mtls_env) -> None:
    env, token = mtls_env, mtls_env.sensors.token
    fingerprint = issued_fingerprint(env, env.sensors.sensor["id"])
    good = cert_headers(env, fingerprint)
    other = issued_fingerprint(env, env.other["id"])
    # A perfectly signed header from a peer that is not the proxy is ignored.
    stranger = TestClient(env.sensors.auth.app)  # peer "testclient"
    forged = beat(env, token, good, client=stranger)
    assert (
        forged.status_code == 401
        and forged.json()["error"]["code"] == "sensor_certificate_required"
    )
    for bad in (
        cert_headers(env, fingerprint, key=b"x" * 44),
        {**good, "x-mediguard-client-signature": "0" * 64},
        cert_headers(env, fingerprint, path="/api/v1/other"),
    ):
        rejected = beat(env, token, bad)
        assert rejected.status_code == 401
        assert rejected.json()["error"]["code"] == "sensor_certificate_required"
    # In off mode the same forged header is simply ignored and bearer authority is unchanged.
    env.sensors.auth.app.state.sensor_mtls = SensorMtls(mode="off", proxy_key=PROXY_KEY)
    assert beat(env, token, good, client=stranger).status_code == 200
    assert beat(env, token, {**good, "x-mediguard-client-signature": "0" * 64}).status_code == 200
    # Off mode still refuses a verified certificate that belongs to another sensor.
    assert beat(env, token, cert_headers(env, other)).status_code == 401


def test_rotation_overlap_keeps_both_certificates_until_the_old_is_revoked(mtls_env) -> None:
    env, auth = mtls_env, mtls_env.sensors.auth
    sensor_id, token = env.sensors.sensor["id"], env.sensors.token
    old = issue(env, sensor_id).json()["certificate"]
    new = issue(env, sensor_id).json()["certificate"]
    assert old["fingerprint"] != new["fingerprint"] and old["serial"] != new["serial"]
    for item in (old, new):
        assert beat(env, token, cert_headers(env, item["fingerprint"])).status_code == 200
    auth.client.post(
        f"/api/v1/sensors/{sensor_id}/certificates/{old['id']}/revoke",
        headers=mutation_headers(env.sensors.info),
        json={"rationale": "Rotation complete for lab sensor"},
    )
    assert beat(env, token, cert_headers(env, old["fingerprint"])).status_code == 401
    assert beat(env, token, cert_headers(env, new["fingerprint"])).status_code == 200


# ------------------------------------------------------------------ MFA seal and migration


def test_mfa_factor_sealed_in_v1_is_read_and_resealed_as_v2_on_next_use(auth_env) -> None:
    from mediguard_api.mfa import totp

    from tests.integration.mfa_support import challenge, step_now, verify

    env = auth_env
    secret, _, _ = enroll(env)
    vault = MfaVault(VAULT_KEY)
    with transaction(env.engine) as session:
        factor = session.scalar(
            select(UserMfaFactor).where(
                UserMfaFactor.tenant_id == env.scope.tenant_id,
                UserMfaFactor.user_id == env.ids["admin"],
            )
        )
        assert factor.secret_sealed.startswith("v2.")
        factor.secret_sealed = vault.seal_v1_for_tests(secret, factor.tenant_id, factor.user_id)
    pending = challenge(env)
    code = totp.code_for(secret, step_now(env) + 1)
    assert verify(env, pending["challenge_token"], code).status_code == 200
    with transaction(env.engine) as session:
        sealed = session.scalar(
            select(UserMfaFactor.secret_sealed).where(
                UserMfaFactor.tenant_id == env.scope.tenant_id,
                UserMfaFactor.user_id == env.ids["admin"],
            )
        )
        assert sealed.startswith("v2.")


def test_reseal_command_rewrites_only_readable_v1_rows(auth_env) -> None:
    env = auth_env
    secret, _, _ = enroll(env)
    vault = MfaVault(VAULT_KEY)
    with transaction(env.engine) as session:
        factor = session.scalar(
            select(UserMfaFactor).where(UserMfaFactor.tenant_id == env.scope.tenant_id)
        )
        factor.secret_sealed = vault.seal_v1_for_tests(secret, factor.tenant_id, factor.user_id)
    with transaction(env.engine) as session:
        assert reseal_all(session, vault) == (1, 0)
    with transaction(env.engine) as session:
        factor = session.scalar(
            select(UserMfaFactor).where(UserMfaFactor.tenant_id == env.scope.tenant_id)
        )
        assert factor.secret_sealed.startswith("v2.")
        assert vault.open(factor.secret_sealed, factor.tenant_id, factor.user_id) == secret
        assert reseal_all(session, vault) == (0, 0)
        # A seal made under another key is counted, never rewritten or exposed.
        factor.secret_sealed = MfaVault("z" * 40).seal_v1_for_tests(
            secret, factor.tenant_id, factor.user_id
        )
        assert reseal_all(session, vault) == (0, 1)


def test_migration_roundtrip_and_downgrade_refusals(mtls_env) -> None:
    env = mtls_env.sensors.auth
    # Empty of certificates and v2 factors: a clean down and up, with no model drift.
    with env.engine.begin() as connection:
        command.downgrade(migration_config(connection), "0052_mfa_oidc")
        assert connection.scalar(text("SELECT to_regclass('sensor_certificates')")) is None
        command.upgrade(migration_config(connection), "head")
        command.check(migration_config(connection))
    assert issue(mtls_env, mtls_env.sensors.sensor["id"]).status_code == 201
    with pytest.raises(RuntimeError, match="certificates exist"):
        with env.engine.begin() as connection:
            command.downgrade(migration_config(connection), "0052_mfa_oidc")
    with env.engine.begin() as connection:
        assert connection.scalar(text("SELECT version_num FROM alembic_version")) == MIGRATION_HEAD
