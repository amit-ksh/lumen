# MediGuard demo video script (3 to 5 minutes)

Local lab, synthetic data only. Every number, device, MAC, domain and alert in this video comes from reviewed fixtures. Nothing here is a capture of a real network, a real device or a patient. Screenshots of each scene are produced by `node scripts/demo_screenshots.mjs` into `artifacts/demo/` (ignored by git; set `DEMO_OUT_DIR` to write elsewhere, for example `artifacts/demo/final`).

Runtime: about 4 minutes 20 seconds at a calm pace. Sign in as **analyst** for scenes 3 to 6 and as **admin** for scenes 7 and 8. Passwords are in `data/generated/local-demo/credentials.json`; read them there, never type them on screen in a way a viewer can read, and never put them in a description or a thumbnail.

## Pre-recording checklist

1. Services: `python scripts/mg.py infra-up`, then API, worker and web on 8010 and 3010 (see the Environment section of `docs/claude-program.md`). `python scripts/doctor.py --services` must say `ready`.
2. Seed (safe to repeat, changes nothing the second time): `python scripts/mg.py seed-demo-scenario`. It must end with `complete: every expected alert family is present`.
3. Recent heartbeat. The Overview calls contact "recent" for 180 seconds only. Start `python scripts/mg.py seed-demo-scenario --keepalive` in a spare terminal (it seeds, then sends a heartbeat every 60 seconds until Ctrl-C) and keep it running while you record.
4. Audit anchor. Anchors go stale as soon as you sign in (each sign-in is an audit entry). Immediately before recording run `python scripts/mg.py audit-anchor --tenant-slug synthetic-lab`. If the MinIO lab is down the Audit page shows "none"; say so honestly (scene 8).
5. Browser: Chrome or Edge, window exactly 1440x900, zoom 100 percent, a fresh profile or a private window, bookmarks bar hidden.
6. Motion: **reduced-motion OFF** (Windows Settings, Accessibility, Visual effects, Animation effects ON). The count-up, bar growth and heartbeat pulse are part of the story.
7. Hide the Next.js dev overlay: the small "N" badge at the lower left and any red error toast. Run the web app from a production build (`pnpm build`, then `pnpm --filter @mediguard/web start --port 3010`) for the cleanest recording, or press the badge's close option in dev. Close devtools.
8. Browser tabs: only the app. Notifications off. Turn off any screen-reader or extension overlays.
9. Reset steps if you need a clean take. The unread items you change on camera are the new note, the assignee change on a network incident and the approval of the NAC suggestion. To get the suggestion back, delete the lab database volume of this worktree only (`docker compose -p mgclaude down -v`), then `db-migrate`, `seed-demo`, `seed-demo-scenario --keepalive`. After any DB reset also: (a) move or clear the forwarder checkpoints in `data/generated/forwarder/` (they remember batches the new DB has never seen, so the fixtures would be skipped); (b) use a fresh audit anchor bucket (set `AUDIT_ANCHOR_BUCKET` in the ignored `.env` to a new name and run `audit-anchor --init-bucket --tenant-slug synthetic-lab`), because the old WORM bucket still holds a locked anchor from the wiped chain and refuses the new one with `anchor_object_conflict`; never delete the MinIO container, volume or old bucket. Run `seed-demo-scenario --keepalive` during seeding and recording so the sensor does not open heartbeat-gap alerts. Do not do this in any other checkout. Do not reset a shared lab.
10. Read budgets: each role gets 120 reads a minute. Do not rehearse and record in the same minute; if a page says "try again in N seconds", wait it out, do not work around it.
11. Known clutter: this lab database also holds leftover items from earlier QA runs (a revoked "QA R2" sensor shown as a stale contact, QA probe investigations, one QA baseline revision). They are real lab history and the seed never deletes anything. Either start from a fresh volume (step 9) or avoid scrolling to them. If you do show Sensors, narrate the stale one as the example of a telemetry gap.

## Honest-claims rules

Say these things:

- "Agentless network monitoring of **metadata** from a lab replay. No agent on the device."
- "Alerts are **investigative signals** for a human to review."
- "Silence from a sensor is a **telemetry gap**, not proof that anything is wrong or fine."
- "Everything you see is **synthetic lab data**."
- "Severity, evidence confidence and identity confidence are **three separate things**."

Never say or show:

- "detects compromise", "detects attacks", "stops", "blocks", "protects patients" or "secure".
- "clinical", "clinically validated", "patient safety", "FDA", "HIPAA compliant", "certified", "compliant" or "approved by" any regulator.
- That MediGuard sees processes, files, firmware, or anything inside a device.
- That it works on QNX or on real hospital traffic. It has not been tested on either.
- Anything that advises disconnecting, disabling, isolating or replacing a device. There is no such action in the product and none must be implied.
- "AI" as a detector. The detection rules are deterministic and versioned. External AI is off.
- Production readiness, SLAs, or independence of the audit anchor (it is a local lab store, not independent custody).

## Storyline

### Scene 1: Landing page (0:00 to 0:30). Signed out at `http://127.0.0.1:3010/`

Click path: open the root URL, pause on the hero, scroll slowly through "How it works", stop on the boundaries section and the synthetic-demo notice, scroll back up.

Point out: the boundary statements and the synthetic demo notice.

Voice-over: "This is MediGuard, a local-lab prototype for agentless monitoring of network metadata around medical-device networks. It does not install anything on a device, and it does not look inside one. It reads connection metadata, applies deterministic rules, and hands a human the evidence. Here are the limits, stated up front: synthetic data only, no clinical claims, and an alert is a signal to investigate, not a verdict."

### Scene 2: Sign in (0:30 to 0:50)

Click path: **Sign in**, workspace `synthetic-lab`, username `analyst`, password from the credentials file (type it off camera or pre-fill it), **Sign in**.

Optional MFA (adds 20 seconds): after sign-in click the shield icon in the top bar (**Account security**), show the status, then say the line below. Enrolling needs an authenticator app and turns on the second step for that account, so only do it on a throwaway user, not on `analyst` or `admin`.

Voice-over: "Sign-in is per workspace. The session lives in a protected cookie. Accounts can add a time-based second factor; the secret is sealed with a key the server resolves from a secret reference and is never shown again after setup."

### Scene 3: Overview (0:50 to 1:35). Analyst

Click path: you land on **Overview**. Wait three seconds for the numbers to count up and the bars to grow. Point at the sensor-contact card (recent contact, pulsing), then **Pause live refresh**, then resume it. Scroll once to show Visibility gaps and Open investigations.

Point out: the "Capture coverage unverified" banner, retained alerts split by kind (network, sensor visibility, signal), the sensor contact card, the line "Refreshes every 60 seconds while this tab is visible", and the Visibility gaps card text "Silence is a telemetry gap, not a safe state".

Voice-over: "The Overview is live. Counts animate when data changes, the sensor card pulses with the last heartbeat, and the page refreshes every sixty seconds while it is visible. You can pause that. The banner is deliberate: sensor contact only proves a heartbeat arrived. It does not prove we see all traffic. And a quiet sensor is a visibility gap, never a safe state."

### Scene 4: One alert's evidence (1:35 to 2:20). Analyst

Click path: **Alerts**, scroll to **Investigative alert records** (the unified list shows network, sensor and signal rows together). Filter **Rule** = `NET-001`, **Apply alerts filters**, **Review alert** on the first row. Scroll through the evidence panel.

Point out: the three chips, "Low or medium severity", "Evidence confidence" and "Identity confidence", which are separate; the rule id and version; the specification digest; source time versus record time; the original recorded connection facts.

Voice-over: "This alert says a device talked to a peer that is not in its approved baseline. Notice three separate properties. Severity is how much attention the rule asks for. Evidence confidence is how solid the recorded facts are. Identity confidence is how sure we are which device the address belongs to. They never collapse into one score. The rule is deterministic and versioned, and the original evidence is right here, with the source clock kept apart from the server's receive time."

### Scene 5: A DNS alert and an identity alert in the same workflow (2:20 to 3:05). Analyst

Click path: **Alerts**, **Rule** = `DNS-001`, apply, **Review alert**. Show the chips and the facts. Click **Back to alerts**, set **Rule** = `ID-002`, apply, **Review alert**. Show the subject "Segment address 192.0.2.50" and the identity chips (identity confidence unknown).

Point out: the same list, same evidence layout, same workflow for network, DNS and identity signals; DNS-001 names the queried name as synthetic text; ID-002 shows two synthetic hardware addresses claiming one address, with "not proof of compromise" in the description.

Voice-over: "DNS and passive identity are optional enrichments, off by default, and switched on here only for the demo lab. They feed the same alert list and the same workflow. A DNS name outside the approved suffix, or two hardware addresses claiming one network address, is worth a human look. It is not proof of anything. The hardware addresses here are synthetic, and no packet payload is ever stored."

### Scene 6: An investigation (3:05 to 3:45). Analyst

Click path: **Incidents**, open **Demo: DNS name outside the approved suffix (synthetic)** (already assigned, two notes, under review). Show **Human action history**. Then go back, open any unassigned network incident, **Change assignee** (pick the analyst, short rationale), **Add note** (one sentence), **Return to open** or leave the status, and open the history again.

Point out: assignee, status "Under review", the linked DNS-001 alert, immutable notes, and the history with version numbers.

Voice-over: "Humans own the outcome. An investigation records who it is assigned to, the notes, the status, and every change in an append-only history. The assistant never changes status, never closes anything, and never advises taking a device out of service. This tool supports a person's review; the decisions stay with people."

### Scene 7: CMMS or NAC import suggestion (3:45 to 4:10). Admin

Click path: sign out, sign in as `admin`. **Settings**, scroll to **Asset, NAC and LLDP imports (synthetic files)**, show the applied batches, then **Pending binding suggestions**: one suggestion for a synthetic hardware address. Click **Approve**, rationale "Synthetic demo approval", **Confirm approval**.

Point out: the "Local lab only; external gate open" label; that importing created a suggestion only; nothing changed in how devices are identified until a person approved it.

Voice-over: "Asset inventory and network-access exports arrive as plain files. They are previewed first, then applied. A network-access record only ever becomes a suggestion. It changes nothing until an administrator approves it, and the approval is audited."

### Optional scene 7b: Edit a capture segment and show its history (about 25 seconds). Admin

Click path: **Capture segments**, on the segment card click **Edit segment**, change the **Description** (for example "Fictional lab bench segment"), **Save segment**. The card moves to version 2. Click **Revision history** and show the v1 "Created" and v2 "Edited" entries.

Point out: edits are admin-only and versioned; the history is append-only; an edit changes the declared scope text only and never changes how past events were attributed.

Voice-over: "Capture segments describe where a sensor looks. An administrator can edit one or archive it, and every change adds a revision that cannot be altered afterwards. Editing the description does not rewrite what earlier evidence was attributed to."

### Scene 8: Audit chain and anchor (4:10 to 4:40). Admin

Click path: **Audit**. Click **Check the local chain** and wait for "verified". Point to the anchor block.

Point out: "Local audit chain: verified"; **Anchor status** with anchors recorded, anchored sequence and "Entries since latest anchor" (small, because you approved a suggestion just now; that is normal); the wording "Local lab; independent custody gated".

Voice-over: "Every action is written to a hash-chained audit log. Checking the chain proves the entries are consistent. Signed anchors of the chain head are also written to a write-once lab bucket, so a rewrite of history can be detected. In this lab the bucket is local, so this is not independent custody, and the page says so."

If the store is down: "The anchor store is not running in this recording, so the page shows no anchors; the chain check still works."

### Scene 9: Close (4:40 to 5:00). Admin, back on Overview or the landing page

Voice-over: "To recap the limits. This is a synthetic lab. It reads network metadata only, so it knows nothing about processes, files or device internals. It has not been tested on real clinical networks or on QNX hardware. It makes no clinical claims, takes no control actions, and its alerts are signals for human review. A silent sensor means a gap in what we can see. Thanks for watching."

End card text (optional): "Synthetic lab data. Investigative signals, not findings. No clinical claims."

## Screenshot index

`artifacts/demo/`: `01-landing-top`, `01-landing-boundaries`, `02-sign-in`, `03-overview`, `03b-overview-full`, `04-alerts-unified`, `05-alert-net-evidence`, `06-alert-dns`, `07-alert-identity`, `08-incidents-list`, `09-investigation-detail`, `10-settings-imports`, `10b-pending-suggestion`, `11-audit-chain-anchor`, `12-sensors`, `13-devices`, `14-baselines`, `15-network-events`, `16-users`, `17-capture-segments`, `17b-segment-revision-history`, `18-overview-admin`, `19-account-security`.

## What the seed does and does not do

`python scripts/mg.py seed-demo-scenario` (local lab only; it refuses any other configuration) reads state first and writes only what is missing, so a second run changes nothing and your edits survive. It sends the reviewed NET fixtures (normal, new peer, failures, volume) through the forwarder and runs the detection worker; turns on DNS enrichment and passive identity for the lab and the fixture sensor; approves one fictional domain suffix and one hardware binding; imports a CMMS file and a NAC file; creates one human investigation; onboards a second tenant (`demo-isolation-b`) through the operator CLI and proves it sees none of the first tenant's records; and anchors the audit chain if the MinIO lab is up.

Two honest limits. The baseline and binding APIs refuse start times in the past, so for the DNS and identity fixtures only the `ts` field is re-based and compressed to just after the approval; every other field is the reviewed row. NET-004 (connection volume) needs a limit that is effective at the fixtures' November source times, which the API forbids, so the volume fixture adds events but no volume alert.
