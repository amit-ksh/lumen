"""Signed update lab (F12; ADR-0058). Local lab; HA/fleet gated. No database or network."""

import base64
import json
import re
from pathlib import Path

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from mediguard_api.appliance import cli
from mediguard_api.appliance.manifest import (
    UpdateRefused,
    build_payload,
    load_signed,
    sign_manifest,
)
from mediguard_api.appliance.updater import Appliance, Ports

IMAGE = "registry.lab.invalid/mediguard/api@sha256:" + "a" * 64


class Recorder:
    def __init__(self, healthy: bool = True, migrate_fails: bool = False) -> None:
        self.calls: list[str] = []
        self.healthy = healthy
        self.migrate_fails = migrate_fails

    def ports(self) -> Ports:
        return Ports(
            backup=self.backup,
            migrate=self.migrate,
            health=self.health,
            restore_db=self.restore,
            sleep=lambda _s: None,
        )

    def backup(self) -> str:
        self.calls.append("backup")
        return "bk-1"

    def migrate(self, head: str) -> None:
        self.calls.append(f"migrate:{head}")
        if self.migrate_fails:
            raise RuntimeError("boom")

    def health(self) -> bool:
        self.calls.append("health")
        return self.healthy

    def restore(self, backup_id: str) -> str:
        self.calls.append(f"restore:{backup_id}")
        return "restored"


def seed_of(key: Ed25519PrivateKey) -> str:
    raw = key.private_bytes(
        serialization.Encoding.Raw,
        serialization.PrivateFormat.Raw,
        serialization.NoEncryption(),
    )
    return base64.b64encode(raw).decode()


def make_bundle(
    tmp: Path,
    key: Ed25519PrivateKey,
    version: str = "1.1.0",
    head: str = "0052_next",
    name: str = "bundle",
) -> tuple[Path, Path]:
    bundle = tmp / name
    bundle.mkdir()
    (bundle / "api.tar").write_bytes(b"api-image-" + version.encode())
    (bundle / "units.tar").write_bytes(b"units-" + version.encode())
    (bundle / "RELEASE_NOTES.txt").write_text("notes " + version, encoding="utf-8")
    payload = build_payload(
        version=version,
        min_previous_version="1.0.0",
        migration_head=head,
        bundle_dir=bundle,
        artifact_files=["api.tar", "units.tar"],
        release_notes_file="RELEASE_NOTES.txt",
        images=[IMAGE],
    )
    manifest = tmp / f"manifest-{name}.json"
    manifest.write_text(json.dumps(sign_manifest(payload, key)), encoding="utf-8")
    return manifest, bundle


@pytest.fixture
def key() -> Ed25519PrivateKey:
    return Ed25519PrivateKey.generate()


def appliance(
    tmp_path: Path, key: Ed25519PrivateKey, rec: Recorder, head: str = "0051"
) -> Appliance:
    root = tmp_path / "root"
    root.mkdir()
    app = Appliance(root, key.public_key(), rec.ports())
    app.init_state("1.0.0", head)
    return app


def verify_code(app: Appliance, manifest: Path, bundle: Path) -> str:
    with pytest.raises(UpdateRefused) as refused:
        app.verify(manifest, bundle)
    return refused.value.code


def test_valid_update_applies_in_order(tmp_path: Path, key: Ed25519PrivateKey) -> None:
    rec = Recorder()
    app = appliance(tmp_path, key, rec)
    manifest, bundle = make_bundle(tmp_path, key)
    outcome = app.apply(manifest, bundle)
    assert outcome.ok and outcome.code == "applied"
    assert rec.calls == ["backup", "migrate:0052_next", "health"]
    assert app.state()["current_version"] == "1.1.0"
    assert (app.root / "releases" / "1.1.0" / "api.tar").is_file()


def test_backup_is_taken_before_any_change(tmp_path: Path, key: Ed25519PrivateKey) -> None:
    order: list[str] = []
    rec = Recorder()
    ports = rec.ports()
    app = appliance(tmp_path, key, rec)
    manifest, bundle = make_bundle(tmp_path, key)

    def backup() -> str:
        order.append(f"backup releases={sorted(p.name for p in (app.root / 'releases').iterdir())}")
        return "bk-1"

    app.ports = Ports(backup, ports.migrate, ports.health, ports.restore_db, ports.sleep)
    assert app.apply(manifest, bundle).ok
    assert order == ["backup releases=[]"]


def test_backup_failure_aborts_before_change(tmp_path: Path, key: Ed25519PrivateKey) -> None:
    rec = Recorder()
    app = appliance(tmp_path, key, rec)
    manifest, bundle = make_bundle(tmp_path, key)

    def failing() -> str:
        raise RuntimeError("down")

    app.ports = Ports(failing, rec.migrate, rec.health, rec.restore, lambda _s: None)
    outcome = app.apply(manifest, bundle)
    assert outcome.code == "backup_failed"
    assert app.state()["current_version"] == "1.0.0"
    assert rec.calls == []


def test_bad_signature_refused(tmp_path: Path, key: Ed25519PrivateKey) -> None:
    rec = Recorder()
    app = appliance(tmp_path, key, rec)
    manifest, bundle = make_bundle(tmp_path, key)
    envelope = json.loads(manifest.read_text())
    raw = bytearray(base64.b64decode(envelope["signature"]))
    raw[0] ^= 1
    envelope["signature"] = base64.b64encode(bytes(raw)).decode()
    manifest.write_text(json.dumps(envelope))
    outcome = app.apply(manifest, bundle)
    assert outcome.code == "signature_invalid"
    assert rec.calls == []


def test_modified_payload_refused(tmp_path: Path, key: Ed25519PrivateKey) -> None:
    rec = Recorder()
    app = appliance(tmp_path, key, rec)
    manifest, bundle = make_bundle(tmp_path, key)
    envelope = json.loads(manifest.read_text())
    envelope["payload"]["migration_head"] = "0099_evil"
    manifest.write_text(json.dumps(envelope))
    assert app.apply(manifest, bundle).code == "signature_invalid"


def test_wrong_key_refused(tmp_path: Path, key: Ed25519PrivateKey) -> None:
    rec = Recorder()
    app = appliance(tmp_path, key, rec)
    other = Ed25519PrivateKey.generate()
    manifest, bundle = make_bundle(tmp_path, other)
    outcome = app.apply(manifest, bundle)
    assert outcome.code == "signing_key_mismatch"
    assert rec.calls == []


def test_downgrade_and_same_version_refused(tmp_path: Path, key: Ed25519PrivateKey) -> None:
    rec = Recorder()
    app = appliance(tmp_path, key, rec)
    app.init_state("2.0.0", "0051")
    manifest, bundle = make_bundle(tmp_path, key, version="1.1.0")
    assert app.apply(manifest, bundle).code == "downgrade_refused"
    manifest2, bundle2 = make_bundle(tmp_path, key, version="2.0.0", name="same")
    assert app.apply(manifest2, bundle2).code == "version_not_newer"
    assert rec.calls == []


def test_previous_version_too_old_refused(tmp_path: Path, key: Ed25519PrivateKey) -> None:
    rec = Recorder()
    app = appliance(tmp_path, key, rec)
    app.init_state("0.9.0", "0051")
    manifest, bundle = make_bundle(tmp_path, key)
    assert app.apply(manifest, bundle).code == "previous_version_too_old"


def test_tampered_artifact_refused(tmp_path: Path, key: Ed25519PrivateKey) -> None:
    rec = Recorder()
    app = appliance(tmp_path, key, rec)
    manifest, bundle = make_bundle(tmp_path, key)
    (bundle / "api.tar").write_bytes(b"evil-image-1.1.0")
    outcome = app.apply(manifest, bundle)
    assert outcome.code == "artifact_digest_mismatch"
    assert rec.calls == []
    assert not (app.root / "releases" / "1.1.0").exists()


def test_tampered_release_notes_and_missing_artifact_refused(
    tmp_path: Path, key: Ed25519PrivateKey
) -> None:
    rec = Recorder()
    app = appliance(tmp_path, key, rec)
    manifest, bundle = make_bundle(tmp_path, key)
    (bundle / "RELEASE_NOTES.txt").write_text("changed")
    assert verify_code(app, manifest, bundle) == "release_notes_digest_mismatch"
    (bundle / "units.tar").unlink()
    assert verify_code(app, manifest, bundle) == "artifact_missing"


def test_unpinned_image_and_traversal_name_refused(tmp_path: Path, key: Ed25519PrivateKey) -> None:
    bundle = tmp_path / "b"
    bundle.mkdir()
    (bundle / "n.txt").write_text("x")
    with pytest.raises(UpdateRefused) as unpinned:
        build_payload(
            version="1.1.0",
            min_previous_version="1.0.0",
            migration_head="0052",
            bundle_dir=bundle,
            artifact_files=["n.txt"],
            release_notes_file="n.txt",
            images=["registry.lab.invalid/mediguard/api:latest"],
        )
    assert unpinned.value.code == "image_not_pinned_by_digest"
    with pytest.raises(UpdateRefused):
        build_payload(
            version="1.1.0",
            min_previous_version="1.0.0",
            migration_head="0052",
            bundle_dir=bundle,
            artifact_files=["../n.txt"],
            release_notes_file="n.txt",
            images=[],
        )
    # A signed manifest that names a traversal path is still refused on load.
    payload = build_payload(
        version="1.1.0",
        min_previous_version="1.0.0",
        migration_head="0052",
        bundle_dir=bundle,
        artifact_files=["n.txt"],
        release_notes_file="n.txt",
        images=[IMAGE],
    )
    payload["artifacts"][0]["file"] = "../n.txt"
    signed = json.dumps(sign_manifest(payload, key)).encode()
    with pytest.raises(UpdateRefused) as traversal:
        load_signed(signed, key.public_key())
    assert traversal.value.code == "artifact_name_invalid"


def test_health_failure_rolls_back_and_restores_database(
    tmp_path: Path, key: Ed25519PrivateKey
) -> None:
    rec = Recorder(healthy=False)
    app = appliance(tmp_path, key, rec)
    manifest, bundle = make_bundle(tmp_path, key)
    outcome = app.apply(manifest, bundle, health_attempts=2)
    assert not outcome.ok and outcome.code == "health_check_failed"
    assert rec.calls == ["backup", "migrate:0052_next", "health", "health", "restore:bk-1"]
    state = app.state()
    assert state["current_version"] == "1.0.0" and state["migration_head"] == "0051"
    assert not (app.root / "releases" / "1.1.0").exists()
    events = [
        json.loads(line)["event"] for line in (app.root / "journal.jsonl").read_text().splitlines()
    ]
    assert events == ["backup_taken", "rolled_back"]


def test_migration_failure_rolls_back(tmp_path: Path, key: Ed25519PrivateKey) -> None:
    rec = Recorder(migrate_fails=True)
    app = appliance(tmp_path, key, rec)
    manifest, bundle = make_bundle(tmp_path, key)
    outcome = app.apply(manifest, bundle)
    assert outcome.code == "apply_failed"
    assert "restore:bk-1" in rec.calls
    assert app.state()["current_version"] == "1.0.0"


def test_health_failure_without_migration_does_not_restore_database(
    tmp_path: Path, key: Ed25519PrivateKey
) -> None:
    rec = Recorder(healthy=False)
    app = appliance(tmp_path, key, rec, head="0052_next")
    manifest, bundle = make_bundle(tmp_path, key)
    assert app.apply(manifest, bundle, health_attempts=1).code == "health_check_failed"
    assert not any(c.startswith("restore") for c in rec.calls)


def test_failed_restore_is_reported(tmp_path: Path, key: Ed25519PrivateKey) -> None:
    rec = Recorder(healthy=False)
    app = appliance(tmp_path, key, rec)
    manifest, bundle = make_bundle(tmp_path, key)

    def restore(_id: str) -> str:
        raise RuntimeError("no")

    app.ports = Ports(rec.backup, rec.migrate, rec.health, restore, lambda _s: None)
    outcome = app.apply(manifest, bundle, health_attempts=1)
    assert outcome.code == "health_check_failed_and_db_restore_failed"


def test_operator_rollback_after_successful_update(tmp_path: Path, key: Ed25519PrivateKey) -> None:
    rec = Recorder()
    app = appliance(tmp_path, key, rec)
    manifest, bundle = make_bundle(tmp_path, key)
    assert app.apply(manifest, bundle).ok
    rec.calls.clear()
    outcome = app.rollback()
    assert outcome.ok
    assert rec.calls == ["restore:bk-1"]
    assert app.state()["current_version"] == "1.0.0"
    assert app.state()["migration_head"] == "0051"
    assert app.rollback().code == "nothing_to_roll_back"
    # The same update can be applied again after a rollback.
    assert app.apply(manifest, bundle).ok


def test_rollback_refuses_when_previous_release_was_tampered(
    tmp_path: Path, key: Ed25519PrivateKey
) -> None:
    rec = Recorder()
    app = appliance(tmp_path, key, rec)
    m1, b1 = make_bundle(tmp_path, key, version="1.1.0", name="one")
    assert app.apply(m1, b1, health_attempts=1).ok
    m2, b2 = make_bundle(tmp_path, key, version="1.2.0", head="0053_more", name="two")
    assert app.apply(m2, b2).ok
    (app.root / "releases" / "1.1.0" / "api.tar").write_bytes(b"tampered")
    assert app.rollback().code == "artifact_digest_mismatch"
    assert app.state()["current_version"] == "1.2.0"


def test_not_installed_and_oversized_manifest(tmp_path: Path, key: Ed25519PrivateKey) -> None:
    rec = Recorder()
    app = Appliance(tmp_path, key.public_key(), rec.ports())
    manifest, bundle = make_bundle(tmp_path, key)
    assert app.apply(manifest, bundle).code == "appliance_not_installed"
    app.init_state("1.0.0", "0051")
    big = tmp_path / "big.json"
    big.write_bytes(b"x" * (1024 * 1024 + 1))
    assert app.apply(big, bundle).code == "manifest_too_large"
    big.write_text("not json")
    assert app.apply(big, bundle).code == "manifest_malformed"


def test_secrets_never_in_output_state_or_journal(
    tmp_path: Path, key: Ed25519PrivateKey, monkeypatch: pytest.MonkeyPatch, capsys, caplog
) -> None:
    seed = seed_of(key)
    monkeypatch.setenv("TEST_UPDATE_KEY", seed)
    monkeypatch.setenv("MEDIGUARD_UPDATE_SIGNING_KEY_REF", "env:TEST_UPDATE_KEY")
    bundle = tmp_path / "b"
    bundle.mkdir()
    (bundle / "a.tar").write_bytes(b"a")
    (bundle / "N.txt").write_text("n")
    out = tmp_path / "m.json"
    code = cli.main(
        [
            "sign", "--manifest", str(out), "--bundle-dir", str(bundle), "--version", "1.1.0",
            "--min-previous", "1.0.0", "--migration-head", "0052", "--artifact", "a.tar",
            "--release-notes", "N.txt", "--image", IMAGE,
        ]
    )  # fmt: skip
    assert code == 0
    pub = tmp_path / "pub.txt"
    from mediguard_api.appliance.manifest import public_line

    pub.write_text("# lab key\n" + public_line(key.public_key()))
    root = tmp_path / "root"
    root.mkdir()
    rec = Recorder(healthy=False)
    Appliance(root, key.public_key(), rec.ports()).init_state("1.0.0", "0051")
    base = ["--appliance-root", str(root), "--public-key-file", str(pub)]
    assert cli.main(["verify", *base, "--manifest", str(out), "--bundle-dir", str(bundle)]) == 0
    assert cli.main(["status", *base]) == 0
    assert (
        cli.main(["apply", *base, "--manifest", str(out), "--bundle-dir", str(bundle)], rec.ports())
        == 1
    )
    assert cli.main(["rollback", *base], rec.ports()) == 1
    text = capsys.readouterr().out + caplog.text
    text += "".join(p.read_text() for p in root.rglob("*.json*") if p.is_file())
    assert seed not in text and "secret" not in text.lower()
    assert re.search(r"local lab; HA/fleet gated", text)


def test_cli_wrong_key_and_missing_inputs(
    tmp_path: Path, key: Ed25519PrivateKey, capsys: pytest.CaptureFixture[str]
) -> None:
    manifest, bundle = make_bundle(tmp_path, Ed25519PrivateKey.generate())
    pub = tmp_path / "pub.txt"
    from mediguard_api.appliance.manifest import public_line

    pub.write_text(public_line(key.public_key()))
    root = tmp_path / "root"
    root.mkdir()
    Appliance(root, key.public_key(), Recorder().ports()).init_state("1.0.0", "0051")
    base = ["--appliance-root", str(root), "--public-key-file", str(pub)]
    assert (
        cli.main(["verify", *base, "--manifest", str(manifest), "--bundle-dir", str(bundle)]) == 1
    )
    assert "signing_key_mismatch" in capsys.readouterr().out
    assert cli.main(["verify", *base]) == 1
    assert cli.main(["verify", "--manifest", str(manifest), "--bundle-dir", str(bundle)]) == 1
