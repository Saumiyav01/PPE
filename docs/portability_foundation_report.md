# PPE portability foundation: implementation and verification report

**Date:** 2026-12-26

**Scope requested:** the first four portability steps: dependency/environment control, PPE/runtime separation, explicit target profiles, and isolation of ISA-specific scanner/injector rules.

## Executive status

The NUCLEO-F446RE passed twelve physical-board cases covering boot, task completion, panic unwind, mutex release, both Hopter restart modes, and B2c recovery at two SWD-selected checkpoints and their scanner-listed S2 sites. The QEMU profile supplies the existing F10 campaign. The STM32F412 profile remains planned.

The pinned Hopter submodule, compiler, and Python environment are installed locally. The launcher now selects the local QEMU 6.2.0 package from Ubuntu Jammy, revision `1:6.2+dfsg-2ubuntu6.32`. APT verified the packages against the signed Ubuntu indexes. The memtrace build retains the pinned API v1 header and original counter callback. The only C source change makes the eight-byte trace signature an explicit byte array.

Two independent B0 build directories produced the same local SHA-256, `01bba2985fe2f3e959ba8013c572c6e5974b45fe27a15bfcc82bad1cf320dc96`. The recorded FACT-P01 hash starts with `808eb1cf`. The ELF contains source paths and the archived disassembly shows differences in the placement of `Arc::drop_slow` instances and their call targets. The available evidence does not isolate the cause of the layout differences. The original ELF or exact original build environment is needed to establish historical byte identity. The reference hash and its validation assertion remain intact.

A separate offline build from a copy of the same committed firmware and Hopter sources under `.tools/rebuild-source` produced `691a9a0935a653f467a3e13620b7731ac1c93db239ccf6d3cdcc5a0d97f2e160`. Its `.text`, `.rodata`, unwind index, and symbol tables differ from the ordinary checkout build. This demonstrates that moving the sources changes the current artifact even with the same locked dependencies and compiler. It does not identify the historical build path or prove that matching that path alone would restore the old hash.

## Changes made

### 1. Project-local dependency and toolchain boundary

- Added `toolchain/env.sh`. It points `CARGO_HOME`, `RUSTUP_HOME`, and uv caches/interpreters at `.tools/` in this checkout.
- Added `toolchain/bootstrap-rustup.sh`. It installs the rustup manager using a versioned archive and SHA-256 check, with both homes pointed inside the project.
- Changed `toolchain/install.sh` to use only that local rustup registry and to refuse silently falling back to a global rustup installation.
- Added `.tools/` to `.gitignore` and documented the setup in `README.md`.

The Hopter checkout is at commit `6d8b6f635c495c20914431f7bdc4ee1b0e9da375`. The patched compiler and Python dependencies are installed locally. GNU Make now invokes Cargo with `--locked`, so a dependency resolution change fails explicitly. The QEMU runtime lives in `.tools/qemu62`, and the local GLib headers and pkg-config used to compile memtrace live in `.tools/sysroot`.

### 2. PPE/runtime extension boundary

- Added `host/ppe/platforms/contracts.py` with shared protocols for site scanning, baseline trace capture, fault injection, and outcome classification. Those interfaces do not prescribe register names, memory layouts, clock units, or panic semantics.
- Added `host/ppe/platforms/runtime.py` for runtime/compiler panic semantics.
- Moved the current Hopter-specific panic sink mapping, stack-failure SVC number, destructor detection, and drop-panic class rule into `host/ppe/platforms/hopter.py`.
- Updated the scanner to ask the selected runtime adapter for those rules instead of embedding them in the generic scan loop.

This is a foundation, not a claim that the entire existing oracle and injector are already runtime-neutral. The current oracle, QEMU memory observations, Hopter task layouts, and campaign outcomes still contain Hopter/F10-specific assumptions. Those need to move behind runtime adapters before another OS can use the full PPE campaign.

### 3. Explicit profile registry

Added `host/ppe/platforms/profiles.py` with named profiles recording architecture, Rust target triple, object format, runtime adapter, board, scanner, injector, trace backend, clock domain, status, and evidence reference.

- `qemu-armv7em-hopter-f10` carries the repository’s recorded QEMU evidence reference and the local gate results below.
- `stm32f412-hopter` is **planned**. `stm32f446-hopter` records the physical smoke suite, firmware-controlled panic, and UART outcome capture.
- Unnamed NXP, Renesas, and TI targets are not listed as supported. Each requires a concrete MCU/board, ISA, toolchain, and runtime profile.

### 4. ISA rules isolated and unsupported inputs rejected

- Added `host/ppe/platforms/armv7em.py` for Thumb-2 decoding, ARM ELF format checks, Thumb call width, prologue trigger offsets, and the current QEMU semihosting exit pattern.
- Both the panic-site scanner and instruction-level CFG loader now select a profile and use the shared ARM decoder. They validate ELF32/little-endian/ARM format before decoding `$t` ranges, so they no longer silently treat an arbitrary ELF as Thumb-2.
- QEMU panic trigger calculations now call the ARMv7E-M adapter and require a profile with the implemented QEMU GDB/RSP injector. Planned hardware profiles fail with a clear unsupported-backend error.
- Added profile tests for deterministic registry behavior, rejection of undeclared profiles, and rejection of the F446 smoke profile by the QEMU campaign.

The existing QEMU GDB-RSP register protocol and Hopter RAM layout remain specialized. This change isolates the selection and trigger math; it does not create a hardware injector or another architecture’s decoder.

## Algorithms now encoded

### Profile selection and fail-closed behavior

```text
resolve(profile_id):
    profile = registry[profile_id] or error("unknown profile")
    for scanning, dispatch to the named scanner or reject the profile
    for a campaign, require the implemented QEMU F10 backend before touching output
    resolve the Hopter panic rules when the ARM scanner uses the Hopter runtime
```

No vendor name is used as a proxy for an ISA or runtime. A new board must name the complete combination.

### Current panic-site scan

```text
scan(ELF, profile):
    resolve profile and runtime semantics
    require ELF32 + little-endian + EM_ARM for the current decoder
    read .text, .symtab, and ARM mapping symbols
    build panic_sink_addresses by applying runtime.sink_class(symbol)
    for each $t code interval (skip $d data intervals; same rule in CFG loading):
        decode one Thumb-2 instruction
        if SVC immediate equals runtime.stack_failure_svc:
            emit stack-failure site; skip known prologue trailer bytes
        else if direct BL/BLX target is in panic_sink_addresses:
            emit call site and apply runtime drop-context reclassification
    sort by address and return
```

The algorithm deliberately does not claim discovery of indirect calls or tail branches; those were already documented scanner limitations. A future architecture adds its own decoder and runtime semantics rather than borrowing Thumb-2 instruction widths or SVC rules.

### Current Hopter/Thumb-2 injection trigger calculation

```text
trigger(site, profile):
    require profile.injector == qemu-gdb-rsp-v1
    if site class is S2 (Hopter stack-limit prologue):
        stop_pc = site.address - 2          # Thumb BGE.N before SVC 255
        resume_pc = stop_pc + 8             # skips branch, SVC, and two trailer shorts
        return_address = none
    else:
        stop_pc = site.address              # direct BL/BLX call site
        return_address = (site.address + 4) | 1  # Thumb return state
        resume_pc = none
```

These offsets are specific to the verified Hopter compiler pattern and Thumb-2. They are not a generic panic injection recipe.

## Verification performed

| Check | Result | Evidence |
|---|---|---|
| Patch whitespace check | Pass | `git diff --check` |
| Shell syntax | Pass | `bash -n toolchain/env.sh toolchain/bootstrap-rustup.sh toolchain/install.sh` |
| Python syntax compilation | Pass | `python3 -m py_compile` on changed Python files and new profile test |
| Python line-length check | Pass | Configured 100-character limit on modified Python files |
| Profile registry behavior | Pass | Deterministic registry and campaign rejection for the F446 smoke profile |
| Repo fact ledger | Pass | `python3 scripts/facts_check.py` (233 references, 33 ledger entries) |
| Firmware matrix build | Pass | `make elfs` using the local `segstk-rust` toolchain |
| Recorded B0 byte identity | Fail / open | Fresh B0 hash `01bba298…` does not match FACT-P01 prefix `808eb1cf` |
| V1 boot | Pass | Four cases in the local QEMU 6.2 validation run |
| V2 scanner | Pass | `pytest validation/test_V2_scanner.py` (4 passed) |
| Memtrace V3 | Pass | Two deterministic trace cases in the local QEMU 6.2 validation run |
| V4 injection and V5 oracle | Pass | The combined V1–V5 run passed all 25 cases on local QEMU 6.2 |
| V9 campaign | Pass | 11 cases passed, including scoring, output validation, resume, and shard rejection |
| Gate R | 27 passed, 1 failed | The failure is the historical B0 hash assertion |
| Host, architecture fixture, and archived E1 records | Pass | 64 tests across `host/tests`, `validation/test_portability_elf.py`, and `validation/test_E1_record.py` |
| ARM inventory equivalence | Pass | Compared full site records from the Git HEAD scanner and the current scanner on each of the 16 locally built ELFs. Every record matched. B0 contains 107 sites. |
| F446 hardware smoke | 6 passed | OpenOCD flash verification and independently checked UART counters on the connected board |

No test result above is inferred from the committed E1 data. The E1 artifacts are cited only as pre-existing recorded evidence for the QEMU profile.

## Reference-book basis

The following books in `BOOKS FOR REFERENCE/` informed the boundaries and algorithms above. This report paraphrases their concepts and does not reproduce passages.

- Joseph Yiu, *The Definitive Guide to ARM Cortex-M3 and Cortex-M4 Processors*, Chapters 4–5 and 7–8: architecture, instruction decoding, and exception behavior are Cortex-M-specific, so these rules belong in an architecture adapter. Chapter 14 motivates treating debug/trace capability as a target capability rather than a universal property.
- John R. Levine, *Linkers and Loaders*: target triple, executable format, and linker/memory layout are build-profile inputs. The supplied PDF did not yield extractable text in this environment, so I used its subject as a design checklist and did not attribute a particular passage or chapter to it.
- *The Embedded Rust Book*, “Tooling for Embedded Rust Debugging” and “Panicking”: embedded debug transport is probe/tool-specific, and `no_std` panic behavior is selected by the program’s panic handler. PPE therefore records runtime/panic semantics in a profile instead of assuming all Rust targets unwind.
- Arpaci-Dusseau and Arpaci-Dusseau, *Operating Systems: Three Easy Pieces*, Chapters 4, 7, and 26–29: processes/tasks, schedulers, and locks have distinct abstractions and implementation state. That supports a runtime adapter boundary rather than interpreting every OS using Hopter’s task fields.
- Koren and Krishna, *Fault-Tolerant Systems*, Sections 5.1 and 10.5: acceptance criteria and fault-injection techniques must be explicit. The new planned profiles therefore do not inherit a “validated” status merely because a board is declared.
- Mara Bos, *Rust Atomics and Locks*, mutex and poisoning discussion: lock recovery policy is part of runtime semantics; it cannot be inferred from the Rust language or CPU architecture alone.
- Jane W. S. Liu, *Real-Time Systems* (provided lecture notes): real-time evidence concerns predictability and worst-case behavior, not simply a fast counter. PPE profiles label their clock domain so QEMU instruction counts are not conflated with board cycles.

## Follow-up implementation

1. Restored pinned dependencies, added a repeatable local QEMU installer, and ran the firmware, scanner, and emulator gates.
2. Added `python -m ppe.campaign --profile qemu-armv7em-hopter-f10` to the original F10 campaign. It resolves the backend before creating or cleaning output directories. Workers receive the profile ID. The frozen E1 runner still uses its recorded backend.
3. Moved Hopter’s task and mutex decoding into its platform module with a register and memory reader interface. The campaign delegates scoring to the Hopter runtime adapter. Empty traces produce unknown predicate values, and the campaign rejects a shard when a required predicate cannot be derived.
4. Tested a linked non-ARM fixture through both ARM entry points and compared the ARM site inventories against the pre-refactor scanner.
5. Added a scanner-only RV32I profile using GNU RISC-V binutils. The fixture declares an explicit panic function ending in `ebreak` and uses no unwinding. The scanner reads eligible function ranges, decodes direct `jal ra` calls, sign-extends the immediate and adds it to the instruction address, then emits sites whose target equals the panic symbol. Indirect calls, compressed instructions, and emulator or probe control are outside this fixture’s coverage. [RISC-V RV32I instruction reference](https://docs.riscv.org/reference/isa/unpriv/rv32.html)

The NXP, Renesas, and TI board profiles still need specific MCU targets, runtime ports, and hardware evidence. The RISC-V fixture demonstrates the scanner boundary offline.

## STM32F446RE hardware validation

On 2026-12-26, OpenOCD 0.12.0 detected an ST-LINK/V2.1 (`0483:374b`, firmware `V2J46M33`), a Cortex-M4 r0p1, device ID `0x10006421`, and 512 KiB of flash. OpenOCD and its additional shared libraries came from the configured Ubuntu APT repository and were extracted into `.tools/openocd/`. The UART observations came from the ST-LINK virtual COM port at `/dev/ttyACM0`, 115200 baud. This build and flash workflow uses the patched Rust toolchain and OpenOCD. CubeMX is optional for this workflow.

The first flash verification attempt on the **original backup** timed out in the OpenOCD CRC routine. Two independent reads of the entire 524,288-byte flash bank then matched byte-for-byte. The original image is saved as `build/f446/original-flash.bin` with SHA-256 `aec1233da7504389bff87aefe542c63795332a024bbc53f91479a81733e4a8cb`. All six subsequent programming operations reported `** Verified OK **`. The board was left with the B1c panic image loaded.

### Board changes and test algorithm

- Added the F446 linker map with 512 KiB of flash at `0x08000000` and 128 KiB of SRAM at `0x20000000`. The build selects Hopter’s existing F446 vector table and startup code. USART2 on PA2 AF7 provides the test output. The smoke binary uses the reset clock (16 MHz HSI) and updates SysTick for a nominal 1 ms tick. See the [STM32F446RE datasheet](https://www.st.com/resource/en/datasheet/stm32f446re.pdf) and [RM0390 reference manual](https://www.st.com/resource/en/reference_manual/rm0390-stm32f446xx-advanced-armbased-32bit-mcus-stmicroelectronics.pdf).
- Build baseline and panic images for each spawn mode. In each panic image, the first worker attempt mutates shared state while holding a mutex and panics before leaving the critical section. A stack-local destructor increments an independent counter during unwind. The supervising task must acquire the same mutex afterwards and print the counters. B0 should stop the original worker. B1r and B1c should run a second attempt to completion. The host checks the complete expected boot and result lines within five seconds.
- The design follows the fault injection and observation distinction in Koren and Krishna’s *Fault-Tolerant Systems*. The mutex acquisition and destructor observations apply the synchronization and exception concepts in the local copies of *Operating Systems: Three Easy Pieces* and Joseph Yiu’s *The Definitive Guide to ARM Cortex-M3 and Cortex-M4 Processors*.

### Captured results

| Image | Starts | Panics requested | Drops | Shared value | Completions |
|---|---:|---:|---:|---:|---:|
| B0 baseline | 1 | 0 | 1 | 1 | 1 |
| B0 panic | 1 | 1 | 1 | 1 | 0 |
| B1r baseline | 1 | 0 | 1 | 1 | 1 |
| B1r panic | 2 | 1 | 2 | 2 | 1 |
| B1c baseline | 1 | 0 | 1 | 1 | 1 |
| B1c panic | 2 | 1 | 2 | 2 | 1 |

Raw UART and OpenOCD logs are in `build/f446/run-q90ydleq/` and `build/f446/run-gpmhknv_/`. Both complete passes had byte-identical paired UART logs. The OpenOCD logs record each ELF’s SHA-256. A separate SWD breakpoint check using the B1c panic ELF halted in Thread mode at Hopter’s `start_unwind_entry` (`PC=0x08008074`, `PSP=0x20001dc8`), then resumed. PPE’s scanner processed the six images and reported 99 sites per B0 image and 100 per B1r/B1c image. These are scanner inventories. The hardware suite exercised one source-level panic per panic case, and the inventories alone do not establish coverage of that specific panic instruction.

The post-change host run passed 64 tests, QEMU V1 passed all four cases, and Ruff, strict mypy, the FACT ledger check, and `git diff --check` passed. The fresh QEMU B0 build reproduced the local `01bba298…` SHA-256 from the executive status.

The mutation persists after the panic in B0, B1r, and B1c (shared value 1 in B0 panic, 2 in the restarted cases). Those cases verify cleanup, lock release, and restart policy. The follow-up adds transactional state checks for B2c.

### B2c checkpoint injection and observation

B2c uses Hopter's concurrent restart mode with a mutex-protected staged update in the F446 test workload. A worker sets the dirty flag before modifying the staged value. Explicit commit publishes the staged value and clears the flag. Unwinding releases the mutex while preserving the dirty flag. The restarted worker checks that flag, counts a detection, discards the staged candidate, and starts from the committed value. This follows the dirty-flag scheme in the [PPE blueprint](blueprint.md), with an explicit staged/committed split for the test object.

The host resolves checkpoint and mailbox addresses from the exact ELF being flashed. It verifies the image, performs a reset to restore the peripheral clock state after programming, breaks at the selected Thumb address, checks the stopped PC, and reads four words over SWD. With the processor halted it writes the chosen panic request into the mailbox, removes the breakpoint, and resumes. The firmware consumes the request once. The host checks all UART counters and the final dirty flag. The first SWD attempt used a resume immediately after flashing and captured garbled UART bytes. Resetting after flash resolved the issue.

| Physical B2c case | SWD snapshot (dirty, staged, committed, detections) | Panics | Final committed | Final detections |
|---|---|---:|---:|---:|
| Baseline | None | 0 | 1 | 0 |
| Firmware panic before commit | None | 1 | 1 | 1 |
| SWD before setting dirty, PC `0x08001e98` | `0, 0, 0, 0` | 1 | 1 | 0 |
| SWD before commit, PC `0x08001efe` | `1, 1, 0, 0` | 1 | 1 | 1 |
| Direct S2 diversion before setting dirty, trigger PC `0x08001ea8` | `0, 0, 0, 0` | 1 | 1 | 0 |
| Direct S2 diversion before commit, trigger PC `0x08001f0e` | `1, 1, 0, 0` | 1 | 1 | 1 |

For direct S2 injection, the runner requires exactly one scanner S2 site in each named function. It applies the existing Thumb-2 trigger calculation and breaks on the stack-check branch immediately before the conditional SVC. At the verified stop it records RAM, writes a host-delivered-fault marker, and sets the PC to the ELF's Hopter unwinder entry (`0x0800827c` in this build). LR is preserved so the unwind begins from the caller's frame. The firmware panic counter reads zero in these two cases because they enter the unwinder directly. Restart and destructor counters independently verify recovery.

All twelve cases passed in two runs with byte-identical paired UART logs, including the six B0/B1r/B1c controls. Every B2c case ended clean and completed once. The five B2c fault cases each recorded two worker starts and two destructor calls. Raw logs and image hashes are in `build/f446/run-71oqcpym/` and `build/f446/run-kn1qlw6k/`. The board was left with the B2c baseline image. Ruff, strict mypy, the FACT ledger, and 64 host/portability/record checks passed.

The runner covers two selected S2 sites and records bounded RAM snapshots and UART outcomes. Full F10/F10m scanner-site coverage (including other panic classes and repeated occurrences), the memory-event stream needed by the full oracle, and V6 comparison remain open. The B2c implementation lives in the F446 test workload. The historical B0 hash gap remains separate.

### Repeat the test

On this checkout, run the following with the same Nucleo connected. The runner programs eight images across twelve cases and writes a separate evidence directory for each execution. The runner uses the project-local Python environment for the existing ELF parser and PPE scanner.

```bash
make f446-elfs
.tools/venv/bin/python scripts/test_f446.py --port /dev/ttyACM0
```

On another Ubuntu Resolute amd64 checkout with the pinned Rust toolchain already set up, install project-local OpenOCD first with `bash toolchain/bootstrap-openocd.sh`.
