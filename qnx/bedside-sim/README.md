# bedside-sim

SYNTHETIC lab simulator of a networked bedside device for QNX 8.0 (ADR-0065). Not a medical device, not an agent, lab use only.

Build (Windows cmd, QNX SDP 8.0): `build.bat` produces `build/bedside-sim-x86_64` and `build/bedside-sim-aarch64le` (C11, `-Wall -Wextra`, warning-clean).
Deploy and run (WSL): `../scripts/deploy-and-run.sh --duration 90`.

Full instructions, modes, privilege notes and limits: `docs/qnx-lab.md`. Real run output: `docs/qnx-lab-evidence.md`.
