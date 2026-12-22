# AI Deployment for Vibe Coders: Companion Labs

Offline Python 3.11+ standard-library companion repository for **AI Deployment for Vibe Coders: Package, Serve, Scale, and Ship AI Workloads** by **Nathan Tran** (AI Engineering Series, Book 07 of 08).

All simulations run locally with zero third-party packages, zero network calls, zero GPU or Docker requirements, and zero persistent writes during execution.

## Quick Start

Run any chapter module from the repository root with Python 3.11+:

```bash
python -B -m labs.ch01_placement
python -B -m labs.ch06_batch --case paper
python -B -m labs.ch10_prompt --case campaign --json
python -B -m labs.ch11_rollout --case campaign --json
python -B -m unittest discover -s tests -v
```

- `--case paper` (default) reproduces the exact UTF-8 terminal trace printed in the book, including the final LF on Windows and Linux.
- `--case campaign` runs the extended scenario variants (in Chapter 11, it integrates all ten earlier chapter gates and the 22-row release replay suite).
- `--json` emits one deterministic compact, key-sorted UTF-8 JSON object ending in LF. Both renderers consume the computed observations.
- Exit code `0` means the simulation completed (including `HOLD` or `BLOCK` decisions; inspect the reported decision separately). Exit code `2` signals a CLI error or corrupt/tampered fixture.

## Chapter Modules

| Chapter | Module | Test Suite | Topic |
| --- | --- | --- | --- |
| 01 | `labs/ch01_placement.py` | `tests/test_ch01.py` | Placement and route eligibility |
| 02 | `labs/ch02_fit.py` | `tests/test_ch02.py` | Model weights and working memory fit |
| 03 | `labs/ch03_local.py` | `tests/test_ch03.py` | Local-only service and embedded fallback |
| 04 | `labs/ch04_bundle.py` | `tests/test_ch04.py` | Sealed content-addressed release bundles |
| 05 | `labs/ch05_ready.py` | `tests/test_ch05.py` | Startup readiness gates and restart fencing |
| 06 | `labs/ch06_batch.py` | `tests/test_ch06.py` | Continuous batching and KV block conservation |
| 07 | `labs/ch07_load.py` | `tests/test_ch07.py` | Open-loop load measurement and p95 tails |
| 08 | `labs/ch08_scale.py` | `tests/test_ch08.py` | Warm capacity scaling and gateway allowances |
| 09 | `labs/ch09_ledger.py` | `tests/test_ch09.py` | Serving window metering and cost ceilings |
| 10 | `labs/ch10_prompt.py` | `tests/test_ch10.py` | Prompt CI/CD evaluation and trial eligibility |
| 11 | `labs/ch11_rollout.py` | `tests/test_ch11.py` | Canary rollout, rollback, and verified recovery |

## Decision Legend and Units

- `ALLOW`: The proposed operation satisfies all policy, safety, and quality checks.
- `HOLD`: Pause or defer without applying the proposed effect.
- `BLOCK`: Deny an unsafe, tampered, or replayed operation before execution.
- `PROMOTE`: Complete clean multi-stage rollout evidence satisfies promotion gates.
- `RECOVERED` and `PAUSED`: Recovery status for the prior stable bundle.

The report identifies its primary case and subject bundle. In Chapter 10 the repaired prompt is the primary case; the short prompt and over-budget profile retain their separate HOLD decisions. Chapter 11 paper reports candidate T as HOLD, with S recovery recorded separately. The campaign reports a distinct changed candidate (20/22 HOLD, first 08N, owner 08) and repaired candidate (22/22 security matches, with PROMOTE contingent on all three stage checks). A zero-mismatch report means the simulated observations match the reviewed answers, including deliberate denials.
- Units: integer ticks, bytes, MiB (`1,048,576` bytes), cents, and token counts. Undefined ratios (such as division by zero deliveries) are reported as `null` in JSON (`None` in text) with an explicit reason.

## Fixture Integrity

`fixtures/manifest.json` pins the lowercase 64-character SHA-256 digests of `policy.json`, `cases.json`, `paper.json`, `campaign.json`, and `expected.json`. Every run hashes the raw bytes of all five files before decoding strict UTF-8 JSON with duplicate-key and non-integer rejection.

The policy carries the approved package and profile identities, the security policy transcribed from Book 06 and the release thresholds. Cases carry scripted adapter inputs. Paper and campaign carry ordered assignments. Expected carries independent decisions, traces, reasons, effects (including multiplicity), metrics, work, tick and safe audit projections. The original Book 06 replay controls live under `labs/security/` and receive only case inputs and policy. The security comparison preserves its canonical projection within the security scorecard.

When changing fixtures, first review the case inputs and intended outcomes against the manuscript and Book 06 source. Run the independent controls and compare all structured fields, confirm the projected effects, then review the candidate manifest, profile and exact record that binds them. After reviewing changes to both case and answer data, recompute the five raw-file SHA-256 pins and run the complete tests. The hashes establish byte integrity under the reviewed checkout assumption. Review is what establishes correctness.

The rollout checks the CI-issued record against the manifest, current policy, reviewed assignments, thresholds, profile and probe version before every stage. Each window reconciles independent assigned offers, terminal events and costs by ID. The comparison retains a fixed baseline and concurrent stable evidence at widths 1 and 5. Both tenant slices must satisfy the cost and p95 limits; the last width must pass the baseline comparison.

## Limitations

All timings, prices, memory allowances, and probe inputs are deterministic teaching fixtures. Real hardware behavior, container builds, GPU allocators, network isolation, and durable gateway storage require separate environment verification.

## License

MIT License. Copyright (c) 2026 Nathan Tran.
