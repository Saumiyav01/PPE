# PPE: Panic-Point Enumeration for Hopter

![PPE embedded recovery research. Rust and Hopter firmware tested through QEMU campaigns and STM32F446RE hardware checks.](docs/assets/ppe-banner.svg)

**[Overview](#overview)** · **[Architecture](#architecture)** · **[Quick start](#quick-start)** · **[Hardware](#hardware)** · **[Validation](#validation)** · **[E1 research record](#e1-research-record)** · **[Roadmap](#roadmap)**

## Overview

PPE is a research test harness for panic recovery in [Hopter](https://github.com/hopter-project/hopter), an embedded operating system written in Rust. It asks what happens to shared state and other tasks when a worker panics and Hopter unwinds it or restarts it. A few hand-picked fault sites can miss failures tied to a specific instruction or execution occurrence. PPE enumerates sites within its supported instruction classes, replays selected occurrences under QEMU, and records the evidence needed to judge each outcome.

| Execution path | What it covers | Status |
|---|---|---|
| QEMU / Cortex-M4 | ELF scanning, occurrence replay, injected execution, trace-based oracle, resumable datasets | Implemented and validated in the documented gates |
| NUCLEO-F446RE | Flash verification, unwind, mutex release, restart, and B2c recovery at two SWD checkpoints and their scanner-selected S2 sites | 12 hardware cases passed in two runs |
| RV32I | Static ELF scanning against a linked panic fixture | Scanner-only validation |

See the [research proposal](docs/proposal.md), [engineering blueprint](docs/blueprint.md), and [validation report](docs/portability_foundation_report.md) for scope, algorithms, and evidence.

## Architecture

```mermaid
flowchart LR
    Q["F10 / F10m ELF"] --> S["PPE static scanner"]
    H["F446 smoke ELF"] --> S
    S --> G["QEMU golden run"]
    G --> I["GDB-RSP injector"]
    I --> O["Trace and RAM oracle"]
    O --> P["Parquet runs and manifest"]
    S --> B["Selected S2 sites"]
    H --> F["OpenOCD flash and verify"]
    B --> F
    F --> C["F446 SWD snapshots and UART"]
    C --> L["Hardware evidence logs"]
```

### Working principle

1. **Firmware** (`firmware/`): the F10 workload. Three tasks (HIGH, MED, LOW) share one Hopter `Mutex`. The config feature picks the spawn mode and the environment features add load.
2. **Scanner** (`host/ppe/scanner`): disassembles the ELF and finds panic sites from the `.text` section. It reports sites per class (S1 to S4, see `adr/ADR-002`).
3. **Golden run** (`host/ppe/inject/qemu_replay.py`): an uninjected run under the memtrace plugin. It records the instruction count at every execution of every site.
4. **Injector**: starts a fresh QEMU, stops at the k-th execution of a site through GDB-RSP, snapshots the task and mutex state, diverts execution to the unwinder entry, and runs to the exit or the guest-time horizon (2x the build's golden-run instruction count, `adr/ADR-005`).
5. **Oracle** (`host/ppe/oracle`): a pure function, `classify(record, trace, golden, final, owner_addr) -> Outcome`. It never reads heartbeat counters or target logs.
6. **Campaign** (`host/ppe/campaign`): runs every (build, site, k) in a deterministic order, checkpoints each run as a Parquet shard, and merges them into one dataset and a manifest.

## Firmware matrix

Exactly one config feature per build:

| Config | Meaning |
|---|---|
| `B0` | tasks are not restartable |
| `B1r` | restartable, concurrent restart opted out (`spawn_restartable_no_concur`) |
| `B1c` | restartable, default concurrent restart (`spawn_restartable`) |
| `B2c` | concurrent restart with dirty-state detection and staged commit in the F446 fixture. The legacy F10 variant uses the B1c spawn mode and does not exercise that transaction. |

Two independent environment features:

| Feature | Effect |
|---|---|
| `hog` | adds a CPU-bound task at priority 7 (between MED and LOW) that never touches the mutex. It spins a fixed burst per period, then sleeps, so the run still terminates |
| `deep` | runs the locked increment six `#[inline(never)]` frames below `body`, with the guard held across all six frames |

The four builds with both features off are the reference configurations. Historical ELF hashes
are in `pilot/f10_baseline.sha256`. The current local B0 build repeats byte for byte in independent
build directories, but differs from its historical ELF. See the portability report for evidence.
Keep source line changes in mind when modifying the baseline code because the ELFs embed panic locations.

`make elfs` builds all 16 variants into `build/thumbv7em-none-eabihf/<config>[-hog][-deep]/f10.elf`.

## Quick start

### First-time setup

Use Linux, GNU Make, Git, Bash, and [uv](https://docs.astral.sh/uv/) with Python 3.12 or newer. The commands below run from the repository root. The project-local bootstraps were exercised on amd64 Ubuntu. The OpenOCD package bootstrap uses Ubuntu Resolute package names.

```bash
git submodule update --init -- third_party/hopter
bash toolchain/bootstrap-rustup.sh
bash toolchain/install.sh
source toolchain/env.sh
export UV_PROJECT_ENVIRONMENT="$PWD/.tools/venv"
uv sync --project host --locked
```

The firmware uses the patched `segstk-rust` toolchain pinned in [the toolchain lock](toolchain/hopter-rustc.lock). Rust, Python, and the board debugger artifacts can stay inside the checkout. For hardware testing, install the local OpenOCD runtime with `bash toolchain/bootstrap-openocd.sh`.

### QEMU quick start

```bash
bash toolchain/bootstrap-qemu62.sh
make elfs
make -C plugins/memtrace
make facts-check
.tools/venv/bin/python -m pytest host/tests -q
.tools/venv/bin/python -m pytest validation/test_V1_boot.py -q
```

The memtrace build requires a C toolchain, `pkg-config`, and GLib 2 development headers. It uses the checkout's `.tools/sysroot` when configured, or the host development tools. The QEMU bootstrap installs an APT-verified QEMU 6.2 runtime under `.tools/qemu62`.

## Hardware

The board suite uses a **NUCLEO-F446RE** and a USB data cable connected to the onboard ST-LINK. The firmware uses the STM32F446RE Cortex-M4, 512 KiB flash and 128 KiB SRAM. The onboard debugger provides both SWD and the virtual serial port. The suite uses the stock board routing, with no external wiring or peripherals. The terminal capture uses `lsusb` from `usbutils`. [ST board manual](https://www.st.com/resource/en/user_manual/um1724-stm32-nucleo64-boards-mb1136-stmicroelectronics.pdf) · [MCU datasheet](https://www.st.com/resource/en/datasheet/stm32f446re.pdf)

| Signal | Controller pin | Connected component | Purpose |
|---|---|---|---|
| SWDIO | PA13 | Onboard ST-LINK | Debug data and programming |
| SWCLK | PA14 | Onboard ST-LINK | SWD clock |
| USART2 TX | PA2, AF7 | ST-LINK virtual COM port | Firmware result frames at 115200 baud, 8N1 |

### Run the board suite and capture a screenshot

The runner replaces the connected target's firmware and leaves the B2c baseline image in flash. Use a dedicated test board or back up its firmware first. It requires access to both the ST-LINK USB device and the serial port. If the board appears under a different serial path, replace `/dev/ttyACM0`. CubeMX and CubeIDE are optional for this workflow.

```bash
make f446-elfs && bash -o pipefail -c '
  printf "\n=== PPE hardware validation | NUCLEO-F446RE ===\n"
  lsusb | grep -i "ST-LINK" || exit 1
  .tools/venv/bin/python scripts/test_f446.py --port /dev/ttyACM0 2>&1 |
    tee build/f446/terminal.log
'
```

Capture the lines from the header through the final `B2c-ppe_before_commit-s2` result. A successful run prints 12 `pass=true` result lines. The runner prints the evidence directory containing per-case OpenOCD logs, ELF hashes, SWD snapshots, and raw UART output. See the [hardware results](#hardware-case-results) for the captured screenshot and result table.

### B2c transaction checks

The worker takes the mutex, marks the candidate dirty, stages its update, and publishes the staged value on commit. An unwind releases the mutex and leaves the dirty flag set for the next worker. The replacement worker rejects the staged candidate, restarts from the committed value, and records the detection. OpenOCD reads RAM before the injected panic. UART provides the independent completion, destructor, and final-state counts.

## Running a campaign

A campaign is described by a JSON spec. `specs/campaign/matrix_16.json` is the full 16-cell matrix:

```sh
.tools/venv/bin/python -m ppe.campaign \
    --spec specs/campaign/matrix_16.json --root data --workers 7
```

| Flag | Default | Meaning |
|---|---|---|
| `--spec` | required | campaign spec (JSON) |
| `--root` | `data` | output directory |
| `--plugin` | `plugins/memtrace/memtrace.so` | memtrace plugin |
| `--workers` | physical cores minus one | one QEMU per worker, each pinned to its own physical core |
| `--tool-version` | `git describe --tags --always --dirty` | recorded in every row |

Spec fields: `name`, `builds` (config, `env: {hog, depth}`, ELF path), `funcs` (demangled function names to enumerate), `classes`, `ks` (which occurrences to inject), `horizon_s`.

Output under `--root`:

```
campaign_runs.parquet   unified dataset, one row per run (fixed Arrow schema)
manifest.json           spec hash, plugin hash, per-build build_id and counts, dataset hash
shards/<build_id>/      one atomic Parquet file per finished run (the checkpoints)
work/                   scratch for in-flight runs (discarded on every start)
```

Behaviours to rely on:

- **Resumable.** A rerun skips every shard that validates. Delete a shard to redo that run.
- **Loud on inconsistency.** A shard with the wrong schema, build, tool version, or one outside the work list stops the campaign.
- **Atomic.** A shard is written to `.tmp`, fsynced, read back and compared, then renamed.
- **Deterministic order.** Matrix order (config, then `hog`, then `depth`), then site, then `k`, independent of the spec's order.
- **Unique keys.** `(build_id, site_id, k)` is unique. `build_id` is the ELF's SHA-256, and `site_id` embeds the site address.
- **`T0a` reruns.** A run whose panic never reached the unwinder is retried up to twice, then kept with `terminal = T0a`.

## The oracle

What each run is judged on, and what is deliberately left empty (details in `pilot/P05_oracle_derivability.md`):

| Field | Status |
|---|---|
| `s_state`, `l_others`, `max_blocked_icount`, `t0` to `t3`, `terminal`, `label` | derived |
| `l_replacement`, `recovered` | derived for restartable configs, `None` for `B0` |
| `s_read` | derived by the two-pass oracle (`host/ppe/oracle/two_pass.py`, `read_verdicts()`): `True` when no accepted read at `o1_read_return` violates Inv_o. A point with no return stop is `True` by default. In `results/E1/points.jsonl` it is `True` for all 396 valid points and `None` for the 12 oracle-invalid points |
| `s_isolation` (`s_iso`) | derived by the two-pass oracle, against the stop-matched control (`adr/ADR-004`); `None` in the single-pass classifier |
| `d_out`, `missed_deadlines`, `detected`, `t4` | `None`: the available evidence cannot decide them |

Footnote: `s_isolation` is the single-pass classifier's field and stays `None`. `s_iso` is the two-pass predicate on the oracle record (`Omega.s_iso`), derived by comparing the injected run with the stop-matched no-fault control. They are different fields, not the same value computed twice.

## Rules of the repo

These are enforced by `scripts/facts_check.py` and the gates:

- **FACT ledger.** Every claim about Hopter, QEMU or the board that code depends on lives in `docs/facts.md` with a source location, and code cites it as `FACT-xxx`. Unverified behaviour is never coded against.
- **One QEMU launcher.** `host/ppe/qemu/launch.py` is the only place a QEMU command is built. It always passes `-icount shift=0,align=off,sleep=off` (`adr/ADR-003`).
- **No timing claims from QEMU.** Times are instruction counts. A *hang* is decided by a guest-time horizon of 2x the build's golden-run instruction count (`adr/ADR-005`), so machine load cannot create false hangs. A 600 s wall-clock guard only catches harness crashes and is reported as an error, never as a hang. Wrap long runs in `systemd-inhibit` so a suspend does not kill them.
- **Frozen inputs stay frozen.** `specs/campaign/*` and `prereg/` are not edited after the freeze tag, and validation expectations are never loosened to pass a test.
- **Strict typing.** `mypy --strict` with no `# type: ignore`.

## Validation

### Hardware case results

All 12 cases passed in two runs with byte-identical paired UART logs. OpenOCD verified each programmed image. The B2c rows also checked that no dirty transaction remained. An em dash means the case does not use a dirty-state detector. [Captured terminal evidence](docs/evidence/f446-terminal.txt) · [Hardware run report](docs/portability_foundation_report.md#stm32f446re-hardware-validation)

![Terminal capture of the NUCLEO-F446RE hardware validation showing all 12 cases passing](docs/evidence/f446-terminal.png)

*A repeat run on the connected NUCLEO-F446RE, including both direct S2 injections and their B2c dirty-state outcomes.*

| Verified case | Starts | Drops | Shared or committed value | Completions | Dirty detections |
|---|---:|---:|---:|---:|---:|
| B0 baseline | 1 | 1 | 1 | 1 | — |
| B0 firmware panic | 1 | 1 | 1 | 0 | — |
| B1r baseline | 1 | 1 | 1 | 1 | — |
| B1r firmware panic | 2 | 2 | 2 | 1 | — |
| B1c baseline | 1 | 1 | 1 | 1 | — |
| B1c firmware panic | 2 | 2 | 2 | 1 | — |
| B2c baseline | 1 | 1 | 1 | 1 | 0 |
| B2c firmware panic before commit | 2 | 2 | 1 | 1 | 1 |
| B2c SWD request before setting dirty | 2 | 2 | 1 | 1 | 0 |
| B2c SWD request before commit | 2 | 2 | 1 | 1 | 1 |
| B2c direct S2 diversion before setting dirty | 2 | 2 | 1 | 1 | 0 |
| B2c direct S2 diversion before commit | 2 | 2 | 1 | 1 | 1 |

The direct S2 pair isolates the transaction boundary. SWD read `dirty=0, staged=0, committed=0` before setting dirty and `dirty=1, staged=1, committed=0` before commit. Both injected runs reached a clean, single commit after restart. The firmware request counter stays at zero during direct PC diversion because the fault enters the unwinder without executing the firmware request branch.

### Software checks and research gates

| Test run | Recorded result | Scope |
|---|---|---|
| Host tests, RV32 fixture, E1 record checks | 64 passed | Unit and artifact checks |
| QEMU V1–V5 main F10 suites | 25 passed | Boot, scanner, memtrace, injection, oracle |
| QEMU V9 | 11 passed | Campaign mechanics |
| Gate R | 27 passed, 1 failed | Historical B0 byte-identity assertion remains open |
| Ruff, strict mypy, FACT ledger | Passed | Source checks |

These are recorded runs with their documented scope. See the [validation report](docs/portability_foundation_report.md) for the matching command evidence and exceptions.

```bash
make facts-check
.tools/venv/bin/ruff check host scripts
.tools/venv/bin/mypy --config-file host/pyproject.toml --strict host scripts/test_f446.py
.tools/venv/bin/python -m pytest +  host/tests validation/test_portability_elf.py validation/test_E1_record.py -q
```

| Gate | Checks |
|---|---|
| V1 | boot and baseline determinism |
| V2 | static scanner finds the expected sites |
| V3 | memtrace plugin is deterministic |
| V4 | injection harness and Task layout |
| V5 | oracle on real and corrupted runs |
| V7 | abstraction measurements (`pilot/V7_abstraction.md`) |
| V8-lite | seeded bug 1 positive control (`pilot/V8_lite.md`): PASS |
| V9 | campaign mechanics: resume idempotency, unique keys, no missing derivable fields, schema validation, core pinning |

Gate numbering follows proposal revision 8, with campaign mechanics now labeled V9. The recorded research exhibits include:

- **R** (`pilot/R_scanner_benchmark.md`): scanner recall and precision 1.000 in all 16 setting-and-class rows (the claim is scoped to `firmware/bench/` and this toolchain).
- **V2′** (`pilot/V2p_equivalence.md`): every injected/natural pair passed, 0 failures in P 32, Pd 52, X 32 and E 52 pairs (95% upper bounds 8.9%, 5.6%, 8.9%, 5.6%).
- **V3′** (`pilot/V3p_calibration.md`): 15 of 15 criteria pass; the oracle agrees with the reference model on 372 reads over 96 cells, with 0 false negatives and 0 false positives, and 0 of 96 cells are oracle-invalid.

V3′ executed 5 of the 1,000 required golden runs per config. The other 995 are inferred, not measured: under `adr/ADR-003` (`-icount shift=0,align=off,sleep=off`) an identical firmware, stop schedule and injection give a byte-identical trace, and the 5 runs gave one distinct Pass-2 trace per config. Marker stops are covered by the 96-cell matrix (Pass 2 with stops against Pass 1 without) and by `FACT-TICKSTOP` (every stop advances the tick). `PPE_V3P_GOLDEN_RUNS=1000` executes all of them (about an hour).

f10m oracle coverage: V5 itself runs on f10 builds only and was not re-run on f10m. The f10m builds are covered by `validation/test_V1_f10m.py` (boot determinism, site inventory, f10 baseline bytes), the two-pass oracle gates above, `validation/test_V8_lite.py` (`S_read` fires on the seeded f10m build and not on the unseeded one) and `validation/test_E1_record.py` (the committed E1 record is self-consistent). V6 (QEMU against hardware) is outside paper 1.

## E1 research record

Status: **complete**. Frozen by the annotated tag `prereg-E1-v1`. The frozen spec is `docs/preregistration_E1.md` plus the E1 plan and runner in `host/ppe/campaign/` (`e1run.py` refuses to start if they differ from the tag). `specs/campaign/matrix_16.json` is the earlier f10 spec; it is present at the tag but E1 does not read it. Protocol: `adr/ADR-004`, `ADR-005`, `ADR-006`.

- 516 points planned over 12 f10m builds: 408 ran, 108 were unreachable, 0 harness errors. 12 of 408 points (2.9%) are oracle-invalid, inside the 5% budget.
- Data: `results/E1/points.jsonl`, with `meta.json` and the sha256 `manifest.json` (dataset and every ELF). Analysis: `results/E1_report.md`, `results/E1_stats.json`, `results/E1_points.csv`.
- The paper leads with **H3** and reports it as it came out. Its precondition holds (4 failing signatures, one at 4 points). Part (b) of the preregistered prediction holds (random-25% sampling misses a signature in 32.8% of 1000 resamples, Wilson [0.300, 0.358]; adjusted p = 0). Part (a) fails: hand-placed sites miss at least one signature in 87.5% of resamples, not in every one, so the prediction as a whole is **not supported**. Signature point counts over 396 valid points: 272, 48, 8 and 4 (plus 64 recovered points).
- **H1** is a bounded non-falsification: 0 exposed reads; 24 of 132 valid B1c points exercised a read in the `[S' entry, t3]` window (24 reads in total), one-sided 95% upper bound **0.117** (0 of 24 read-exercised, 0 of 108 not exercised). The unconditional bound, 0.022 over all 132 points, is for completeness only. B1r had no read-exercised point, so the paired B1c-vs-B1r test is uninformative. A point with no return stop has `s_read = True` by default. See `results/E1_read_exposure_breakdown.json`.
- **H2** is not measurable from this record. **H4** is a descriptive finding: held-out accuracy 0.666 (22 classes, 11 non-homogeneous) is below the majority-signature baseline 0.686 and the coarse static baseline 0.686 on the same splits (`results/E1_h4_baselines.json`), so the abstraction as built does not predict outcomes beyond the base rate. The non-homogeneous classes show the recorded state omits something that decides the outcome.
- Protocol, hypotheses and the gate-to-artifact traceability table: `results/E1_protocol_addendum.md`. The 995 inferred V3' golden runs: `pilot/V3p_golden_run_inference.md`.
- Known limits: V5 is validated on f10 only (f10m is gated by `test_V1_f10m.py`, V3′, V8-lite and `test_E1_record.py`), and Pass-2 stops shift the cross-task interleaving (`FACT-TICKSTOP`, `adr/ADR-006`), which the report counts per cell.
- Re-run: `host/.venv/bin/python -m ppe.campaign.e1run` (about 5.3 h on 12 cores; refuses to start if frozen paths differ from the tag).

## Software layout

```
firmware/         F10, F10m, and F446 workloads with Hopter
  memory/f446/    F446 linker memory map
host/ppe/         Python package
  schemas/        pydantic records (Site, Point, Outcome, RunRecord)
  scanner/        static panic-site scanner
  qemu/           launcher and memtrace reader
  inject/         GDB-RSP and QMP clients, replay injector
  oracle/         classifier and batch scorer
  campaign/       orchestrator, shards, spec
  platforms/      target profiles, ISA adapters, and runtime contracts
plugins/memtrace/ QEMU TCG plugin (C)
scripts/          board runner, FACT checks, and research utilities
toolchain/        project-local Rust, QEMU, and OpenOCD bootstraps
validation/       executable gates and architecture fixtures
specs/campaign/   campaign specs
docs/             blueprint, proposal (rev 8), FACT ledger; archive/ holds rev 5
adr/              architecture decision records
pilot/            source-cited evidence behind the facts
```

Key implementation entry points are the [F446 firmware](firmware/src/f446_smoke.rs), [hardware test runner](scripts/test_f446.py), [static scanner](host/ppe/scanner/scan.py), [QEMU replay injector](host/ppe/inject/qemu_replay.py), and [campaign runner](host/ppe/campaign/run.py).

## Engineering decisions

- **Replay clock.** QEMU uses instruction counts and a guest-time horizon. The hardware path captures SWD checkpoints and UART outcomes. The two paths use different observation and timing domains. [Deterministic clock](adr/ADR-003-icount-deterministic-clock.md) · [Guest-time horizon](adr/ADR-005-guest-time-horizon.md)
- **Debugging on silicon.** The SWD runner resets after programming to restore the peripheral clock state. This resolved a garbled serial capture on the first checkpoint run. At each direct S2 diversion it checks the stopped PC, snapshots RAM, then updates PC while preserving LR for Hopter's unwind. [Board bring-up report](docs/portability_foundation_report.md#b2c-checkpoint-injection-and-observation)
- **Recovery evidence.** B0/B1r/B1c demonstrate that releasing a mutex during unwind can leave prior writes visible. The B2c fixture separates staged state from the committed value so recovery can discard an interrupted update. Its detector count and final committed value are verified independently.
- **Reproducibility.** Cargo uses locked dependencies and the patched compiler. The current B0 ELF reproduced locally across independent build directories. Its historical reference hash still differs, and moving the source tree changes the ELF. [Build evidence](docs/portability_foundation_report.md)

## Limitations and operating constraints

- Run flash and fault-injection tests on a development board. Programming replaces the current firmware. SWD intentionally halts execution and the resulting timestamps are unsuitable for deadline or worst-case timing claims.
- Scanner coverage follows known ELF symbol and instruction patterns. Indirect calls and some tail branches can escape discovery. Hardware evidence covers two selected S2 sites and bounded snapshots, rather than every site or a continuous memory-event stream.
- V5 was exercised on F10, with separate F10m coverage in the record and seeded-bug gates. H2 remains unmeasurable in E1. Unsupported oracle fields stay `None` where the evidence does not decide them.

## Roadmap

| Work | Status | Remaining verification |
|---|---|---|
| F446 bring-up and B2c fixture | Verified | Repeat the 12-case suite when changing the board code or toolchain |
| F10/F10m hardware campaign | Partial | Extend SWD replay to other panic classes and repeated hits, capture oracle memory events, then run V6 against QEMU |
| STM32F412 and NXP, Renesas, TI targets | Planned | Select concrete boards and add firmware, debugger, and observation adapters before claiming support |
| RV32 execution | Scanner fixture verified | Add a runtime and a target-specific injection backend |
| Historical ELF identity | Open | Compare against the original artifact or build environment |

## References and acknowledgements

- The [Hopter project](https://github.com/hopter-project/hopter) provides the embedded runtime and patched compiler workflow. See the [pinned dependency](third_party/hopter) for upstream source and license information.
- Hardware configuration follows the [NUCLEO-64 user manual](https://www.st.com/resource/en/user_manual/um1724-stm32-nucleo64-boards-mb1136-stmicroelectronics.pdf), [STM32F446RE datasheet](https://www.st.com/resource/en/datasheet/stm32f446re.pdf), and [RM0390 reference manual](https://www.st.com/resource/en/reference_manual/rm0390-stm32f446xx-advanced-armbased-32bit-mcus-stmicroelectronics.pdf).
- The [FACT ledger](docs/facts.md), [research proposal](docs/proposal.md), [engineering blueprint](docs/blueprint.md), and [E1 protocol addendum](results/E1_protocol_addendum.md) document assumptions, methodology, and artifact provenance.
