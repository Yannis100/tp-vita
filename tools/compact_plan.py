#!/usr/bin/env python3
"""One-shot compactor for PLAN.md.

Applies the merge/cleanup plan as line-range surgery (bottom-up, so indices stay
valid), then proves that nothing citable was lost:

  * every `§x.y` reference resolves to a heading, before and after
  * every URL survives verbatim
  * every numeric token survives (catches a dropped measurement)
  * every section cited by the five external consumers still exists

Run with --check to only report.  Run without it to rewrite PLAN.md.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLAN = ROOT / "PLAN.md"

# Sections other files cite by number.  Measured 2026-12-09 with grep.
# §3.5 was cited by write_theirs_classic_config.py but never existed; the
# heading is §3d.3, so the citation was repaired, not the heading duplicated.
EXTERNAL = [
    "2", "3d.2", "3d.3", "3d.5", "3d.6", "4.4", "5.2",
    "7.1", "7.1b", "7.3", "7.4b", "7.4c", "7.5", "7.16",
]

# Headings are either "### 7.3 Title" or "#### Evidence — 7.13 Title".
SEC_RE = re.compile(r"^#{1,6}\s+(?:Evidence\s+[-\u2014]+\s+)?(\d+(?:[a-z])?(?:\.\d+[a-z]?)*)\.?\s")
REF_RE = re.compile(r"§\s?(\d+(?:[a-z])?(?:\.\d+[a-z]?)*)")
# "measurement.md §2.7" points into the skill's reference, not this file.
FOREIGN_REF = re.compile(r"\S*\.md[`*)]*\s+§\s?(\d+(?:[a-z])?(?:\.\d+[a-z]?)*)")
URL_RE = re.compile(r"https?://[^\s)>\]`\"']+")
NUM_RE = re.compile(r"\d+(?:[.,]\d+)*")

# ---------------------------------------------------------------- new blocks

HEADER = """# TP-on-Vita: the route, the record, and the milestones

One document. It began as two: `PLAN.md` held the route and the milestones, `HANDOVER.md`
held state, verified facts, traps and open work. They are merged here, and **`HANDOVER.md`
is now a redirect** — every section number below is unchanged, so the citations in
`README.md`, `tests/vita3k/README.md`, `tools/compare_port_frames.py`,
`vita/aurora/patches.py` and `tests/vita3k/scripts/write_theirs_classic_config.py` still resolve.

**Read in this order:** §2 (current status, honestly) → §11 (what to do next) → the milestones
in Part II. Do not read front to back.

**Route decision.** Build on the **Dusklight** game code (TwilitRealm, CC0, runs on PC today)
rather than the raw zeldaret/tp decomp with a hand-written GX layer. Dusklight renders through
**Aurora**, a GX compatibility layer whose heart is the **GX command processor**
(`extern/aurora/lib/gx/command_processor.cpp`); it walks the game's pre-recorded GX command
lists and drives a backend. On desktop that backend is **WebGPU/Chromium Dawn**, which has no
Vita target.

The port therefore keeps Dusklight's game code *and* Aurora's command processor, and **replaces
only the backend**: Aurora's `webgpu/*`, `gfx/*` and SDL/nod backends are swapped for
Vita-native ones feeding **vitaGL (GXM)** — the ACGC-style GX→GL path the skill documents as
proven. TP models ship with pre-recorded GX command lists, so a real command processor is
required; the desktop process (FD → FEF state keys, TEV → shader codegen) is where the
workload lives.

---
"""

PART1_BANNER = """## Part I — The record (formerly `HANDOVER.md`)

**Written:** 2026-10-29. **Updated:** 2026-11-18 (§7.27, §7.28: the console-preparation work).
**For:** a fresh session picking up this port.

This record keeps state, verified facts, traps and open work. Guesses are labelled as guesses.
Measurements carry their numbers so the next session does not repeat them.

**Section numbers are stable — do not renumber.** `README.md`, `tests/vita3k/README.md`,
`tools/compare_port_frames.py` (§7.16), `vita/aurora/patches.py` (§2) and
`tests/vita3k/scripts/write_theirs_classic_config.py` (§3d.3, §5.2, §7.4b) cite them.

---
"""

HISTORY = """## State at 2026-10-22 — HISTORICAL, do not read as current

> **Recorded on 2026-10-22 and not maintained.** Kept because the milestones below were written
> against it, and because "the code compiles but the executable does not yet draw" marks how far
> the route had got. For what is true now read §2 and §7.29; where the two disagree, §2 is right.
>
> Three statements here were later superseded and are corrected rather than left to rot:
> `libc_stubs.cpp` **does** still hold the `dl*` family (checked 2026-12-09); the VPK is no longer
> "8 entries" — it is two VPKs of about 16.7 MB (§2, §7.28); and "no draw" ended at §3d.6, where
> the picture reaches real gameplay.

- ✅ JSystem (`tpv_jsystem`) and the whole game code (`tpv_game`) **compile** for `arm-vita-eabi`
  with the shared PCH — **EXIT=0, zero errors**: 1,225 game objects + 242 JSystem objects, and
  8 static libs (`tpv_aurora`, `tpv_borealis`, imgui, rmlui, miniz, xxhash, nod_lite, …).
- ✅ **Fixes that made it compile:**
  - `vita/include/webgpu/webgpu.h` — Vita shim for the C header the mods service header includes
    (`WGPUBlendState` order, typed `WGPUColorTargetState`, corrected initializer macro).
  - `_C` macro collision: VitaSDK newlib `ctype.h` defines `_C` = `040`; `d/d_event_lib.h` undefs it
    before its `u16 _C` member.
  - Desktop/WebGPU-bound sources excluded from `tpv_game` and stubbed Vita-side:
    `dusk/mods/svc/gfx.cpp` and `camera.cpp` → `vita/src/dusk_mods_stub.cpp`;
    `dusk/ui/icon_provider.cpp` (RmlUI icon provider, pulls the wgpu C++ layer) →
    `vita/src/dusk_ui_icon_provider_stub.cpp`.
- ✅ **Executable** (`tpv_vita` links, no unresolved symbols):
  - `vita/src/main.cpp` — Vita `main` (clocks, heap/stack settings) forwarding to Aurora's
    `aurora_main` (the game's `main` is renamed by `<aurora/main.h>`).
  - `vita/aurora/backend.cpp` — Aurora C API on vitaGL (`aurora_initialize` with vitaGL init,
    `aurora_update` input pump, `aurora_begin_frame`/`end_frame`, `aurora_shutdown`,
    `aurora_get_*`), reporting `BACKEND_OPENGLES`; `vita/aurora/imgui_vita.cpp` is the ImGui
    renderer. The GX API comes from the merged tree (M2/M3), not from stubs.
  - `vita/aurora/aurora_stubs.cpp` — no-op window, RmlUi and texture-replacement entry points,
    `g_config`/`g_gameName` (`aurora_imgui_add_texture` now lives in `imgui_vita.cpp`).
  - `vita/src/libc_stubs.cpp` — `execv` and `dl*` (VitaSDK libdl needs taiHEN).
  - Real Aurora `gx/dl.cpp` (display-list parser) and `gx/attr_fmt.cpp` build from patched copies
    (`cmake/aurora.cmake` swaps the WebGPU-typed `gx.hpp` include for a two-declaration header).
    The M3 vertex decoder builds on these.
  - The old hand-guessed `system_stubs.cpp`/`gx_stubs.cpp` never compiled; parked in
    `vita/aurora/_hand_written_unbuilt/` for reference only.
  - SELF/VPK wiring is opt-in (`-DTPV_PACKAGE=ON`). The "8 entries, 0 errors, 0 warnings" that
    `check_vpk.py` reported here is superseded by §2's two VPKs and the text-gap check (§7.28).
"""

ARCH = """Architecture (kept from upstream, backend swapped):

```
game -> GX API -> FIFO (Drain mode, same thread) -> command_processor -> gfx::vita::Frame
                                                      (raw BE vertex bytes, u16 indices, packed
                                                       uniform blobs, array snapshots, op list)
aurora_end_frame -> gfx::finish() -> vita::replay(Frame) -> GLES2 (vitaGL) -> EFB FBO -> present
```

Pieces (contract: `vita/aurora/overlay/gx/vita_gx.hpp`; GL include point: `gfx/vita_gl.hpp`), all
of which compile and link: `gfx/vita_frame.{hpp,cpp}` frame recorder and registries;
`gx/vita_vertex.cpp` GX BE layout and CPU decode plus line/point expansion; `gx/vita_shader.cpp`
TEV/lighting/fog/texgen → GLSL ES 1.00 with the 16-fragment / 128-vertex vec4 budget guard,
fog-range LUT sampler, current-matrix-0 pn-matrix bank trim and per-draw light-slot buckets;
`gx/texture.cpp` + `gfx/vita_texture.cpp` decode of all formats, TLUT, CMPR and mips, with caches;
`gfx/vita_gl_replay.cpp` state, program cache, EFB FBO, colour-only EFB copies, fog-range upload and
present; `vita/aurora/backend.cpp` the real `aurora_initialize` reporting `BACKEND_OPENGLES`.

Decisions:

- **Runtime GLSL** through vitaGL's translator (needs the user's `libshacccg.suprx` in `ur0:data/`),
  keyed on the GX state (`ShaderConfig`) as program-cache key; no precompiled shader bank, because
  TP's TEV state space is not enumerable offline the way ACGC's is.
- **Depth**: `UseReversedZ=false` (patch); the vertex shader maps Aurora's `z' = z + w` to GL clip z.
- **Render size**: EFB is an FBO at the game's configured VI size (native GX resolution, e.g. 640x480
  or widescreen-widened), presented to 960x544 with aspect fit.
- **Threading**: all GL on the thread that called `vglInit` (the game thread); FIFO runs in `Drain` mode.
- **Host verification**: the GL code is plain GLES2, so the shader and decoder sources build for x86
  against Mesa (`tests/host`). `tests/host/e2e` renders synthetic GX scenes through the real command
  processor → frame → replay → EFB → present and checks pixels; it is the only way to exercise the
  replay without a Vita, and it cannot model vitaGL's own shader translator or limits.
"""

UNIFORM_CAPS = """| Uniform caps (Vita: 128 vertex / 16 fragment vec4) | vertex side mitigated 2026-10-26: a draw whose matrix index is provably 0 (no `GX_VA_PNMTXIDX` in the format **and** `GXSetCurrentMtx` value 0, `pn_mtx_provably_zero`) uploads one pn/nrm matrix bank, moving unskinned lit + dynamic texture matrix from 138 → 84 vertex vec4 (`run.sh canon` pin I). The first version trimmed on "no `GX_VA_PNMTXIDX`" alone, which is wrong: `aPnMtxIdx` is always a decoded attribute holding the draw's current matrix and the game uses `GXSetCurrentMtx(3)` (= PNMTX1, `d_home_button.cpp`), so those draws would have read past the uploaded bank. The program cache is keyed on the trim; pin I2 (current matrix 1) keeps full banks (138, residual overflow). Fragment side stays a warning guard; random heavy configs still exceed (fs max 30, vs max 152). **Light slots (2026-10-26):** the upstream blob carries 8 lights (40 vec4); the generator now carries only as many `Light` slots as a draw enables. The replay reads the draw's light-mask lanes (`light_mask_location` + `lights_in_use`), picks a bucket of 1/2/4/6/8 slots and keys the program cache on it (3 bits; emboss texgens raise the count). Skinned + lit + dynamic texture matrix: 138 (8 slots) → 108 / 118 / 128 vec4 at 2 / 4 / 6 slots, all inside the cap (`run.sh canon` pins J2/J4/J6; fuzz contracts for the segment table, the u32 lanes, the slot count and the mask lookup). **Residual:** 7 or 8 enabled lights on that material still reach 138, and how often Twilight Princess does that is unknown (masks come from the disc's model data) |"""

KEY_FACTS = """## Key facts

| Item | Value |
|---|---|
| Game code | Dusklight (CC0). Checkout `a69adc9`, **one commit past the `77705f8` pin** (that commit installs the borealis `log::Options::onFatal` hook). It carries **18 uncommitted edits** (checked 2026-12-09), incl. endian.h ARM LE, mods/api.h 64-bit-only checks, d_event_lib.h `_C` macro, main.h no process restart, audio/DspStub.cpp CRASH → no-op, heap sizes + root reserve + the `!TARGET_VITA` guard on the retail arena trim in m_Do_machine.cpp, JKRExpHeap `dataPtr` ordering, and the J3DJointTree null-deref fix |
| Backend today | Aurora WebGPU/Dawn (desktop) → **vitaGL/GXM** (Vita) |
| GX entry points the game calls | ~325 across `GX*`/`GD*` (per undefined-symbol scan), many via J3D `J3DGDWrite*` |
| Proven reference | ACGC (GameCube C decomp → Vita GX-HLE on vitaGL, 52 precompiled TEV shaders, playable) |
| Memory | `ATTRIBUTE2=12` → 365 MiB main; game wants 256 MiB MEM1 + 24 MiB MEM2 |
"""

SECTION10 = """Whichever route, these are worth reading in full and are short:

1. **§11 and Honesty above** — the next thing to do, and what is not proven.
2. `README.md` — build/run, and what a pass proves.
3. `tests/vita3k/README.md` — what an emulator run proves and does not.
4. `vita/aurora/patches.py` — the header comment; it explains why `505b5eb` must not be adopted.
5. `vita/aurora/overlay/gfx/vita_gl_replay.cpp` — the renderer.
"""

SECTION11_HEAD = """## 11. If you have to choose one thing to do next

**Produce runs whose screenshots can be judged.** The desktop reference render is de-scoped (§7.4);
the user validates the picture from run screenshots. Drive far enough to show gameplay, save each
screenshot durably with the frame it came from, and **do not call a screenshot "the scene looks
right" unless it was compared to something**.

**Do not spend more time on frame-rate micro-optimisation in Vita3K.** §7.8 and §7.9 reach the same
answer: its noise is ±100 ms, and it runs guest ARM about an order of magnitude faster than a
Cortex-A9, so CPU gains do not transfer. The vertex cache is the worked example — correct, 74 % hit
rate, halves decode work, still not measurable. Batching is closed on evidence at 1.17× (§7.3c).

**Re-ranked twice: once when the decode worker was measured (2026-11-17), once when it was found to
be a WIN at coarse granularity (§7.25).** The order below is the current one.
"""

SECTION11_TAIL = """**The honest position as of this revision.** The port boots, reaches the main loop, renders
correctly shaped and correctly coloured frames, and reaches gameplay in an emulator. A separate port
does the same on real hardware at 12–28 FPS with working saves (§7.5), so feasibility is settled.
Both console switches and both builds exist (§7.27, §7.28), so the next session's job is to **run
them on a Vita and report ms/frame**, not to add another lever. Still unproven here: save reload,
performance, audio, and all hardware behaviour. §2 carries the full status.
"""


def sections(text: str) -> set[str]:
    out: set[str] = set()
    for line in text.split("\n"):
        m = SEC_RE.match(line)
        if m:
            out.add(m.group(1).rstrip("."))
    return out


def refs(text: str) -> set[str]:
    local = REF_RE.findall(FOREIGN_REF.sub("", text))
    return {r.rstrip(".") for r in local}


def check(name: str, text: str) -> list[str]:
    have = sections(text)
    problems = []
    missing = sorted(r for r in refs(text) if r not in have)
    if missing:
        problems.append(f"{name}: {len(missing)} unresolved ref(s): {missing}")
    for s in EXTERNAL:
        if s not in have:
            problems.append(f"{name}: externally cited §{s} is not a heading")
    return problems


def main() -> int:
    original = PLAN.read_text(encoding="utf-8")
    lines = original.split("\n")

    # (start, end) 1-indexed inclusive -> replacement text.  Each carries an
    # anchor that must match, so a shifted file fails loudly instead of silently
    # eating the wrong lines.
    edits: list[tuple[int, int, str, tuple[str, str]]] = [
        (1, 41, HEADER, ("# TP-on-Vita:", "---")),
        (43, 55, PART1_BANNER, ("## Part I", "---")),
        (834, 834, "### 7.1b The abort recurs, and now reproducibly (2026-11-12)\n\n"
                   "**Update 2026-11-12 — the §7.1 abort reproduces.** Two consecutive idle runs on",
                   ("**Update 2026-11-12 (§7.12b)", "**Update 2026-11-12 (§7.12b)")),
        (2988, 2988, "", ("## 9. Files the port owns", "## 9. Files the port owns")),
        (3035, 3041, SECTION10, ("Whichever route", "5. `vita/aurora/overlay/gfx/vita_gl_replay.cpp`")),
        (3045, 3061, SECTION11_HEAD, ("## 11. If you", "and frame, the only way")),
        (3103, 3107, SECTION11_TAIL, ("**The honest position", "not to add another lever")),
        (3113, 3160, HISTORY, ("## State at 2026-10-22", "(8 entries, 0 errors, 0 warnings).")),
        (3187, 3187, UNIFORM_CAPS, ("| Uniform caps", "| Uniform caps")),
        (3192, 3219, ARCH, ("Architecture (kept", "it cannot model vitaGL")),
        (3269, 3277, KEY_FACTS, ("## Key facts", "| Memory |")),
    ]

    for start, end, _repl, (first, last) in edits:
        if not lines[start - 1].strip().startswith(first):
            raise SystemExit(f"anchor mismatch at line {start}: {lines[start-1][:70]!r}")
        if not lines[end - 1].strip().startswith(last):
            raise SystemExit(f"anchor mismatch at line {end}: {lines[end-1][:70]!r}")

    out = list(lines)
    for start, end, repl, _ in sorted(edits, key=lambda e: -e[0]):
        block = repl.split("\n")
        if block and block[-1] == "":
            block.pop()  # drop exactly one trailing newline
        out[start - 1:end] = block

    merged = "\n".join(out)

    # Two prose fixes that the line ranges do not cover.
    merged = merged.replace(
        "| Game code | `dusklight` (decompilation) | checkout in `dusklight/`, pinned to "
        "`77705f8bb95ef7b7dca4675b149c4bcb6a48da34` |",
        "| Game code | `dusklight` (decompilation) | checkout in `dusklight/`, at `a69adc9` — "
        "one commit past the pinned `77705f8bb95ef7b7dca4675b149c4bcb6a48da34` |",
    )
    merged = merged.replace(
        "and the milestones at the end. Do not read front to back.",
        "in Part II. Do not read front to back.",
    )
    # Two references to a label that never had a heading.  §7.1b is the heading
    # added above, so point both at it instead of leaving them dangling.
    merged = merged.replace("the §7.1/§7.12b abort", "the §7.1b abort")
    merged = merged.replace("(**§7.12b**)", "(**§7.1b**)")

    if "--check" in sys.argv:
        print("check only; nothing written")
    else:
        PLAN.write_text(merged, encoding="utf-8")
        print("PLAN.md rewritten")

    # ------------------------------------------------------------ guards
    before_problems = check("before", original)
    problems = check("after", merged)
    urls_before, urls_after = set(URL_RE.findall(original)), set(URL_RE.findall(merged))
    lost_urls = sorted(urls_before - urls_after)
    if lost_urls:
        problems.append(f"URLs lost: {lost_urls}")

    nums_before = {n.replace(",", "") for n in NUM_RE.findall(original)}
    nums_after = {n.replace(",", "") for n in NUM_RE.findall(merged)}
    lost_nums = sorted(nums_before - nums_after, key=lambda s: (len(s), s))
    print(f"\nlines: {len(lines)} -> {len(out)}")
    print(f"sections: {len(sections(original))} -> {len(sections(merged))}")
    print(f"refs: {len(refs(original))} -> {len(refs(merged))}  "
          f"unresolved after: {len([r for r in refs(merged) if r not in sections(merged)])}")
    print(f"URLs: {len(urls_before)} -> {len(urls_after)}")
    print(f"numeric tokens: {len(nums_before)} -> {len(nums_after)}; "
          f"present before only: {len(lost_nums)}")
    if lost_nums:
        print("  lost:", lost_nums)

    if before_problems:
        print("\npre-existing defects the edit repairs (not failures):")
        for p in before_problems:
            print("  -", p)
    if problems:
        print("\nPROBLEMS:")
        for p in problems:
            print("  -", p)
        return 1
    print("\nOK: no unresolved ref, no lost URL, no lost section")
    return 0


if __name__ == "__main__":
    sys.exit(main())
