# TP-on-Vita: the route, the record, and the milestones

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

## Part I — The record (formerly `HANDOVER.md`)

**Written:** 2026-10-29. **Updated:** 2026-11-18 (§7.27, §7.28: the console-preparation work).
**For:** a fresh session picking up this port.

This record keeps state, verified facts, traps and open work. Guesses are labelled as guesses.
Measurements carry their numbers so the next session does not repeat them.

**Section numbers are stable — do not renumber.** `README.md`, `tests/vita3k/README.md`,
`tools/compare_port_frames.py` (§7.16), `vita/aurora/patches.py` (§2) and
`tests/vita3k/scripts/write_theirs_classic_config.py` (§3d.3, §5.2, §7.4b) cite them.

---

## 1. What this project is

The Legend of Zelda: Twilight Princess (GameCube) ported to the PS Vita, packaged as a VPK.

It is **not** a from-scratch reimplementation. The stack:

| Layer | Source | Notes |
|---|---|---|
| Game code | `dusklight` (decompilation) | checkout in `dusklight/`, at `a69adc9` — one commit past the pinned `77705f8bb95ef7b7dca4675b149c4bcb6a48da34` |
| Renderer frontend | `aurora` | nested at `dusklight/extern/aurora`, pinned by dusklight to `pre-upgrade-3227d76` |
| GLES2 translation | `vitaGL` | `r1488.g2bdbe89` from VitaSDK (§7.4c) |
| Toolchain | VitaSDK `arm-vita-eabi` GCC 15.2.0, SDL3 3.4 | `VITASDK=/home/yanserm1/vitasdk` is a symlink; the tree is at `/home/yanserm1/psvita/tooling/vitasdk` |
| Vita glue | `tp-vita/` | **the only code this port owns** |

`tp-vita/` is a git repo (`Yannis100/tp-vita`, public). `build/` and `deps/` are gitignored, so a
commit does not protect the tree you build from. `dusklight/` is a separate repo and carries the port's
game-side fixes as **uncommitted changes**; they are not in the `tp-vita` remote.

### The merged-tree architecture (important)

`build/aurora_lib` is generated at configure time by `tools/build_aurora_tree.py` from three inputs:

1. `dusklight/extern/aurora/lib/**` — upstream, unmodified
2. `vita/aurora/overlay/**` — **whole-file replacements** (same relative path wins)
3. `vita/aurora/patches.py` — **exact-once string substitutions**, applied after the overlay

Consequences:

- Never edit `build/aurora_lib` **or upstream `extern/aurora/lib`** directly. Both are ineffective:
  the tree is regenerated and your edit is dropped. Only `overlay/` and `patches.py` reach the build.
- Each `patches.py` entry must match **exactly once**. A missing anchor fails the build loudly.
- Overlay files are full replacements, so an upstream change must be re-reviewed by hand. There is no merge.

---

## 2. Current status: honestly

**The game boots, reaches its main loop, renders, and on a driven run reaches real gameplay.**

- Build is clean and produces two VPKs, both checked by `tools/check_text_gap.py` (§7.28):
  `TPLG00001` instrumented, 16,679,958 B, gap **23,524 B**; `TPLG30001` timing-clean
  (`-DTPV_NO_PHASE_TIMERS`), 16,679,430 B, gap **25,120 B**.
- `mDoMch_Create()` returns 1. `main01()` stays in its `do { … } while (dusk::IsRunning)` loop.
- Frames are real: 78,360–87,870 distinct colours each (before the §7.3 fix: 1,614–3,979, i.e.
  untextured), content bbox `(271,128)–(1008,671)` on a 1280×800 canvas.
- **A driven run reaches gameplay and the user validated the picture by eye** (2026-11-09, PAL
  `GZ2P01.iso`, run `pr_`, frames 2,150–4,800): Link's lit, textured face with a dialogue box; two
  characters with the HUD; an outdoor scene with distance fog, terrain, a riverbank, foliage and a
  mounted rider. Consecutive frames differ by 34–39% of pixels, so the scene is live. Draw counts are
  215–376 per frame. This is the artefact the old §7.4 wanted a desktop reference render for.
- Zero failing allocations, zero crash markers, zero `GL error uploading` warnings on a clean run.
  `JKRExpHeap::create` succeeds repeatedly with ~21.9 MiB free in `gameHeap`.
- The guest arena is **64 MiB** (`67092240` bytes). Until 2026-11-02 the retail GameCube trim
  silently removed 24 MiB from it every run (§7.1).
- All host suites pass (§6).
- Vertex decode is measured separately from the frame at 3.95–6.45 ms/frame in Vita3K (§7.9). The
  content-addressed decode cache is correct, hits 74–76%, and is **off**: too small a share to measure here.
- A fatal path **names itself correctly**. `abort()` is intercepted link-time; every death writes
  `ux0:data/tpvita/crash.log` with the caller resolved to a symbol (§7.10, §7.11). Proven by a
  deliberate abort recording `abort_caller=0x81009bab main`, checked against `nm`.

**What this does not prove.** Vita3K is an emulator; **nothing here has run on hardware.** Audio is
disabled (`DUSK_AUDIO_DISABLED`). Save RELOAD, the pause menu and most of the game have never been
exercised. The accurate claim is "boots, renders and reaches gameplay", not "playable". A console session
is the next step, and §11 says what to do with it.

**How the picture has been checked.** Twice, both by the user by eye, both non-pixel: (1) 2026-11-05
the title screen matched a reference frame after the §3d.3 scale fix; (2) 2026-11-09 the in-game
frames above. Treat these as "the picture looks right", not "every 3D effect is proven".

---

## 3. Environment and commands

```sh
export VITASDK=/home/yanserm1/vitasdk
export PATH="$VITASDK/bin:$PATH"
```

### Build the VPK

```sh
cd /home/yanserm1/psvita/tp-vita
cmake -S . -B build            # ALWAYS, see trap 2
cmake --build build --target tpv_vita-release.vpk-vpk -j"$(nproc)"
```

**Two silent traps.**

1. **The target is `tpv_vita-release.vpk-vpk`, not `tpv_vita-release.vpk`.** The wrong name prints
   nothing, exits **0** and builds nothing. Check the VPK mtime, not the exit code
   (`cmake --build build --target help | grep vpk` lists the real name).
2. **The aurora tree is only re-synced at configure time.** After editing `overlay/**` or `patches.py`,
   a plain build reuses the previous tree. This cost a session: a restored fix was still failing
   because `build/aurora_lib/` held the reverted copy. Always run `cmake -S . -B build`, then `grep`
   the regenerated tree to confirm the change landed.

Fresh configure, only if CMake files changed:

```sh
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release -DTPV_PACKAGE=ON
```

### Run in Vita3K (headless, in podman)

```sh
VITA3K_DIR=/home/yanserm1/vita3k-linux TPV_V3K_WORK=/home/yanserm1/vita3k-work \
  ./tests/vita3k/run.sh run <interval_seconds> <num_screenshots>
```

- **The first seconds of any run produce blank frames.** `40 2` gives two black PNGs; `75 4` gives
  real ones. Do not conclude "rendering is broken" from a short run. A blank screenshot is
  `mode=1`, 263 bytes; a rendered one is `mode=RGB`, tens of KB.
- Screenshots land in `$TPV_V3K_WORK/out/shot_N.png`, log in `$TPV_V3K_WORK/out/vita3k.log`, guest
  trace in `…/ux0/data/tpvita/dvd_trace.txt`.
- **Delete `dvd_trace.txt` before each run**, or old and new lines are indistinguishable.
- The harness prefers the dev VPK when present; `TPV_VPK=` overrides.

### Analyse screenshots without vision

Decode them numerically:

```sh
python3 -c "
from PIL import Image
import numpy as np, glob
for f in sorted(glob.glob('/home/yanserm1/vita3k-work/out/shot_*.png')):
    im = Image.open(f); a = np.array(im.convert('RGB'))
    cols = len(np.unique(a.reshape(-1,3), axis=0))
    nz = np.argwhere(a.any(axis=2))
    bbox = None if nz.size==0 else (int(nz[:,1].min()), int(nz[:,0].min()), int(nz[:,1].max()), int(nz[:,0].max()))
    print(f.split('/')[-1], im.size, 'mode='+im.mode, 'colours=%d'%cols, 'bbox=%s'%(bbox,), 'mean=%.1f'%a.mean())
"
```

PIL 12.2.0 and numpy 2.4.6 are available. Healthy output is `mode=RGB`, thousands of colours,
`bbox=(271, 128, 1008, 671)`.

That bbox is derived, not arbitrary: the EFB is 608×448 scaled by 1.2143 to 738×544, placed at
`glViewport((960-738)/2, 0, 738, 544)` = `(111, 0)`, and the Vita surface sits 1:1 inside the
1280×800 window at `(160, 128)`. Hence `160+111=271`, `128+0=128`, `271+738-1=1008`,
`128+544-1=671`. **Pixel-exact and measured.** A future run that disagrees means `present()` changed.

---

### 3b. Build variants: what ships vs what you debug with (2026-11-03)

```
tools/build.sh release   -> build/tpv_vita-release.vpk      -O3, NDEBUG,   title TPLG00001
tools/build.sh dev       -> build-dev/tpv_vita-dev.vpk      -O1, asserts,  title TPLG10001
tools/build.sh debug     -> build-debug/tpv_vita-debug.vpk  -O0, asserts,  title TPLG20001
```

Use `dev` to reproduce a failure, not `-O0`: this runs in a slow emulator, and an unoptimised build
can drop below the frame rate where an intermittent bug appears. `-O1` keeps frame pointers.

**The invariant: struct layout must not differ.** CMake's Debug flags inject `-DDEBUG`, and dusklight
adds members under `#if DEBUG` (`d_meter_HIO.h`, `f_ap_game.h`, `d_map.h`, …), which changes
`sizeof()` of game objects. A dev build would then be a *different program* from the one that ships.
`-DDEBUG`/`-D_DEBUG` are stripped in every variant and `DEBUG` is pinned to `0`, verified by
preprocessing `dusk_pch.hpp`: `debug_is_on = 0`. `PARTIAL_DEBUG=1` is the safe half and is on everywhere.

**Three traps found while wiring this, all silent.**

1. **The toolchain owns the build-type flags.** `vita.toolchain.cmake` sets
   `CMAKE_CXX_FLAGS_DEBUG="-O0 -g -DDEBUG -D_DEBUG"`, and build-type flags are appended *after*
   `add_compile_options`, so a variant flag added there loses. That is also where `-DDEBUG` came from.
2. **A custom build type drops every flag.** CMake reads `CMAKE_CXX_FLAGS_<UPPERCASE TYPE>`, so
   `CMAKE_BUILD_TYPE=Dev` reads an empty `CMAKE_CXX_FLAGS_DEV`: the cache held the right value while
   the compile line had no `-O` at all.
3. **`add_compile_options` does not split on spaces.** `"-O1 -fno-omit-frame-pointer"` arrives as one
   argument → `cc1plus: error: argument to '-O' should be a non-negative integer`. Use `separate_arguments`.

Resolution: build-type flags are cleared to empty and one `add_compile_options` list is the only
authority. One place to read, no ordering question.

**Smaller choices worth keeping.** Distinct title IDs and VPK names, so installing the dev build does
not overwrite release and a frame count stays attributable (`00001`/`10001`/`20001`; the ID must be
4 uppercase letters + 5 digits and `check_vpk.py` enforces it). `boot.log` states its own variant.

### 3c. The intermittent death is a borealis FATAL — proven, not inferred (2026-11-03)

The dev build reproduced the crash on its first run and the §7.11 recorder named it:

```
=== abort() from abort() ===
abort_caller=0x81a8fbbb  borealis::log::detail::write_fatal(std::basic_string_view<char, ...>, ...)
```

So the earlier guesses (`PPCHalt`, `OSSwitchFiber`, config double-registration) were wrong for this
crash: it is a `LogLevel::Fatal` raised through borealis. The **message** was still missing, which is
why `dusklight/src/dusk/logging.cpp` installs `Options::onFatal`: it writes to stderr and to
`ux0:data/tpvita/fatal.txt`. The hook is necessary because borealis, when its logger is not yet
initialised, pushes a fatal onto `state.bootstrap`, and that queue is replayed **only inside `init()`** —
a fatal after init begins is otherwise written nowhere. `onFatal` runs in both branches, before `abort()`.

**14 consecutive release runs then produced no fatal at all** (8 × 60 s, 3 × 150 s, 3 × 240 s reaching
frame 7,200–7,500), with no `crash.log`, no `fatal.txt` and no guest exception. That retires the old
"roughly 1 run in 7" figure, which was measured on an older tree. Either an intervening change fixed
it (§7.1's arena fix is the plausible candidate) or the rate is low enough that 14 runs prove nothing.
**Both readings fit the data; neither is proven.**

### 3d. The route to gameplay: what was blocking, and what it took

Idle runs never play the game. Their twilight-sky frames are the **title/attract loop**, so new scene data
is never loaded and the data-dependent fatal sites cannot fire: `gx.cpp:161` calls `comp_cnt_count()`,
which `fatal()`s on an unsupported `GXAttr`/`GXCompCnt` pair, reached per display list from `dl.cpp:62` and
`command_processor.cpp:366`. New geometry with new vertex attribute formats is what moving through the game
produces, and 7,500 idle frames on one screen cannot produce it — so "14 clean runs" is weaker evidence
than it looks.

Driving the game needs input. `tests/vita3k/in_container_script.sh` replays a fixed action script
(`run.sh script <file> [prefix]`), and its honest limit is that the **key sequence is fixed, the timing is
not** — presses are wall-clock, so a press can land on a different frame each run. That is a reproducible
sequence, not a reproducible run. Frame-counted injection wants a hook inside the app (§3d.5).

Input did reach the game: a tap moved "No Memory Card found in Slot A" to "Continue without saving?" with a
cursor, so SDL3 → `aurora::input` → `PADRead` worked. But every route returned to the same check — a
**self-perpetuating loop** where `mDoMemCd_Ctrl_c::getStatus` returned `CARD_STATE_NO_CARD_e`,
`MemCardStatCheck` showed `ERRMSG_WAIT_KEY` then `NO_SAVE_SEL_DISP`, and answering it re-ran the check. The
"Checking Memory Card in Slot A…" header is permanent chrome on that screen, not a status. Creating
`ux0:data/tpvita/EUR/Card A` by hand changed nothing — same shots, same md5, directory still empty — so the
card path was not the cause.

**What it took, in order, and where each defect is recorded.** These four are the whole route from "boots to
the attract loop" to "renders gameplay"; the sections below are the diagnoses, and this table is the result.

| # | Blocker | Root cause | Fixed in |
|---|---|---|---|
| 1 | card channel reported `NOCARD` forever | a dangling path, not card logic | §3d.1 |
| 2 | card directory could never be created | `SDL_CreateDirectory` is a bare `mkdir` on Vita | §3d.1 |
| 3 | title screen cropped — logo filled the frame, "PRESS START" missing | the 75 % EFB scale was applied to nothing | §3d.3 |
| 4 | input could not be scripted reproducibly | wall-clock presses; needs a frame-counted hook | §3d.5 |

### 3d.1 The cause was a dangling path, not card logic (2026-11-05)

**Defect 1.** `AuroraConfig`'s path strings are borrowed pointers that upstream copies with `strdup()`; the
Vita backend (`vita/aurora/backend.cpp`) stored them raw. Dusklight builds them from `std::string` temporaries
inside a block of `game_main()`, the block ends, and the buffers are freed and reused. `g_config.userPath` was
read later by `CARDInit()` and had become the **disc image path**, so the card folder resolved to
`ux0:data/tpvita/GZ2P01.iso/EUR/Card A`. Creating a directory under a regular file fails with ENOENT,
`CardGciFolder::open()` left `m_error = NOCARD`, `CARDCheck()` reported `NOCARD`, and `MemCardStatCheck`
looped forever — from a place nowhere near the card code. The emulator log is the evidence: before the fix
`Missing file at .../tpvita/GZ2P01.iso/EUR/Card A`, after it `.../TwilitRealm/Dusklight/EUR/Card A`.

`copy_string()` in `vita/aurora/backend.cpp` now takes owned copies into static storage, refuses a path over
512 bytes rather than truncating it into a *different* directory, and logs the resolved paths on every boot:

```
paths: user 'ux0:/data/TwilitRealm/Dusklight/', cache '...', resources 'app0:/', app 'Dusklight'
```

**Defect 2, independent of the first.** Even with the path fixed the card directory was never created:
`_sceIoMkdir` on `.../Dusklight/EUR/Card A` returned `0x80010002` (ENOENT) because the parent `EUR` did not
exist. `aurora::io::create_directories()` calls `SDL_CreateDirectory()`, *documented* as creating missing
parents — but that is per-platform. The shipped library settles it: `SDL_SYS_CreateDirectory` in
`SDL_sysfsops.c.obj` is a bare `mkdir` (compare `SDL_SYS_GetPrefPath`, which does walk and create each
component). On Vita the header's promise is not kept.

`create_directories()` now builds the path component by component and **skips a component ending in `:`** —
`SDL_CreateDirectory("ux0:")` fails and cannot even be stat'd (`Failed to translate path: ux0:`), turning the
whole call into a failure on its first iteration. The skip is required, not an optimisation.

**Verified in Vita3K.** With `…/Dusklight/EUR` deleted first, a completed run leaves
`TwilitRealm/Dusklight/EUR/Card A` created by the game, so `CARDInit` formats the GCI folder and the card
channel comes up: the first live memory card this port had.

**The lesson, which extends §8's rule.** The first attempt edited `extern/aurora/lib/io.cpp` directly —
upstream source. It compiled, produced a VPK and changed nothing; two emulator runs concluded "the fix did
not work". Editing *upstream* `extern/aurora/lib` is as ineffective as editing `build/aurora_lib`.

### 3d.2 The memory-card prompt no longer blocks play, and saves are written (2026-11-05)

`shot_5` of the scripted run showed an in-game scene while the card channel still reported `NOCARD`, so
"cannot be played past file select" was a consequence of the §3d.3 scale bug (which drew the dialog
off-screen), not of the card state.

**One correction worth keeping.** That shot was once described here as "a lit stone bridge over a dark
cavern" — a reading of a picture nobody compared to anything. What is defensible is narrower: the prompt was
answered, a GCI was written, and the game advanced **into the save-creation sequence**, where it stayed on
the name grid for eleven screenshots. Only the pixels count.

**Saves work, write path.** A frame-counted run answered "Yes" to "Would you like to create a save file … in
Slot A?" and the game wrote a real GCI:

```
TwilitRealm/Dusklight/EUR/Card A/01-GZ2P-gczelda2.gci   32,832 bytes
header: 47 5a 32 50 30 31 00 05 "gczelda2"      (GZ2P01, 5 blocks, filename field)
10,497 non-zero bytes — real data, not a zero-filled stub
```

The run continued into the new-game intro ("Enter horse name" → "Epona", "Enter name" → "Link"). **Save
RELOAD is untested**, and §3d.7 explains why the second run's "began a new game" result carried no
information: the GCI it loaded had an **empty** `mPlayerName` by design, and an unnamed slot is what the file
select draws as "New Quest Log". Reload stays untested until a save written after both name screens is loaded.

### 3d.3 Why the title screen was cut, and the rects to measure next time (2026-11-05)

**Defect 3.** The logo filled the frame and "PRESS START" plus the copyright line were missing. That is a
**render-scale bug**, not a scene bug. `ensure_efb()` allocated the EFB at 75 % (608×448 → 456×336), but
`main_target_size()` returned the **logical** size and `get_render_target_size()` returned
`main_target_size()` for the main target, so `gx::map_logical_viewport()` computed `target / logical` =
`608/608` = **1.0**. The 75 % was applied to nothing, so every full-screen 608×448 viewport was issued
against a 456×336 FBO: the picture was magnified by 1/0.75 and cropped.

Measured before the fix:

```
EFB target: logical 608x448 -> 456x336 (75%), present 960x544
rect on 456x336: viewport (0.0,0.0) 608.0x448.0  scissor (0,0) 608x448
```

`efb_target_size()` (in `vita_frame.hpp`, defined in `vita_gl_replay.cpp`) now returns the scaled size;
`get_render_target_size()` reports it for the main target; `ensure_efb()` allocates from the same function so
the two cannot drift. After:

```
rect on 456x336: viewport (0.0,0.0) 456.0x336.0  scissor (0,0) 456x336
```

**Keep the instrumentation.** `apply_viewport()` logs each distinct (target size, viewport, scissor) once per
process and `ensure_efb()` logs the logical → EFB conversion. Two log lines settled in minutes what prose had
guessed wrong.

### 3d.4 What the 2026-11-05 changes were tested against, and what was not

| Suite | Result at the time |
|---|---|
| `crash` | PASS (7 checks; now 19) |
| `texture` | 3,780 checks, 0 failures (the one MISMATCH printed is the deliberate negative control) |
| `disc` | `test_probe` 14/0, `test_diag` 10,686/0 |
| `vertex` | **71,063 checks, 0 failures** |
| `e2e` | **0 scenes failed** (87 scenes then, 91 now) |

Two suites had been **broken**, and both breaks removed tests silently — the failure mode that matters more
than either fix:

- `vertex` could not link: `undefined reference to aurora::log_internal`, then `aurora::g_config`. The decoder
  reports through `aurora::Module`, which needs `logging.cpp` plus a `g_config` definition. Fixed by adding
  `logging.cpp` and `tests/host/vertex/stubs.cpp` to `run.sh`.
- `e2e` could not compile: `SDL3/SDL_events.h: No such file or directory`. The header **was** present, in
  `$VITASDK/arm-vita-eabi/include/SDL3`; the header-symlink lists in `tests/host/build.sh` and
  `tests/host/e2e/run.sh` named only `GLES2 KHR EGL fmt`. The merged tree reaches it through
  `aurora/event.h`. Adding `SDL3` to both lists fixed it. "This machine has no SDL3" was wrong.

**`e2e` had in fact been red since the 75 % scale was introduced (§7.7).** Measured: with the four
viewport/scale files stashed, **84 of 87 scenes failed**; with them applied, 30; after the scale fix, **0**.
Nothing was run in between, so the suite that exists to catch this class of error was not consulted when the
error was added.

The remaining 30 were one cause: the suite asserts exact pixels (a 1-px line, an 8-px point, a scissor edge, a
TEV colour), and at 75 % those are filtered — a full-intensity line came back `(15,210,15)` instead of
`(0,255,0)`. Rendering the **host** suite at 100 % removes the mismatch at its source instead of loosening
tolerances, which would hide real regressions. `kEfbScalePercent` is `75` on `__vita__` and `100` elsewhere;
the device still logs `logical 608x448 -> 456x336 (75%)` with viewport `456.0x336.0`, so the scaled path is
what hardware runs and the unscaled one is its reference.

Not verified on any target: a save written and reloaded, audio, performance, anything on hardware.

### 3d.5 Frame-counted input: `vita/src/input_script.cpp` (2026-11-05)

The injector counts **frames** instead of seconds. It is one new file plus three lines of wiring and needed
**no change to dusklight**:

| Piece | Where |
|---|---|
| script parser and pad push | `vita/src/input_script.cpp` |
| hooked once per frame, before the game reads the pad | `vita/aurora/backend.cpp` `aurora_update()` |
| loaded at boot, logged loudly | `vita/src/main.cpp` |
| image content | `TPV_VITA_SOURCES` in `CMakeLists.txt` |

The hook point matters: `aurora_update()` runs once per loop iteration and **before** the game's
`JUTGamePad::read()` → `PADRead()`, so a push there is what the game sees on that frame. Nothing in the game
was touched, which keeps this mergeable with upstream.

Format (`ux0:data/tpvita/input_script.txt`; absent = off, zero cost):

```
# comment
<frames> <name>[,<name>...]     hold for N frames
<frames> .                      hold nothing for N frames
```

* **Buttons** (`PADStatus::button`): `A B X Y START LEFT RIGHT UP DOWN L R Z`
* **Stick** (`PADStatus::stickX/stickY`): `STICKLEFT STICKRIGHT STICKUP STICKDOWN`

`LEFT` and `STICKLEFT` are **not** the same input, and this is the whole lesson: Dusklight's menus read
the stick, not the D-pad, through `STControl::checkLeftTrigger()`, which needs a nonzero `stickValue`
and derives direction from `stickAngle`. A script that pressed `LEFT` set `PAD_BUTTON_LEFT`; nothing on
that screen reads that bit, so the cursor never moved, `A` confirmed "No" again, and the game looped.
Reproduced twice before the cause was found.

**Full deflection, and why a smaller push is a trap.** `PADClamp`'s `ClampStick` subtracts a dead zone of 15
and rescales by `72/(127-15)`, so a raw 100 becomes 54. `CStick::update` divides by 54, so 54 → 1.0, just
over the 0.9 threshold `dFile_select.cpp` uses. A raw 90 becomes 45 → 0.83, and the cursor never moves while
the log looks perfect. Under `EClampCircle` the divisor is 56/38. Full deflection (127) saturates to 1.0
under every clamp, so it is the only value worth using.

**Three defects the first version had**, each found by measurement: trailing `#` comments were not stripped,
so `60 .   # settle` rejected the WHOLE script; newlib's `vsnprintf` has no `%zu`, so the summary printed a
literal `zu` and shifted every later value; and there was no stick output at all.

**The one honest limit.** Frame numbers are exact; the SCREEN at a frame is not. The card prompt is a
~28-state machine (`MemCardCheckMain`) with variable-length animations, so a single precisely-timed press is
the wrong shape. The scripts use a **sweep** alternating a cursor move with `A`, so every branch either
advances or re-enters the sweep.

**Output** goes to `ux0:data/tpvita/input_script.log` *and* stderr, because Vita3K does not forward guest
stderr into `vita3k.log` (measured) and on hardware there is no log at all:

```
[input script] frame 1050 -> buttons 0x0000 stick -127,0 for 30 frames (30 STICKLEFT)
```

Use the `waits_*.txt` harness scripts, not the key-pressing ones: with the injector active a host key press
is noise that changes the result.

**Proved here (Vita3K only):** the title screen renders uncropped; `START` advances it; the card prompt is
answerable; "Yes" writes a real 32,832-byte GCI; the game reaches the naming screens and gameplay (§3d.6).
**Not proved:** save reload, audio, performance, hardware.

### 3d.6 The name screen exits correctly, and the picture reaches real gameplay (2026-11-09)

**Headline: the port renders actual Twilight Princess gameplay.** Run `pr_`, frames 2,150–4,800 of a PAL
disc, 16 valid screenshots: Link's face lit and textured with a dialogue box (`pr_13`), Link and another
character with the HUD (`pr_15`), and an outdoor scene with distance fog, terrain, a riverbank, foliage,
a rock outcrop and a mounted rider (`pr_16`). Frames change 34–39% pixel-wise, so it is live. Draw
counts 215–376/frame. **The user validated this by eye**; it replaces the de-scoped desktop reference render.

The screen is `dName_c` with a nine-entry `mSelProc` state machine (`include/d/d_name.h`):
`0=MOJI_SELECT 1..3=MOJI_SEL_ANM{,2,3} 4=MENU_SELECT 5..7=MENU_SEL_ANM{,2,3} 8=WAIT`, and a four-entry
menu `0=HIRA 1=KATA 2=EIGO 3=END`.

A `[name-proc]` probe in `dName_c::_move()` (one line per distinct `(proc, menu, row, col)`) plus a
`[name-press]` probe gave, on a clean run: cursor walking 12→11→…→0 wrapping in `proc=0 menu=0`; START
delivered there; `proc=2 menu=2` (MOJI_SEL_ANM2, `mSelMenu` set to EIGO); `proc=4 menu=2` (MENU_SELECT,
cursor on EIGO "ABC"); A delivered at `proc=8 menu=2` (PROC_WAIT).

**`proc=8` after A is the proof of success.** A in `MenuSelect()` calls `menuAbtnSelect()`, which on a PAL
disc jumps to `pal_eigo:`, calls `nameCheck()`, and on a non-empty name sets `mSelProc = PROC_WAIT` and
`mIsInputEnd = 2`; `dFile_select_c::nameInput()` then calls `dComIfGs_setPlayerName()`. A second identical
screen handles the horse name (`nameInput2()`).

On this PAL disc `EIGO_OR_END` resolves to `MENU_EIGO` (2), **not** `MENU_END` (3), because
`DUSK_IF_ELSE((isRegionPal() ? MENU_EIGO : MENU_END), MENU_END)`, so the menu shows `ABC` already selected
and A confirms there. The highlighted `ABC` was correct, not a bug.

**The exit, read from the source:**

| Input | State | Effect | Where |
|---|---|---|---|
| `A` | `PROC_MOJI_SELECT` | **types** the highlighted letter | `d_name.cpp:1211` → `menuAbtnSelect()` |
| `START` | `PROC_MOJI_SELECT` | moves the **menu cursor** (ABC/abc/END) to END | `d_name.cpp:395` |
| `A` | `PROC_MENU_SELECT` + END | `nameCheck()` + `menuAbtnSelect()` → `mIsInputEnd = 2`, screen ends | `d_name.cpp:1211` |

So the exit is a **two-press pair, START then A**; neither alone leaves. There are **two** name screens
(`d_file_select.cpp:1747` player, `:1845` horse), so the pair repeats. A repeating `A` cadence is a
repeating typist: it typed five stray characters into a full field, producing the frozen `LinkJF` screen.

**Two wrong diagnoses, one rule each.** (1) *"A types letters, so the screen is a dead end"* — A does type
in `PROC_MOJI_SELECT`, but the screen also moves on; the `LinkJF` text was typed by the sweep, not evidence
of a trap. (2) *"START then A is ignored, stuck at `proc=4`"* — A **was** delivered and did exit; the frames
looked identical because of **sampling time, not game state**, with three "frozen" shots taken at 6–9
minutes and the exit at frame ~2,150–2,430. Two screenshots seconds apart showing identical pixels are
evidence about *when they were taken*. A state probe settled it — and the 16 screenshots named `g_naming_1 …
o_gameplay_3` were **hopes**, differing by 0.09–0.28 % across eleven of them.

**The PLAY-scene phase chain.** `d_s_play.cpp:1660` logs one line per distinct `(phase index, returned cPhs
state)` pair from `dScnPly_Create`, reading `field_0x1c4.id` **before** the handler runs, so a phase that is
never entered cannot be confused with one that succeeds:

```
index=0 -> state=0   INIT/retry   phase_00  (resetGame)
index=2 -> state=0   INIT/retry   phase_1_0 (syncStageRes "Stg_00")
index=5 -> state=0   INIT/retry   phase_2   (object res)
index=6 -> state=0   INIT/retry   phase_3
index=6 -> state=4   COMPLEATE    phase_3 finished
```

Every retry resolved; nothing sat in `cPhs_INIT_e`. Keep the probe: ~15 lines, one line per `(phase, state)`
pair, and the only thing that answers "which create phase is the play scene in" without a debugger.

**Not established.** One earlier run collapsed — draws `443 -> 1` at window 1920, `sResolveSeen` frozen at
19,870, wall time pinned to 33.33 ms/frame (the §7.8 trap-3 signature) — and this document once called that
the play scene never starting. **It has not reproduced** and no change was made to fix it. Do not write "the
stall is fixed". Two things it did establish, both still true: it was **not a crash** (the loop ran to frame
8,990 at 30 Hz, `boot.log` complete, injector finished cleanly), and **`ret=4` is success** —
`cPhs_COMPLEATE_e`, which `cDyl_LinkASync` returns unconditionally on `TARGET_PC`, so that `[DIAG]` line is
noise on this build.

### 3d.7 Cross-build save test: the fixture is a valid, EMPTY save (2026-11-11)

The test being set up was "drive capitanbarbacoa's Vita build to the save our port wrote". Its premise was
wrong, and reading the bytes is what showed it. Recorded so the next session does not run the same
experiment expecting a player name on the file select.

**The card mounts, and the slot label is not a failure signal.** The guest log contains `[INFO |
aurora::card] Loaded GC Card Image: ux0:/data/TwilitRealm/Dusklight/EUR/Card A`, the emulator log shows the
guest opening `ux0:/data/TwilitRealm/Dusklight/EUR/Card A/01-GZ2P-gczelda2.gci` twice, and no
`MemoryCardA.EUR.raw` was created — the card-type fix worked. All three slots then read `New Quest Log`,
which was first taken to mean the save was not found. It means the opposite, and the source says so —
[`dFile_info_c::setSaveData()`](../dusklight/src/d/d_file_sel_info.cpp:121):

| condition | label | return |
|---|---|---|
| checksum invalid | `This Quest Log is Corrupted` | `-1` |
| checksum valid, `mPlayerName[0] == 0` | `New Quest Log` | `1` |
| checksum valid, name set | the player's name | `0` |

So `New Quest Log` proves the checksums passed **and** the name field is empty — which is what the game
writes at that point: [`initdata_to_card()`](../dusklight/src/d/d_save.cpp:1918) calls `save.init()` and
then, explicitly and by design, `setPlayerName("")` and `setHorseName("")`. The GCI came from a run that
answered "Yes" to creating the save file and never completed a name entry, so an unnamed slot is the
correct content. The file is structurally valid — `tools/gci.py` reports `exit=0`:

   ```
   header: GZ2P-01 name='gczelda2' blocks=4
   size:   32832 bytes, expected 32832 (ok)
   status: banner=1 anim=4 iconFormat=0155 iconSpeed=0155 iconAddr=0x0 commentAddr=0x2400
   primary @0x4000: dataVersion le=6 be=100663296 (ok)
     sector checksum: ok (big-word/little-store)
     slot 1/2/3: checksum valid  name='' horse='' time=0 stage='F_SP108'  displays='New Quest Log'
   ```

The `backup` sector at `0x6000` prints the identical six lines and is present. `dataVersion be=100663296` is
those four bytes read the other way (`0x06000000`) and is not a defect: `mDoMemCdRWm_Restore()` copies the
int without swapping. `banner=1`/`anim=4` are `CARD_STAT_BANNER_C8`/`CARD_STAT_ANIM_BOUNCE`, and
`iconFormat=iconSpeed=0x0155` is five C8 icons then three `NONE`/`END`, exactly what
[`mDoMemCdRWm_CheckCardStat()`](../dusklight/src/m_Do/m_Do_MemCardRWmng.cpp:436) requires — so `Restore()`
is not rejecting anything.

**Two endianness facts, both measured, both easy to get wrong.**

- `mDoMemCdRWm_CalcCheckSum()` declares `u16 high, low`, so each accumulator wraps at 65536 before the
  `high << 16 | low` pack. Widening to `u32` changes the result and reports a valid file as broken.
- `BE(u16)` is a no-op byte type on a little-endian host ([`endian.h:352`](../dusklight/include/helpers/endian.h:352)),
  so the sector checksum reads **big-endian words** but stores the `u32` result in **host byte order**.
  The file matches `big-word/little-store` and nothing else; conflating the two axes produced two false
  "MISMATCH" reports before they were separated.

**What this changes about §3d.2's open question.** §3d.2 calls save RELOAD untested, saying a second run
"began a *new* game rather than continuing". Loading this GCI cannot demonstrate a reload: the slot it
produces is indistinguishable from an empty one, because it *is* an empty save. A reload test needs a save
with a non-empty `mPlayerName` — one written after both name screens complete. Until then "save reload"
stays untested, and a file-select screenshot showing `New Quest Log` is not evidence either way. **The
fixture to build next:** finish the player- and horse-name screens, copy the GCI out, and check it with
`tools/gci.py`; a slot reporting `name='Link'` is the precondition for the cross-build test to mean anything.

---

## 4. What was done in the first sessions

### 4.1 Aurora upgrade attempt, abandoned and fully reverted

The attempt re-vendored aurora to `505b5eb`. It exposed a hard blocker.

**The blocker:** aurora `505b5eb` **removes 22 public PAD functions** from `include/dolphin/pad.h` for a
new `aurora::input` binding. Dusklight uses the old API in 8 files across 63 usage lines
(`ui/controller_config.{cpp,hpp}`, `ui/input.cpp`, `menu_pointer.cpp`, `ui/overlay.cpp`,
`ui/string_button.cpp`, `ui/command_console.cpp`, `m_Do_main.cpp`, `d/d_drawlist.cpp`).

**The trap:** it is tempting to conclude "dusklight is behind, nothing to pull". Wrong.
`git ls-tree HEAD extern/aurora` in dusklight returns `3227d76…` — **dusklight pins `3227d76`
explicitly**, so upstream did not move on without it. **No upstream branch migrates.** Do not re-open
this without first checking whether dusklight itself has migrated.

**Also:** upstream aurora rewrote its history, so `3227d76` is an orphaned snapshot. A raw `git diff`
across that boundary conflates the whole divergence and is misleading.

### 4.2 The revert, proven rather than assumed

Done by reconstruction and **byte comparison**, since the merged tree has no history: checkout
`pre-upgrade-3227d76`; extract the pre-upgrade merged tree from
`.snapshot-pre-aurora-upgrade-20261029/aurora_lib-merged.tar.gz`; diff against upstream (13 modified
files, 12 overlay-only); rewrite `patches.py` from those diffs; drop the `505b5eb`-only `readback/`
subsystem; restore `gx/texture.cpp`, `cmake/aurora.cmake`, `cmake/aurora_gx.cmake` and
`vita/aurora/backend.cpp`; assemble; compare.

**Result: PASS — `patches.py` + overlay reproduce the known-good tree byte-for-byte** (178 files), after
three cosmetic mismatches (a dropped `m_cv.notify_all()`, `std::lock_guard lk{m_mutex}` vs `lk(m_mutex)`,
one lost indentation level). **Reuse this technique** for any patch-set change: rebuild, extract the
known-good snapshot, `diff -rq`.

### 4.3 Cherry-pick audit of the 7 aurora commits

All seven: **Skip.** `8e356df` (`GXPeekZ`) already exists at `3227d76`; `afd4bb8`
(`GDLoadTexObj`/`GDLoadTlut`) is called by nothing we compile; `f8347d9` (FIFO processing-mode) is
achieved by our one-line `patches.py` substitution; `12943d1` is WebGPU-only; and `d0ace68` (the PAD API
removal) is the breaking change of §4.1, which `7c8c611` and `505b5eb` depend on.

| Commit | What it is | Verdict |
|---|---|---|
| `8e356df` | `GXPeekZ` | already exists at `3227d76` in `GXCpu2Efb.cpp` |
| `afd4bb8` | `GDLoadTexObj` / `GDLoadTlut` | nothing we compile calls them; the game uses `J3DGDLoadTlut` |
| `f8347d9` | FIFO processing-mode ergonomics | our 1-line `patches.py` substitution (`ProcessingMode::Thread` → `Drain`) already achieves it |
| `12943d1` | WebGPU-only | irrelevant to a GLES2 backend |
| `d0ace68` | the PAD API removal | the breaking change (§4.1) |
| `7c8c611`, `505b5eb` | depend on `d0ace68` | cannot be taken without it |

### 4.4 Bring-up: heap bugs found and fixed

**Bug 1 — root heap short by 480 bytes, causing `SIGABRT`.** The guest died just before
`dvdHeap created`. Symbolising the fault PC gave `_kill_r` with **r2 = 6** (SIGABRT), which proves
`abort()`, not a null dereference — **do this check first**. Tracing into `JKRExpHeap::do_alloc` showed
the `TARGET_PC` error path runs `CRASH(...)` → `OSPanic` → `Log.fatal` (`[[noreturn]]`), so **a failed
allocation is fatal, not recoverable**. Instrumented: `do_alloc: size=0x10000 align=16 heap=Root
free=0xFE20` — 65536 requested, 65056 free.

Root cause: `arenaSize` is created as a **child** of the root heap, so it cannot take the whole arena,
and the root heap must still cover the dvdHeap plus `JKRExpHeap`/`CMemBlock` overhead. Fix in
`m_Do_machine.cpp`, rounded generously because `sizeof(JKRExpHeap)` varies with compiler and the
failure mode is a hard abort:

```cpp
constexpr u32 VitaRootReserve = 0x30000;   // 192 KiB
u32 reserved = archiveHeapSize + j2dHeapSize + gameHeapSize + commandHeapSize +
               dbPrintHeapSize + VitaRootReserve;
```

**Bug 2 — game heap exhausted at 17 MiB.** With bug 1 fixed `mDoMch_Create()` returned 1 for the first
time, then hit `do_alloc: size=0x9AF30 heap=gameHeap free=0x0`. Measured: 57 allocations totalling
167 MiB, largest `0x108DD20` (16.55 MiB), while the System/zelda pool held ~8 MiB idle.

```cpp
archiveHeapSize = 0x8E0000;  // 8.875 MiB — the un-doubled GameCube value
j2dHeapSize     = 0x7D000;   // 500 KiB — the un-doubled GameCube value
gameHeapSize    = 0x1700000; // 23 MiB, taking 6 MiB from the idle System/zelda pool
```

The desktop build multiplies by 20 (~85 MiB), which cannot exist in a ≈40 MiB arena, and this is a
32-bit build like the GameCube, so "×2 for 64-bit pointers" does not apply. Result: 0 failing
allocations, main loop reached, frames rendered.

**Bug 3 — `JKRExpHeap::create` computed `dataPtr` before checking the allocation.** `dataPtr` was
computed from `memory` before `if (!memory) return NULL;` — undefined behaviour on failure, which GCC
can fold. Reordered, with a `// NOTE:` explaining why the order matters.

### 4.5 Trace instrumentation: what is kept and what was deleted

A `fopen`/`fprintf`/`fclose`-per-call trace exists because a guest abort discards buffered stdio.

**Kept** (one-shot boot staging, cheap): `mch_trace` (`m_Do_machine.cpp`, 40 sites), `m01`
(`m_Do_main.cpp`, 6), `jfw_trace` (`JFWSystem.cpp`, 20), `aram_trace` (`JKRAram.cpp`, 8), `exp_trace`
(`JKRExpHeap.cpp`, 5 — failure path plus `create` entry/exit).

**Deleted** (recurring or stale): the per-frame `loop frame N` counter, the per-frame `present()` trace,
and all four `tpv_dvd_trace` patches in `patches.py`.

---

## 5. Verified facts worth not re-deriving

### 5.1 EFB resolution is 608×448 and that is correct

`m_Do_graphic.h` defines `FB_WIDTH_BASE 608`, `FB_HEIGHT_BASE 448`, and the 640×456 widescreen variant
is `WIDESCREEN_SUPPORT && !TARGET_PC`. A `TARGET_PC`/Vita build therefore correctly gets 608×448, and
`dusk/defaultWindowWidth/Height` are 608/448. **Not a Vita-specific deviation; do not "fix" it.**

### 5.2 Present geometry is correct

`present()` in `vita_gl_replay.cpp` aspect-fits, then centres with `glViewport`. With a 960×544 surface
and a 608×448 EFB this yields `738×544 at (111, 0)`, and the measured bbox `x271..1008 y128..671` matches
**exactly**. Pillarboxing is symmetrical (111 px each side). The large black area is expected: 738×544
within 1280×800 is 39.2% predicted vs 39.26% measured.

### 5.3 `check_vpk.py` passes

```
info: ATTRIBUTE2=0xC (+109 MiB main memory)
info: TITLE_ID=TPLG00001 APP_VER=01.00 TITLE='Twilight Princess' CATEGORY='gd'
8 entries; 0 error(s), 0 warning(s)
```

The script ships with the `vita-port` skill, at `~/.roo/skills/vita-port/scripts/check_vpk.py`
(also mirrored under `~/.claude`). `README.md` uses the `~/.roo` path.

### 5.4 `present_target` and `OSStopwatch` are unused

Neither is referenced by anything compiled from the merged tree. Do not add them to a source list to
"fix" a link error.

### 5.5 `JFWSystem::init()` exception wrapper is diagnostic only

`m_Do_machine.cpp` wraps it in `try`/`catch` that records `what()` and the `std::system_error` code, then
**re-throws**. It earns its place: the original abort was an uncaught `std::system_error` from a context
no handler could catch, and the wrapper named the failing call.

---

## 6. Host test suites — all green

Each suite has its own `run.sh`; run them from `tp-vita/` with `VITASDK` set.

| Suite | Command | Result |
|---|---|---|
| vertex | `./tests/host/vertex/run.sh` | 71,063 checks, **0 failures**; 4,000 random formats vs reference |
| shader | `./tests/host/shader/run.sh` | 2,000/2,000 configs linked on Mesa, **0 failed**; segment-table, u32-lane, light-slot and matrix-bank violations all 0 |
| texture | `./tests/host/texture/run.sh` | 3,780 checks, **0 failures** (negative control still detected) |
| disc | `./tests/host/disc/run.sh` | 14 + 10,686 checks, **0 failures** |
| crash | `./tests/host/crash/run.sh` | 19 assertions against the real generated table |
| printf | `./tests/host/check_printf_formats.sh` | clean — no `%z`/`%j`/`%t`/`%hh` in **code** under `vita/` (comments excluded; see §6.1) |
| e2e | `./tests/host/e2e/run.sh` | **91 scenes, 14,266 pixel checks, 0 failed**; `TPV_E2E_ASAN=1` for AddressSanitizer |
| gate | `./tests/host/gate/run.sh` | **19 checks, 0 failed** — the filesystem/env switch precedence, §7.27. No GL, no overlay, builds in a second |

The shader suite **reports** configs exceeding Vita uniform limits; that is its purpose, not a failure.
Current maxima: `fsVec4=26`, `vsVec4=153`, `maxAttribs=19`; over the caps: 93 configs with fs>16,
104 with vs>128, 4 with attribs>16.

Do not hand-build a link line for a suite: each `run.sh` already does it with its own stubs. That
detour was wasted once already.

### 6.1 The printf guard was failing on its own documentation (2026-11-12)

`check_printf_formats.sh` grepped `vita/` for `%[-+ #0-9.*]*(z|j|t|hh)[diouxX]` and **matched a comment**
in `vita/src/input_script.cpp:351` that documents the `%zu` lesson — the note explaining why the guard
exists. So the suite was red while §6 called it clean, and the failure was indistinguishable from a real
violation in a summary line.

Fixed by stripping comments before matching: line comments, trailing comments and multi-line block
comments. String literals are deliberately **not** stripped, because a `"%zu"` inside a string is exactly
what the guard is for.

**Both directions proven.**
- Real violations still caught, including one on the same line as a preceding block comment:
  `int x = 1; /* "%zu is fine here" */ log.line("%jd", v);` → exit 1.
- Comments and strings that merely mention `%zu` / `%td` → exit 0.
- The real tree: exit 0, with no comment-only noise.

The rule this is an instance of: **a check that cannot pass is a check that will be deleted.** Before
trusting a red or green suite line, run it and look at what it actually matched — §6's "clean" was a
claim, not an observation.

---

## 7. Open problems

### 7.1 Heap budget — the retail arena trim was live, and is now gone (2026-11-02)

**Status: the size arithmetic is sane; the `0xBF18265F` allocation is still unexplained.**

One run in seven used to fail with

```
JKRExpHeap: do_alloc FAILING size=0xBF18265F align=32 heap=archiveHeap
            heapsize=0x8DFF50 used=0x6B4678 free=0x22B794
```

`0xBF18265F` is 3.0 GiB against 2.27 MiB free — a **corrupted size argument, not exhaustion**.

**The separate bug found here.** `mDoMch_Create()` ran the **retail GameCube arena trim**, unguarded:

```cpp
uintptr_t arenaHi = (uintptr_t)OSGetArenaHi();
if (arenaHi > 0x81800000 && arenaHi - 0x1800000 > arenaLo)
    OSSetArenaHi((void*)(arenaHi - 0x1800000));
```

`0x81800000` is a physical GameCube address. A Vita process relocates the guest arena, so the comparison
describes a machine that is not there — and **it fired anyway**:

| | `arena lo` | `arena hi` | `size` | MiB |
|---|---|---|---|---|
| with the trim (old) | `0x8314c1c0` | `0x859481c0` | 41926416 | **40** |
| trim compiled out | `0x8314c1a8` | `0x871481a8` | 67092240 | **64** |

The delta is exactly `0x1800000` = 24 MiB. Every run until now gave the game an arena 24 MiB smaller
than the platform provides, and the heaps carved from it (§4.4) were sized against a figure the hardware
never returns. Fixed with `#if !DEBUG && !TARGET_VITA` and the measurement in the comment; verified that
`0x81800000` no longer appears in `mDoMch_Create` and that the trace reports 64 MiB.

**Still open, and must not be recorded as explained.** Ruled out by arithmetic:
`daMP_THPPlayerCalcNeedMemory()` terms are all `ALIGN_NEXT(..., 32)`, so its result is a multiple of 32,
while the observed value has `& 0x1F == 0x1F`. As IEEE-754, `0xBF18265F` ≈ -0.594, but it is not
32-aligned, so it does not come from a 32-aligned calculator. The failure path still records
`caller=%p` in `exp_trace`. **Next step:** with 24 MiB more arena, watch whether the rate changes; if it
recurs, symbolise `caller=%p` with `arm-vita-eabi-addr2line -e build/tpv_vita`.

### 7.1b The abort recurs, and now reproducibly (2026-11-12)

**Update 2026-11-12 — the §7.1 abort reproduces.** Two consecutive idle runs on
`build/tpv_vita-release.vpk` (dated 2026-11-11 11:56) aborted with
`JKRExpHeap.cpp:281 Aborting due to allocation failure!`, `crash.log` naming
`borealis::log::detail::write_fatal`. The guest log breaks off mid-line while the attract loop streams
`demo38_wl_cut01_gp_1_o.bck` / `_l.bck` / `demo38_wl_cut00_gp_1_o.bmd`, so the failing allocation is in
that resource load, not in `mDoMch_Create`. **2 of 2 is not a rate**, but it contradicts "one run in
seven … retired", so treat the failure as live. The specific `0xBF18265F` value was **not** observed in
these two runs — `JKRExpHeap.cpp:281` does not log the size — so the corruption arithmetic above is
still untested against these cases. **The next step is the same one §7.1 already named**, and it is now
cheaper: make `JKRExpHeap.cpp:281` print the requested size, alignment, heap name and free bytes, then
read them from `fatal.txt`.

### 7.2 BMD loader invalid reads — ROOT-CAUSED AND FIXED (2026-11-02)

**The two recorded addresses were stale and one label was wrong. Do not reuse them.**

| Recorded | What the current ELF says |
|---|---|
| `makeHierarchy` +432 = `0x81ba8b48` | `makeHierarchy` starts at `0x81ba87d8` and is `0x1e6` bytes, so `+432` is **past its end**; it resolves to `J3DModelData::clear()` at `0x81ba8b40` |
| `loaderBasicBmd` +838 = `0x810e506e` | mis-added: `0x810e4cb0 + 838` = `0x810e4ff6`. `0x810e506e` is **inside a literal pool** — data, not an instruction |

**The real defect, found by disassembling rather than trusting labels.** In
`J3DJointTree::makeHierarchy()`, `J3DModelLoader` calls `makeHierarchy(NULL, &hierarchy)`, so **`pJoint`
is NULL on the top-level call**. The material and shape arms then read
`newMaterial != NULL && pJoint->getType() == 'NJNT'` and, in the shape arm, `pJoint->getMesh()` through a
shadowing local with no null check. `J3DJoint::getType()` returns the literal `'NJNT'` and never reads
`this`, so `pJoint->getType()` **succeeds through a NULL pointer** and the compiler may treat the branch
as taken. GCC did, folding the next statement into a read of absolute address `0x58`:

```
81ba895a: 2000   movs r0, #0
81ba895c: 6d80   ldr  r0, [r0, #88]   @ 0x58 == J3DJoint::mMesh
```

`0x58` is `J3DJoint::mMesh`. A `kTypeMaterial` or `kTypeShape` record at the **top level** therefore
guaranteed a null dereference; `kTypeJoint` at top level is safe.

**Fix:** guard both arms with `pJoint != NULL` (a top-level material/shape record is now skipped); remove
the shadowing `J3DMaterial* newMaterial` (renamed `pMesh`) and check `pMesh != NULL`, because `getMesh()`
can legitimately be NULL. Verified: the `movs r0,#0` / `ldr r0,[r0,#88]` pair is gone, every `mMesh`
access goes through the live joint register, and the shape arm has an explicit `cmp.w ip,#0` / `beq`.

**This is inherited, not a port regression**: the file is unmodified relative to dusklight `77705f8`, and
the reference decomp in `tp/` has the same code. **Its causal role is unproven.** DuskOnVita ships
byte-identical code and boots and plays, so on a well-formed disc the defect is latent. Correct wording:
*a genuine reachable null dereference on this path is fixed; the earlier log is still unexplained.*
Note also that `do_alloc` aborts on `TARGET_PC`, so if this were the same defect as §7.1 it would present
as `SIGABRT`, not a graceful failure.

### 7.3 Every texture upload was failing — ROOT-CAUSED AND FIXED (2026-11-02)

The largest rendering defect on the board, invisible until the frame was inspected rather than trusted.

**Symptom.** **31,786** `GL error uploading` warnings in one run — effectively every texture: `GX Static
Texture` (31,062), `GX Static Palette Texture` (710), `Resolved Texture` (13), `Copy Conv Texture` (1).
Frames still "rendered". Decoding the PNGs exposed it: red pinned at **255 in every row band**, **no
cool tones at all**, and only 3,093–3,979 distinct colours — the signature of untextured geometry.

**Why the log could not name it.** `had_gl_error()` drained the queue and kept a bool, discarding the
enum, and counted pre-existing errors from unrelated calls.

**Diagnosis, in order.** (1) Keeping the code showed **`GL_INVALID_ENUM`** for every size, mip count and
pixel/no-pixel case, which rules out size, NPOT, mip-chain and allocation causes at a stroke.
(2) `GL_RGBA`/`GL_RGBA`/`GL_UNSIGNED_BYTE`/`nullptr` are legal, and `GL_RGBA` is 0x1908 in both
`GLES2/gl2.h` and `vitaGL.h`. (3) A checkpoint after each GL call showed the error was already queued at
**`glPixelStorei`**, before `glTexImage2D` — which was never failing. (4) Reading vitaGL's implementation
out of the archive:

```sh
arm-vita-eabi-ar x $VITASDK/arm-vita-eabi/lib/libvitaGL.a textures.o
arm-vita-eabi-objdump -d textures.o | sed -n '/<glPixelStorei>:/,/^$/p'
```

```asm
cmp  r0, #0xCF2        ; GL_UNPACK_ROW_LENGTH, and nothing else
moveq ...; streq r1, [r3]
movne r3, =vgl_error
strne r2, [r3]         ; r2 = 0x500 = GL_INVALID_ENUM
```

**vitaGL implements `glPixelStorei` for `GL_UNPACK_ROW_LENGTH` only.** Every other `pname` sets a sticky
`vgl_error = GL_INVALID_ENUM`, so `glPixelStorei(GL_UNPACK_ALIGNMENT, 4)` was a no-op that poisoned the
queue, and `create_texture` discarded the texture it had just uploaded correctly.

**Fix** (`vita_texture.cpp`, overlay): `set_unpack_alignment()` skips the call on `__vita__` and keeps it
on the host — all uploads are RGBA8, so rows are always 4-byte aligned on Vita and the call is real on
Mesa. `report_gl_errors()` replaces `had_gl_error()`, naming each enum and logging each distinct
`(label, code, size, pixels)` **once**. `create_texture` no longer throws the texture away.

**Verified:** warnings **31,786 → 0**; distinct colours **3,979 → 78,360** and **3,093 → 87,870**;
bbox unchanged at `(271,128)–(1008,671)`; host texture suite still 3,780/0 with its negative control.

**Still true afterwards:** **0.0% of pixels have B > R**, i.e. no cool tones. Whether that is correct is
unknown — the opening area is legitimately warm, and it cannot be settled without a reference. Do not
read "textures upload" as "the scene is right".

**A latent instance remains** at `vita_gl_replay.cpp:1334` (`glPixelStorei(GL_PACK_ALIGNMENT, 1)` in
`read_efb_rgba`). Harmless only because `read_efb_rgba` has **no callers**; it becomes a bug the moment
anything calls it, and `1` was the wrong pack alignment for RGBA anyway.

### 7.3b Per-draw allocation in `bind_fog_range`, removed (2026-11-05)

`bind_fog_range()` runs for **every draw with fog-range adjustment** (~440/frame in the play scene) and
built a fresh `std::vector<uint8_t> rgba(width * 4)` per call — one allocation plus a fill per draw,
thrown away. It now rebuilds into a reused `sFogRangeScratch`, the pattern `sScratch` already used.
`resize()` does not shrink capacity, so steady state allocates nothing. The `sFogRangeRgba` comparison
that skips an identical upload is unchanged.

**No state-cache win was available**: `apply_pass_state`, `use_program`, `bind_texture` and
`enable_attribs` were already gated on `sCache`. The one call that *looks* wrong,
`set_enabled(GL_DEPTH_TEST, sCache.depthTest, true)`, is correct: the signature is
`set_enabled(cap, int8_t& shadow, bool enable)`, so the cache entry is the by-reference shadow. Check the
signature before "fixing" working code.

**Verified:** e2e 0 failed, texture 3,780/0, 0 `fog range LUT out of range` warnings, frame content
structurally identical. **The timing result is NOT a proven win** — frames 1200–1800 went 212.7 → 200.1 ms
and 2400–2760 went 218.6 → 162.0 ms, but §7.9 recorded 171–504 ms for the same configuration, so one
before/after pair cannot separate this from noise. The mechanism is real and free; **do not quote a
percentage**.

### 7.3c Draw batching: measured, and NOT worth doing — 442 draws only reach 377 (2026-11-05)

Draw-call reduction was the last candidate the emulator could resolve, because it cuts GPU-side work
rather than guest CPU work. **The answer is no**, and this section exists to stop a future session from
re-deriving the optimistic number.

```
batching survey @frame 960: 442 draws -> 17 pipelineGroups, 63 stateGroups, 211 adjacent runs
  (program+textures), 442 STRICT runs (offset+immediate); of 441 adjacent pairs: 0 share a uniform
  OFFSET, 69 share uniform BYTES, 65 are fully mergeable (same state+bytes);
  batched call count 377 (longest run 7)
```

| measure | count | meaning |
|---|---:|---|
| draws in the frame | 442 | |
| `pipelineGroups` | 17 | same `PipelineConfig` only. Optimistic ceiling, **not achievable** |
| `stateGroups` | 63 | same program **and** same texture bind group |
| adjacent runs (program+textures) | 211 | state-identical runs in submission order |
| `STRICT runs` (+ uniform offset + `immediateData`) | **442** | every draw is unique |
| adjacent pairs sharing a uniform **offset** | **0** of 441 | nothing is reused by address |
| adjacent pairs sharing uniform **bytes** | 69 of 441 | the only sound test |
| fully mergeable pairs | **65** | |
| **batched call count** | **377** | longest run 7 |

**442 → 377 is 1.17×, not 2.6×** — a 15% reduction bought by rewriting the decode stage to append into
one contiguous buffer with per-source index offsets, in a hot path Vita3K cannot show a win for. The
cost/benefit is not close: **closed, not deferred.**

**The same mistake was made twice, in the same direction.** The first survey counted only the pipeline
and reported "5.6×"; the second folded in the texture bind group and reported "2.6×". Both counted
state-identical draws, but a `glDraw*` also carries **one uniform set**, and `gx::DrawData` has per-draw
`uniformRange` plus `immediateData`. Both errors came from **stopping at the criterion that was
instrumented instead of writing the full legality condition down first**.

One sub-finding worth keeping: **`currentPnMtx` does not block a merge** — it is baked into each decoded
vertex (`vita_vertex.cpp:427` sets `p.constant`) and the matrices live in the shared uniform array.
Conversely, uniform **offset** is the wrong test: the frame arena reuses storage, so different offsets
routinely hold identical bytes (0 shared offsets, 69 shared blobs). Compare content, not addresses.

**Two instrument bugs produced empty or misleading logs.** The survey was gated on
`sFrameIndex == 2760` while the driving script ends near frame 2400, so it never fired — and a careless
edit had nested the timing window inside that gate, silencing every `window @frame` line too. An
instrument that can silently not run is worse than none: an empty log reads exactly like "nothing to
report". The next gate, `draws.size() >= 100`, fired at frame 240 — a **loading** frame with 163 draws.
Final form: sample up to 6 frames with `>= 350` draws, print one line per sample, and latch on a count
rather than a frame number. `kSurveyMinDraws = 350`, `kSurveyMaxSamples = 6`.

**Status of the code:** the survey is left enabled for now (six log lines per run, and the evidence for
this section). Delete it once this record is trusted — the GX replay path is the hot path.

### 7.4 Not started

- Real hardware testing (nothing has run outside Vita3K).
- Audio (`DUSK_AUDIO_DISABLED`; the audio engine is told it initialised, which is a lie to pass boot).
- ~~A reference render.~~ **De-scoped 2026-11-09**: the user validates the picture from run screenshots.
- Save **reload**, pause menu, and most of the game's content.

### 7.4b Upstream status and the fixes taken from DuskOnVita (2026-11-10)

**Upstreams are quiet. Verify before re-deriving:**

| Repo | Our pin | Upstream tip | New commits since our pin |
|---|---|---|---|
| `TwilitRealm/dusklight` | `77705f8` | `77705f8` | **0** |
| `encounter/aurora` | `3227d76` | `f77492f` | **24** |

Nothing to pull for dusklight. The 24 aurora commits cannot be taken: they are the `aurora::input`
migration plus `505b5eb`'s deletion of 22 public `PAD*` functions, which breaks dusklight's own sources
(see the header comment in `vita/aurora/patches.py`). DuskOnVita is on the **same** dusklight pin, so its
aurora work is directly comparable rather than ahead of us.

**Three correctness fixes taken, each verified against the source and against our own numbers:**

1. **GX min-filter table had two entries swapped.** `kHwToGxFilter` in `overlay/gfx/texture.hpp` inverts
   `GX2HWFiltConv = {0x00,0x04,0x01,0x05,0x02,0x06}`, so hardware bit `0x2` must decode to
   `GX_NEAR_MIP_LIN` (4) and `0x5` to `GX_LIN_MIP_NEAR` (3). Both were swapped, so linear-minification
   textures came back as point minification blending two mips — nearest sampling where the game asked for
   linear, i.e. shimmering in motion. Same defect as upstream `26371ce` (#293).
2. **Light directions were not normalised.** The generated fragment shader used the raw direction in the
   diffuse terms (`vita_shader.cpp:780` `dot(mv_nrm, ldirL)`, `:771` `dot(ldir, ldirL)`) while the emboss
   path in the same file calls `normalize`. `GXInitLightDir` is not guaranteed unit length, so intensity
   was scaled by the vector's magnitude. Fixed in `gx/shader_info.cpp` before the bulk append (upstream
   `0b39c95` does not apply verbatim: our array is appended in one call, so there is no per-light site to
   wrap).
3. **The save path allocated 64 KiB on an 8 KiB stack.** `copy_stream()` in aurora's `io.cpp` has a
   `std::array<uint8_t, 64*1024>` local, and every card write goes through it. The thread is the
   memory-card thread from `m_Do_MemCard.cpp`, whose `STACK_SIZE` is **`0x2000` (8 KiB)**, reached through
   dusklight's `OSCreateThread` on a detached `std::thread`; the static `MemCardStack` array is
   bookkeeping. **An 8× overflow on the first write**, presenting on hardware as "saving crashes" with no
   address clue pointing at a 64 KiB local. Fixed to 4 KiB chunks (the loop already handles short reads).
   **Vita3K cannot reproduce this** — host stacks are megabytes.

**One latent fix worth nothing yet:** negative LOD bias was cast float→`u8`, which ARM saturates to 0.
Patched in `patches.py`, but **`kUseTexLodBias = false`**, so nothing consumes it and no pixels change.
Recorded so nobody credits it with a rendering improvement.

**Verified:** clean build, VPK produced, e2e 91 scenes / 14,266 checks / 0 failed, texture 3,780/0. **Not
verified:** no pixels compared on a real scene, so none of the fixes is shown to improve the picture — only
that none can regress the suites.

**Fixes 1 and 2 now have tests.** `tests/host/e2e/scenes_texobj.hpp` drives the real `GXInitTexObjLOD`,
`GXInitTexObjFilter`, `GXInitTexObjLODBias` and `GXLoadTexObj` through the real FIFO and command processor,
then reads back `gxState().loadedTextures`. Before it, `grep -rn 'min_filter|lod_bias' tests/host/` was
empty, so either defect could be reverted with every suite green — proven by reverting each; the swapped
table is caught in exactly the two slots it corrupts. **The LOD-bias UB is not detectable at runtime on
x86**: gcc emits `cvttss2si` and stores the low byte, so `(uint8_t)(32.0f * -4.0f)` gives `0x80` in both
buggy and fixed form, and only at compile time does gcc fold it to `0`. Same expression, two answers — the
signature of UB, and the same divergence ARM's saturating conversion produces. So it is pinned by
`static_assert`s over a `constexpr` encoder, where the buggy form is ill-formed (`overflow in constant
expression`). Fix 3 has no test: it is a stack-depth constraint no host run can observe.

**Audited and deliberately NOT taken** (so this is not redone). DuskOnVita carries 17 aurora patches, 53
dusklight, 2 borealis and 5 vitaGL; most is performance work written against *their* GXM backend
(register-decode fast paths, static display lists, a GX worker, frame overlap).

| not taken | why |
|---|---|
| 3 substantive vitaGL patches | we consume a prebuilt `libvitaGL.a`; adopting them means building vitaGL from source — a project, not a cherry-pick |
| `borealis/0002` (absolute device paths) | real defect class, but it only affects `borealis::data`, which we do not use for game paths |
| abseil patch | byte-identical to our own `patches/abseil-vita.patch` |
| `aurora/0012` | the same min-filter fix already applied here; we took the idea for the tests too |
| `aurora/0005` | is fix 3 above |
| 53 dusklight patches | whole-game optimisation that assumes behaviour may be rewritten per system (see §7.5) |

**Upstream aurora's 24 commits:** only four were candidates and all are no-ops for TP. `f77492f` (truncate
vertex count, skip 0 draws) is ordering, not correctness — decode already clamps to `availBytes /
vtxStride`, `draw_op` returns early on `vtxCount == 0`, and GL ignores incomplete primitives. `6dc60dc`
(`GXSetZScaleOffset`), `8aa4c09` (`GDSetTexImgPtr`) and `9873709` (`GXClear`/`GXClearSubRect`) add
functions the game never calls. The rest are behind the `505b5eb` wall (§4.1).

**A third port exists, runs in Vita3K, and rendered the frame this project de-scoped.** `capitanbarbacoa`
publishes "Dusklight PSVita" at <https://capitanbarbacoa.itch.io/duskgxm> (v1.1.0, 22 MB, built 2026-11-03,
code not shared); the workspace holds a copy at `../Dusklight-1-1-0.vpk`.

**It was run, not just read** — same harness, same `GZ2P01.iso` (symlinked to `ux0:data/dusklight/Zelda.iso`,
the path it expects). Saved as `tests/vita3k/screenshots/theirs_prelaunch_{1..4}.png`: its prelaunch/preset
screen appears **on top of a fully rendered 3D scene** (the Ordon spring backdrop), consecutive frames
differ by **30 % of scene-crop pixels**, no crash. It needs `ur0:data/external/libshadccg.suprx`; the
emulator's own `ur0:data/libshacccg.suprx` suffices for ours.

**One retraction, kept because the wrong version is the intuitive one:** *"the eboot is encrypted
(`flags 0x100c0`), so it is not analyzable"* is **false** — our own eboot carries identical flags, which
are not an encryption marker. `strings` finds nothing because the image is **compressed**. The unpack
procedure and its two traps are trap 45 and `tools/unpack_self.py`: those flags, and program headers that
are **not** `Elf32_Phdr` despite `e_phentsize == 32`. Scanning for zlib stream headers and inflating in
place works (31 MB readable for ours, 32 MB for theirs), and the unpacker is validated on **our** build
first.

**Their build is stripped**: `aurora::gx::` appears 5 times in ours and 0 in theirs, `dusk::` 26 vs 1.
**There is no symbol-level comparison to be had.** What is readable is structural:

| | ours | theirs |
|---|---|---|
| WGSL source literals (`@fragment`/`@vertex`) | **0** | **5** |
| `textureSample` (WGSL builtin) | **0** | **15** |

**They ship upstream aurora's WebGPU shaders as WGSL and translate them to GXM at runtime; we generate GLSL
from GX state.** That explains why their patches are careful edits inside aurora's `lib/gx/` (they track
upstream's shader path), why their filter fixes matched upstream's, and why our two fixes were needed — on
our route the GX→GLSL generator is *our* code, so upstream's shader fixes never reach us. It is also the
honest answer to "should we switch routes?": theirs gets upstream fixes free, ours avoids a WGSL→GXM
translation layer on a Cortex-A9. Neither is obviously right, and this is **not** evidence to switch.

**Their screenshots are NOT a valid pixel reference yet.** They show a different scene at a different time
of day (prelaunch backdrop against our in-game dialogue and field); comparing region luminance would be
meaningless, and this project has published wrong conclusions twice by comparing unlike things (§7.8). A
reference needs **both** ports driven to the *same* scene, camera and frame. Until then, their frames are
proof that a correct picture is reachable on this GPU.

#### 7.4b.1 Their UI confirms on Circle, not Cross — and the config is the other lever (2026-11-11)

**The modal is clickable; the earlier session pressed the wrong button.** Cross (`x`) never confirmed it —
measured twice, 0.12 s tap and 1 s hold, four later screenshots pixel-identical — but that is neither a
Vita3K defect nor a timing problem: **this UI confirms on the pad's `A` button, which on Vita is Circle
(`c`)**. From source: `map_pad_button()` (`dusk/ui/input.cpp:156-178`) maps `PAD_BUTTON_A -> KI_RETURN` and
`PAD_BUTTON_B -> KI_ESCAPE`; `map_nav_event()` (`dusk/ui/ui.cpp:633-659`) maps `KI_RETURN ->
NavCommand::Confirm`. So the *east* face button (Cross) is `B` = Cancel and the *south* (Circle) is `A` =
Confirm. Navigation always worked because the D-pad maps to `KI_LEFT/RIGHT`, which is why `hold Left` moved
the selection and made timing look like the suspect.

**Proven by run** (`cc_`, 2026-11-11): `hold Left 1` → Classic highlighted with a gold border; `hold c 1` →
the modal closes and PLAY takes the focus highlight over the live disc scene. `hold Return 1` did **not**
confirm either: Vita3K translates host Return into the pad's Start, not into a `KI_RETURN` keydown, so `c`
is the host key that works. This matters beyond the modal — loading an existing save from their in-game
menu needs a working Confirm, which is the gate on any comparison.

**The other lever is `config.json`, and it is exact rather than a guess.** Their build serialises every
registered `ConfigVar` to a flat JSON object (`dusk/config.cpp:538-567`), and the preset modal's Confirm
handler is `PresetWindow` (`dusk/ui/preset.cpp:102-112`): it calls `applyPresetClassic()` and then
`backend.wasPresetChosen = true; config::save();`. Writing those keys produces the same state as clicking
the button:

- `tests/vita3k/scripts/write_theirs_classic_config.py` transcribes `applyPresetClassic()`
  (`preset.cpp:13-26`: `bloomMode`/`depthOfFieldMode` = `Classic` = 1, `internalResolutionScale` and
  `shadowResolutionMultiplier` = 1, `menuScalingMode` = `GameCube` = 0, toasts off, `enableMenuPointer`
  false, `lockAspectRatio` true), plus `backend.wasPresetChosen: true` and optionally
  `backend.skipPreLaunchUI: true`.
- `AuroraSetViewportPolicy(AURORA_VIEWPORT_FIT)` is the one line of `applyPresetClassic()` that is not a
  config var. It requests the viewport our port already uses, consistent with the measurement below.
- Their config lived at `ux0:data/TwilitRealm/Dusklight/config.json` — the **same data directory our port
  uses** — and already pointed `backend.isoPath` at `ux0:data/tpvita/GZ2P01.iso`. Their
  `backend.cardFileType: 0` is `CARD_GCIFOLDER`, so both builds read the same
  `EUR/Card A/01-GZ2P-gczelda2.gci`.

**With that config their build boots straight into gameplay.** `d1_` run, three captures, no key presses:

| shot | distinct colours | bbox | mean | diff vs previous |
|---|---|---|---|---|
| `d1_1_01_early` | 46,660 | `(270,128)-(1007,671)` | 24.4 | — |
| `d1_2_02_mid` | 68,704 | `(270,128)-(1007,671)` | 43.9 | 39.1% of pixels |
| `d1_3_03_late` | 44,915 | `(270,128)-(1007,671)` | 42.8 | 37.3% of pixels |

The frames show the Hyrule Castle courtyard/gate cutscene with Epona and the sunset castle — live 3D, not a
menu. **Their bbox is `(270,128)-(1007,671)`, exactly one pixel left of ours `(271,128)-(1008,671)`.** The
width matches (738 columns either way); only the x origin differs — a measured agreement between two
independent viewport implementations, and worth knowing before any pixel diff: a naive pixel-to-pixel
comparison would be off by one column.

**A harness bug hid this for one run, and it is fixed.** `in_container_script.sh` called
`import ... 2>/dev/null || true`, so a failed capture left no file, no message and no non-zero status; the
first `s1_` run produced **one** file out of eight shots and reported success. It now prints a warning with
`import`'s own error and flags empty files. Anything reasoning from a screenshot count must still check the
file exists (§7.8).

**Reconcile the two widths before quoting either.** This run's 738 px comes from the Classic preset, whose
`AuroraSetViewportPolicy(AURORA_VIEWPORT_FIT)` asks for our viewport. §7.16 measured the same port's default
config at **960 px**. So 738 here is *their config matching ours*, not their shipping geometry — and the
one-pixel agreement above holds only under this preset.

What it establishes:

- **A hardware-tuned ceiling for the same GPU.** Their notes: ≥25 FPS and ~80 % of the game at 30 FPS
  requires an **overclocked** console, and they recommend reducing resolution. Do not expect 30 FPS
  unclocked at native resolution here.
- **`res/rml/vita.rcss` is a hardware-measured list of what to remove from the Dusk UI:** every
  `backdrop-filter`, `box-shadow` and `filter:` becomes a flat background or a border, with numbers (a
  22-mod catalog page took **8.5 s**; GPU frames of **300–600 ms** from `GeometryBoxShadow` and
  `SaveLayerAsTexture`). Our build renders **no** RmlUi documents today, so nothing needs fixing yet —
  but this is the file to copy the day the Dusk UI is wired up.
- **They ship a precompiled shader cache and we do not.** `shader_paketote.bin` (5.75 MB, magic `DSPK`,
  ~4334 entries) is a *cold* cache baked at build time; ours is only *warm*
  (`vglSetShaderCachePath("ux0:data/tpvita/shader_cache")`), so the **first** run pays in full — §7.8
  measured **200–700 ms per program** with the first ~70 built lazily, i.e. tens of seconds of stutter on
  a fresh launch. Vita3K cannot show it, and **nobody has verified that our cache file is written on a
  real Vita**. First thing to measure on hardware.

**What DuskOnVita has that we should ask about, not re-derive:** console numbers our Vita3K-only workflow
cannot produce — GX worker time down 6.6 ms in Ordon village, 8.0 in Kakariko, 13.6 in Hyrule Field
(18 → 28 FPS); `C_MTXConcat` and J3D envelope sums through NEON, bit-exact over **10.6 million** products,
1.5–2.3 ms off Castle Town's main thread. Every fast path ships with a `--vita-fast-*=verify` mode compared
against the original — the pattern §7.8 says we need.

### 7.4c vitaGL: the pin moved from r1448 to r1488 (2026-11-11)

The upgrade question is answered by the packaging, not the upstream tip. We consume a **prebuilt**
`libvitaGL.a`, so the only revision available without a source build is what the followed channel ships.

| | value |
|---|---|
| channel | `2026.08` (**stable**, not nightly) |
| before | `r1448.gcd3791e`, commit `cd3791e` (2026-08-30) |
| after | `r1488.g2bdbe89`, commit `2bdbe89` (2026-09-22) |
| channel sequence | `2026091245` → `2026111076` |
| also moved | `SceShaccCgExt` 1.0.1-1 → 1.0.1-2, plus 24 unrelated packages |

Upstream tip is 78 commits ahead (`e1473ffa`), so the channel is deliberately behind; the remaining ~38
need a source build. Commit ranges came from the GitHub compare API, not from dates.

**API compatibility was checked before rebuilding:** the `vitaGL.h` diff is **two added lines**
(`GL_DOT3_RGB`, `GL_DOT3_RGBA`) and **no removals**, so no call site could break.

**What the 40 commits cover.** Mostly the fixed-function pipeline (`GL_LIGHTING`, `glPopAttrib`,
display-list enqueueing, `GL_COLOR_MATERIAL`) — dead code for us, since `grep` over
`vita/aurora/overlay/gfx/` finds zero hits for `glBegin`, `glMatrixMode`, `glLight*`, `glGenLists`,
`GL_QUADS`. The ones that touch our paths: `266f8a23` (`glShaderSource` limit 512, no double scan),
`cadd4600` (growable buffer in the GLSL translator), `f2959c1d` (`reserve_attrib_pool` wraparound),
`f7e1b73d`/`21abeda5` (safety guards), `7c9236bd` (circular pool sanity check).

**Verified after the upgrade, all re-run:** VPK builds and links, `check_vpk.py` 0 errors, host suites
**91 scenes / 14,266 checks / 0 failures**, and in Vita3K the same scripted run reaches the intro narration
and **in-game Ordon gameplay**. Frames kept as `tests/vita3k/screenshots/r1488_intro_narration.png` and
`r1488_gameplay_ordon.png`.

**One result could not be explained, and is recorded rather than buried.** A first post-upgrade run
produced **16 uniformly blank 263-byte frames, including the gameplay frames**, while the guest was alive
(`input_script.log` ran to frame 8990). The installed app was **byte-identical to the new VPK** (`cmp`), so
it was the r1488 build — the `boot.log` timestamp is a red herring, since the build stamp comes from
`__DATE__`. Two findings ruled out a regression: `fatal.txt` and `crash.log` in `ux0:data/tpvita/` are dated
**2026-11-05**, stale files from an old session; and re-running the **same script on the same binary**
rendered gameplay correctly. **Not reproduced, not explained.** Suspects, neither confirmed: stale `Xvfb
:99`/window state, and the first frame being the normal blank boot frame (a blank first frame is normal; a
blank *sixteenth* is not). Treat "Vita3K renders" as a **per-run check**, not an assumption from last session.

**Two operational notes that cost time:**

- `vdpm` is a subcommand wrapper: `vdpm refresh <channel>`, then `vdpm upgrade`. Pacman-style flags fail
  with `only one operation may be used at a time`.
- An unrelated upstream busy-spin can fill the disk: `dusk/mods/loader/loader.cpp:363` calls
  `fs::remove_all()` on `mods/.cache/dev.twilitrealm.luau`, and because that path is a **directory**, the
  POSIX `remove` behind it fails with `0x80010002` on every retry. One run wrote **6.2 GB** of `vita3k.log`
  (42.9 M lines); a pre-upgrade run had already written 919 MB. `rm -rf mods/.cache` neutralises it.

**To undo:** the old `libvitaGL.a` and `vitaGL.h` are saved with SHA-256 digests in
`psvita/tooling/backups/tpv-sdk-backup-vitagl-cd3791e/`.

### 7.5 The DuskOnVita audit: what another port already answered (2026-11-02)

[`NathanKneT/DuskOnVita`](https://github.com/NathanKneT/DuskOnVita) is an independent, MIT-licensed TP
Vita port — **not a fork of ours**, and materially further along. It is the reference implementation for
most of what is left on our board. Clone it to `/tmp/DuskOnVita`; nothing from it is vendored here.

**Console measurements (PS Vita 1000, 28 Oct 2026, build b2):**

| Scene | FPS | Bottleneck |
|---|---:|---|
| Ordon, outside Link's house | 27.9 / 27.4 | GX worker |
| Castle Town, twilight | 21.7 / 19.4 | main thread |
| Faron fight | 18.3 / 14.6 | main thread |
| Hyrule Field bridge | 17.6 / 19.2 | main thread and GX worker |
| Kakariko, twilight | 12.1 / 12.7 | main thread |
| Ordon village centre | 11.9 / 12.5 | main thread |

Its first build (22 Oct) did **6.3 FPS** — 4× in six days. It reaches the title screen, starts a new game,
plays the Ordon opening, saves, and runs at 444 MHz via `scePower` with no plugin, rendering at 75%
(720×408) scaled to 960×544, with ticks pinned to 30 Hz so speed holds down to 15 FPS.
**Conclusion: the port is feasible on real hardware.** That question is closed and never needed our VPK.
(Note the 960×544 full-width surface here — the same geometry §7.16 measures, and the reason its content box
is 960 px wide rather than our 738.)

Where the two ports differ:

| | `tp-vita` | DuskOnVita |
|---|---|---|
| Integration | merged tree built at configure time; upstream untouched | submodule + `patches/` applied to a build *mirror* |
| Local delta | 14 dusklight edits, 1 aurora overlay | **17** aurora, **53** dusklight, 2 borealis, 5 vitaGL patches (an earlier reading of 11/34 was an undercount; §7.4b has the audited figures) |
| Renderer | vitaGL only | vitaGL **and** a hand-written SceGxm backend (`gfx_gxm/`), GXM default |
| Deps | `tools/fetch_deps.sh`, no hashes | `deps.lock` with SHA-256 per archive, digest-pinned SDK container, network off |
| vitaGL | SDK prebuilt, `r1488.g2bdbe89` (§7.4c) | built from pinned source `7635e3c` |
| Tests | host suites, no goldens | ~100 host tests plus `tests/fixtures/baseline/<sha>/` frozen goldens |
| Base | dusklight `77705f8` | dusklight `77705f8` (**same pin**; an earlier "3 commits older" note was wrong) |

**Independent confirmation of §7.3.** Its `gpu_api.cpp:431` comments *"vitaGL's unpack API supports row
length, not GL_UNPACK_ALIGNMENT. Every upload here is tightly packed RGBA8, already four-byte aligned."*
It never calls `glPixelStorei` at all. Two ports found the same trap by different routes, which is why it
belongs in the skill rather than being a local quirk. It also drains `glGetError()` once per frame and
keeps the enum (the rule in §8 trap 15).

**Its open bug is our open bug.** "Some textures flicker", and its help request is a *matched Dolphin
capture of the same scene* — the same missing artefact. It also *"skips draws that would read an empty
copy rather than drawing them black"*, which says the saturation we saw was an **EFB-copy read path**,
not the texture path; both ports hit that wall and it chose to skip rather than sample.

**Taken from it:** the `#if !TARGET_VITA` guard on the retail arena trim (§7.1 — ours was live, removing
24 MiB per run); `NOTICE` plus `LICENSES/` recording every pin and licence including the vitaGL LGPL
position; the golden-fixture idea; `--vita-exit-after` / `sequence.txt` for self-terminating repeatable bench
runs.

**Deliberately not taken:** its 53 dusklight patches. They assume behaviour may be rewritten per system,
which contradicts the "behaviour comes from the decompilation" posture this port holds; we cannot validate
them, and importing them makes every future upstream diff unreadable. Read its `docs/` as a specification
for **what** to optimise, not as code to import. §7.4b has the audited per-fix detail.

### 7.6 First performance baseline, and why EFB copies are *not* the missing piece (2026-11-02)

**A `glReadPixels` probe of EFB copies was attempted and is VOID. Do not repeat it.** In this context
`glReadPixels` returned **all zeros even for the default framebuffer at frame 600**, when the captured PNG
proves the surface has content. A control read at fbo 0 was added specifically to catch this, and it is
what stopped "SRC all zero, DST all zero" from being reported as a broken EFB copy.

**What the counters did establish, and this is solid:** the resolve path is alive.

| Measure | Value |
|---|---|
| Resolve (EFB copy) ops, first 1000 frames | **11,338** |
| Per frame | **~11** |
| Copies that reached `draw_quad` | 11,338 / 11,338 (0 skipped, 0 with no destination) |
| Typical shapes | 608×448 → 304×224 (half) or 608×448 → 608×448, formats `0x13` and `0x6` |

So "our EFB copies are missing" is **wrong**. Whether their *contents* are correct is unknown and cannot
be settled by readback here.

**First timing baseline (Vita3K only — not a console frame rate).** One 1000-frame window: **151.94 ms**
per frame (6.6 fps equivalent), 174 draws, 71 shader programs, ~11 resolves. For scale, DuskOnVita measured
**154 ms/frame on real hardware** for its first build. Our emulator figure is the same order as their
*worst* console figure — the useful reading is that emulator timing here is dominated by software
rendering and shader compilation, so treat it as an upper bound on cost, not a prediction. **No FPS claim
about our port on hardware can be made from this.**

The `sResolveSeen` / `sResolveDrawn` / `sResolveNoDest` counters and the 300-frame window remain in
`vita_gl_replay.cpp`; they are cheap and produced the table. Remove them with the `mch_trace` bring-up
tracing once the record is trusted.

### 7.7 Render scale: 75%, measured (2026-11-02)

The EFB renders at 75% and `present()` upscales to 960×544. This is a **behaviour change** — the picture is
softer — and it is currently a `constexpr` in `ensure_efb()`; it should become a switch before anyone plays.

**A/B, Vita3K, identical runs, window ending at frame 1080 (71 programs, ~170 draws/frame):**

| EFB scale | Wall per frame | Equivalent | Distinct colours |
|---|---:|---:|---|
| 100% | 151.94 ms | 6.6 fps | 78,360–87,870 |
| 75% | ~113 ms | ~8.8 fps | 80,137–84,554 |

That is a **26% cut in wall time for a 44% cut in fragments**. The gap is the finding: frame cost is *not*
purely fill-bound — draw submission and ~11 resolves per frame are unchanged by resolution and dominate
proportionally more as the target shrinks. Do not expect a 44% win from resolution, and do not assume more
scaling keeps paying. Both figures are emulator figures; the ratio is the transferable part.

### 7.8 Three measurement traps that each produced a wrong conclusion (2026-11-02)

1. **A "hang" that was a SIGKILL during a buffered write.** Runs appeared to freeze while compiling
   `gx-1a49877e`, the log truncated mid-line. Wrong: the shader compiled in 283 ms in an earlier run.
   `in_container.sh` ends every run with `kill $pid; sleep 2; kill -9 $pid`, and a `Log.info` into a pipe
   is block-buffered, so the last line is cut mid-write. **A truncated log line means the process was
   killed, not that it stalled.** Use `Log.warn`/stderr for final state.
2. **A window that did not fit in the run.** A 300-frame window never fired in a 60 s run, because shader
   compilation costs 200–700 ms per program and the first ~70 are built lazily. Windows were cut to 120
   frames.
3. **Two blank-frame regressions that read as wins.** Forcing `separatePresentation` produced a rock-steady
   **33.33 ms/frame** — the simulation clock pacing an empty loop, because the interpolation presentation
   path does not draw on this backend. The screenshots were 263 bytes. **Check pixels before believing a
   frame time.**

### 7.9 Vertex decode cache: correct, 74% hit rate, and still not worth it here (2026-11-02)

DuskOnVita's profile puts vertex preparation first at **66 ms of a 154 ms frame**, so a decode cache was the
obvious thing to take. It is implemented in `vita_vertex.cpp` and **switched off** (`kVertexCacheEnabled = 0`).

**The first version was unsound and its 83.8% hit rate was meaningless.** Two defects, both found by reading
the decoder back: (1) **wrong buffer** — indexed attributes read from `frame.storage` (`Ctx::arr`), not
`frame.verts`, so the key hashed an overread past the vertex range and never included the array bytes the
decode consumes; two draws with identical index bytes over different arrays could **false-hit** and render
each other's positions, the worst failure mode a cache has. (2) **incomplete key** — decode also depends on
the `PipelineConfig` and on `draw.immediateData` (`currentPnMtx`, per-attribute `arrayStart`); neither was
hashed. The fix builds real `ArrayRange`s and folds the per-frame `frame.storage` digest, the config and the
immediate data into the key, with `memcmp` as the authority on the vertex bytes. Every hit rate taken before
this fix is void.

**Re-measured, sound, same scene (frames 1080–1200, ~165 draws/frame, 71 programs):**

| build | decode | hash + copy | total | per frame |
|---|---:|---:|---:|---:|
| cache OFF | 474.3 ms | — | 474.3 ms | **3.95 ms** |
| cache ON | 382.9 ms | 177.1 ms | 560.0 ms | **4.67 ms** |
| cache OFF (heavier window) | 773.4 ms | — | 773.4 ms | **6.45 ms** |
| cache ON (same window) | 344.3 ms | 235.8 ms | 580.1 ms | **4.83 ms** |

Hit rate **74–76%**, so decode work roughly halves. But the whole vertex path is only **4–6 ms of a ~130 ms
frame in Vita3K**, smaller than the noise, and on a faster host the hash+copy eats the win. Wall-clock A/B
was inconclusive by construction (171–504 ms for the same configuration); timing the cache internally is
what gives a low-noise number. Also: 20k–47k requests per window exceed `kVertexCacheSourceMax = 32768` and
are never cached, and evictions roughly equal misses — the working set exceeds the 12 MiB budget here.

**Why it stays off.** Vita3K runs guest ARM on a fast x86-64 host, so it **understates** CPU-bound guest work
by about an order of magnitude. DuskOnVita's 66 ms was measured on a **real Vita 1000**; if it transfers, this
cache is worth 15–45 ms/frame there and should be turned on. That is a hardware decision, which is why the
code is kept correct behind one constant. The general lesson: **in this emulator, measure the component, not
the frame.** A frame timer cannot resolve 1 ms when the noise is ±100 ms, and host/guest cost ratios do not
transfer.

**Correction: the intermittent core dump is a guest abort, not an unrelated fault.** Two runs died with
`Undefined instruction at 0x8227A58E` and a core dump, first written off here as "an unrelated guest fault,
reproducible with the cache compiled out". The reproducibility was true; the classification was not.
`0x8227A58E` is **inside our own image** (`.text` spans `0x81000040`..`0x822879D8`) and resolves to
**`_kill_r`**, newlib's syscall wrapper — the guest raising a signal against itself, i.e. `abort()` from an
assert or fatal path. `Trace/breakpoint trap` on the host is the emulator tearing down after that. It is
**not** the `0xBF18265F` failure: the crashed run's `dvd_trace.txt` ends with successful `JKRExpHeap::create`
calls and 7.5 MiB free. What is missing is the reason — `boot.log` was empty because the fatal path does not
flush. Do not classify a `Trace/breakpoint trap` as an emulator fault without resolving the address first;
one `addr2line` would have saved this correction.

### 7.10 The abort now names itself (2026-11-02)

Three things were wrong, each found by looking: **every reachable abort site was silent** (`PPCHalt`,
`OSSwitchStack`/`OSSwitchFiber` are a bare `abort()`, and `ConfigVarBase::markRegistered()` aborts on a double
register with no message); **no log had a critical line** (all 10 surviving logs returned 0 for
`|C||fatal|assert|abort|panic`); and **`boot.log` was empty** because the fatal path does not flush.

What was added:

- `vita/src/crash_record.cpp` — `__wrap_abort()` catches **every** `abort()` via `-Wl,--wrap=abort`, so
  dusklight needs no edits and the "behaviour comes from the decompilation" posture holds. It writes the
  context note, the caller address resolved to a symbol, and a SIGABRT dump, flushed line by line, to
  `ux0:data/tpvita/crash.log` (previous run kept as `crash.log.1`). The file is opened lazily, so a clean run
  leaves nothing.
- `vita/src/crash_symbols.cpp` + `tools/map_symbols.py` — a symbol table, so naming an address needs no
  filesystem access and no allocation on the fatal path. The first version embedded it in the image and was
  wrong twice; §7.11 has the fix.
- `tests/host/crash/` — 19 assertions against the real generated table.

**Two honest limits.** `assert()` is compiled out (`NDEBUG=1`, and the binary contains zero `assert`
references), so `__wrap___assert_func` is defensive only; enabling asserts in a release build of a game with
inherited asserts would trade one mystery for a new class of deaths. And `/proc/self/maps` is unavailable in
Vita3K, so the load base is not recorded — it did not matter, because the emulator maps the ELF at its link
address.

**When it fires:** `crash.log` names the aborting function, which is the whole answer for the four silent
sites. `PPCHalt` or `OSSwitchFiber` means a stub this port has not implemented;
`ConfigVarBase::registerConfigVar` means a double registration, a real bug in the config system rather than a
port defect. Fix the caller, not the wrapper.

### 7.11 The recorder named the wrong function, and the fix (2026-11-03)

§7.10 shipped and then lied on its first real crash: `abort_caller=0x81c7f805 borealis::log::file_descriptor()`.
That function is a one-line atomic load at `0x81c7f3d8`, 0x10 bytes long; it cannot abort. `addr2line`
against the real ELF put the site in `borealis::log::detail::write_fatal()` (the `write_bootstrap_locked`
branch, immediately before `std::abort()`). The finding was real and useful — the death is a
`LogLevel::Fatal` from borealis — but the name was wrong, and **a wrong name is worse than no name** because
it sends the reader to innocent code.

**The first diagnosis was also wrong**: "the table is one build stale by construction". Measurement killed it
— across two consecutive tables, **0 of 34,572 symbols changed address** and the ELF timestamp matched.

**The two real defects, both in the generator.** (1) **It threw away 43.8% of the table**:
`tools/map_symbols.py` rejected any name containing a space, and C++ demangled names contain spaces *and*
commas, so 31,439 of 71,787 parsed rows were dropped — `write_fatal` was not in the table at all, so the
nearest *surviving* symbol was reported. (2) **Every size was 0**: ld `-Map` symbol lines carry no size
column, so the "is this address inside this symbol" check could never fire — dead code that looked like
protection. `nm -S --defined-only -C` supplies both, and was available all along.

**Why the table is a file now.** A complete text table is **4.2 MiB** and `.text`+`.rodata` has only
**118 KiB** of slack before the data segment; the old table fit at 1.69 MiB only *because* it had discarded
43.8% of the symbols. It now ships as `app0:data/tpvita/crash_symbols.txt` (5.16 MB, 61,774 symbols), opened
only while dying, generated from the same ELF that ships — which removes the staleness class of bug. The
generator writes **real tabs and newlines**; the C-string-literal form silently produced a table the resolver
read as one malformed line.

**The check that makes a name trustworthy.** The table records the address of
`tpv_crash_table_anchor`; validity is that address matching the live one, otherwise the recorder prints
addresses only and says so. It ran on first boot and **failed on a correct table**: off by exactly 1, the
ARM **Thumb bit** (a function pointer has bit 0 set; the ELF symbol value has it clear). Both are normalised
before comparing. This is the argument for checking on every boot — a check you can only run when something
has already gone wrong cannot be validated.

**Verified end to end in Vita3K.** Every boot logs `crash symbols: table matches this build (anchor
0x8108f6f0); crash logs will name`, and a deliberate abort (a permanent opt-in trigger via
`ux0:data/tpvita/selftest-abort`, which deletes itself) produced `abort_caller=0x81009bab main`, where `main`
really does span `0x81008560`+`0x1814` = `0x81009d74`. The specific regression is pinned in the host test: an
address inside `write_fatal` resolves to `write_fatal`, and an address past the end of `file_descriptor()`
resolves to the *next* symbol. The tests read addresses out of the table rather than hardcoding them,
because hardcoded addresses test the build rather than the resolver.

**The lesson.** The recorder was built to remove an unknown and instead introduced a confident wrong answer,
which is strictly worse. Three things would each have caught it: assert on the artefact (43.8% of rows
dropped is visible in a row count), use a source that carries the field you are checking (sizes), and make
the tool state its own reliability. Only the third was in the original design, and a bug one layer down
defeated it.

### 7.12 Three-port frame comparison: the pixel diff is not yet possible, and the number that would be quoted is meaningless (2026-11-12)

**Superseded in part by §7.12c, which produced the same-scene pair.** Read §7.12c for the outcome; this
section is kept for the failure mode, which is the instructive part.

| port | code | runnable here | frames available |
|---|---|---|---|
| ours (`tp-vita`) | yes | yes (`build/tpv_vita-release.vpk`) | yes |
| capitanbarbacoa "Dusklight PSVita" | **no** (itch.io, closed) | yes (`Dusklight-1-1-0.vpk`) | yes (`nm_`, `sf_`) |
| DuskOnVita (`NathanKneT`) | yes | **not then** — no release and no VPK, so it needed a full VitaSDK source build. **v0.9.0 ships one: §7.16** | **none then** |

Two of three were runnable then; the third had no VPK, so no three-way comparison existed. (That changed
with §7.16.)

**The measurement that matters, and the trap it avoids.** Diffing frames from different scenes gives a
number that looks like evidence and is not. Measured on the 738x544 content region:

```
ours(r1488_gameplay_ordon) vs theirs(nm_12_gameplay_a) : 90.9% of pixels differ
theirs(nm_12_gameplay_a)   vs theirs(nm_14_gameplay_c) : 21.0% of pixels differ   <- same run
```

90 % is the scene change, not the renderer: **every cross-port pair fingerprints below 0.5**, while known
same-scene pairs score 0.88–1.00.

**Why the screens did not line up.** The shot labels lie: `nm_4_04_title.png` is **not** a title screen, it
is the file select — reading a filename as evidence is §7.8's trap again. START via the host harness does
not advance the title (`Return` and `c` both left the frame unchanged over 10–12 s waits).

**Geometry was believed not to be the blocker, and that was wrong — see §7.16.** The old claim was that
both ports letterbox to the same 738 px width; the measured DuskOnVita content box is **960 px**, so the
two pictures are scaled differently. `tools/compare_port_frames.py` still compares only the overlap and
reports geometry separately, so a viewport difference is never smeared into an image-error percentage.

**Tooling:** `compare_port_frames.py` refuses a pair below `--min-correlation` (default 0.85) and prints no
diff — a refusal is the correct result for a different-scene pair. Controls verified: different scenes →
refused (exit 1); same scene → measured (exit 0, 30.7 %); identical file → 0.0 %; a real same-screen UI pair
(`sf_5` vs `nm_4_04`) → r=0.977, 8.8 %. `--port-status` prints the port table so a report never implies a
three-way comparison that did not happen.

**Two startup faults found while doing this. Both are ours, not the renderer's.**

**(a) A `remove_all` that never returns.** An idle run never got past the vitaGL splash in 90 s:
`ux0:data/TwilitRealm/Dusklight/mods/.cache/dev.twilitrealm.luau` existed as a **directory**, and the log
showed an unbroken `remove_file ... Error code: 39 (Directory not empty)` loop.
[`loader.cpp:363`](../dusklight/src/dusk/mods/loader/loader.cpp:363) calls `fs::remove_all(m_cacheDir, ec)`
**once**, so `remove_all` itself loops on Vita/Vita3K instead of returning the error in `ec`. Removing the
directory let the app boot. **Not** the blank-frame symptom: only runs ≤90 s produced the 263-byte blanks.

**(b) A reproducible `JKRExpHeap` allocation abort at the attract loop — see §7.1.** Two consecutive idle
runs aborted, both recorders fresh and `symbols: table matches this build`:
`fatal.txt: JKRExpHeap.cpp:281 Aborting due to allocation failure!`, `crash.log:
abort_caller=0x81c81b0d borealis::log::detail::write_fatal`. The guest log stops mid-write (`Loading
Resource: demo38_wl_cut00_gp_1_o.bmd (`), so it dies while the attract loop streams demo resources
(`demo38_wl_cut01_gp_1_o.bck`, `_l.bck`, then that `.bmd`). §7.1 called this "unexplained" at "one run in
seven" against "14 consecutive clean runs"; here it was **2 of 2** on the then-current VPK. Not a rate
estimate (n=2), but the first reproduction on demand with a named caller — and those 14 were idle runs too,
so the difference is likely tree state. **Do not claim a title screen from that build** until the
allocation site is symbolised and its failing size printed, which `JKRExpHeap.cpp:281` does not log.

### 7.12c The file select WAS reached, and it is a valid same-screen pair with the third port (2026-11-12)

**Status: §7.12's central blocker is closed.** Both runnable ports have now been photographed on the same
screen — the file select — and the pair is geometrically the same screen, verified by measurement, not by
filenames.

**How the screen was finally reached.** §7.12 called it "transient, missed by a coarse sampler"; both
halves were true, and the fix was two changes:

1. **The sampler was photographing a hole.** Run `fs_` had 19 screenshots and still missed it — the last
   live-3D frame was at 16 s and the first menu frame at 25 s, so the transition sat in a 9-second gap with
   no screenshot in it. A coarse sampler does not merely miss a screen, it reports "the game never showed
   it". `waits_file_select.txt` now samples every 3 s through the whole window.
2. **The press count was wrong in both directions.** A single START at frame 300 did nothing: frames at
   20/23/26 s were **blank** (263-byte, `mode=1`), so frame 300 lands inside the boot→title transition and
   is discarded. Three presses after that window (390, 570, 750) got through and landed on the **file
   select** at `fs3_16`.

   **The lesson:** "press N times" and "press once" are both guesses about a state machine; only the
   blank-frame timestamps say when the title exists. Keep the blank frames — they are the timing evidence.

**The captured screen:** `tests/vita3k/screenshots/ours_file_select_20261112.png` (from `fs3_16_p_74s`) —
"Choose a Quest Log", three slots all reading `New Quest Log`, the selection frame on slot 1, and the `B` /
`Confirm A` bar on the parchment board.

> **The reference frame has since been lost, and re-capturing it did NOT succeed.** Our capture survives,
> but `sf_5_05_file_select.png` lived only in a transient work directory that a later run reset, and five
> re-capture attempts over two configs failed (live 3D only with `skipPreLaunchUI:true`; `hold Return` and
> `hold c` did not open the slot list; `th3_` reached a prelaunch PLAY screen but not the slots). The one
> attempt that changed the variable the others held constant, `th5_`, moved the picture to a static 736x544
> launch UI saved as `theirs_launchui_20261112.png` — **not** "Choose a Quest Log". The reading that a save
> plus `skipPreLaunchUI` makes their build skip the slot list is a **hypothesis, not a finding.** (The
> `m_Do_main.cpp:914` / `--dvd` explanation once written here was wrong and retracted the same session —
> trap 21.)
>
> The measurement below stands on the capture taken while the file existed, and **it is not reproducible
> now. Rule: a frame cited as evidence must be copied into `tests/vita3k/screenshots/` in the same session
> it is captured** — §7.12's "no longer reproducible" note is the same failure a month earlier.

**Same screen as `sf_5_05_file_select.png`, measured.** Comparison of the centre-column dark-run structure,
which is where a menu's layout lives:

| element (centre y) | ours | theirs | offset | height ours/theirs |
|---|---:|---:|---:|---:|
| slot 1 row | 189.5 | 191.0 | −1.5 | 30 / 29 |
| slot-1 lower bevel | 264.5 | 266.0 | −1.5 | 36 / 35 |
| slot 2 top | 306.0 | 306.5 | −0.5 | 29 / 28 |
| slot 2 row | 381.5 | 382.5 | −1.0 | 36 / 36 |
| slot 3 top | 421.5 | 422.5 | −1.0 | 28 / 28 |
| Confirm bar | 529.0 | 530.0 | −1.0 | 29 / 27 |

**Six of seven structural elements match at −1.5 … −0.5 px with height ratios 1.00–1.07.** Each image has
exactly one unmatched 20-px element, 398 px from the slot-1 row — the animated selection highlight, on a
different slot in each capture. Identical layout, one moving cursor.

**Do not quote a pixel-difference percentage for this pair.** Measured, it is meaningless: 59.8 % at the
best alignment, 63.9 % after a scale search. That is not a rendering defect — it is one animated highlighted
row plus sub-pixel text edges: on a 2D screen of ~50k colours, a 1-px offset re-lights most glyph edges and
the comparison counts each as an error. The structural measurement above is the evidence; the percentage is
not.

**The detector was right to refuse, and it was not "fixed" by loosening it.** `compare_port_frames.py`
refused this pair at correlation +0.538 against its 0.85 bar:

```
verified SAME screen  ours(file select) vs sf_5_05(file select)   +0.538
verified SAME screen  ours(name screen) vs nm_5(name screen)      +0.372  (nm_5 not even top-4)
KNOWN DIFFERENT       ours(attract loop) vs sf_5_05(file select)  +0.533
```

A same-screen pair at 0.538 and a different-scene pair at 0.533 means **no threshold separates them**: the
32x32 global luminance fingerprint is dominated by the shared parchment board and the letterbox edges, so
every 2D menu in this game fingerprints alike. Gradient, high-pass, row-profile and bright-fraction
fingerprints were each tried, and each ranked a *title screen* above the true file select; none shipped.
The tool keeps its strict bar and gains a required escape hatch instead: `--assert-same-screen "<reason>"`,
echoed into the output and `--json` as `asserted_same_screen`, with the result labelled `scene identity
asserted` — the pixels are computed, the identity is the operator's claim. A refusal without the flag is
unchanged (exit 1), so the guard still catches the accident it was built for.

**What this does and does not establish.**

- **Established:** both ports render this screen and their menu layouts agree to about one pixel — the
  geometry half of §7.12's open question, and it needed no renderer change.
- **NOT established:** which port renders *better*. The pair differs in the animated highlight and the
  button glyphs by design, so there is no like-for-like pixel claim here. The §7.4b fixes (min-filter
  table, light normalisation) still have no pixel evidence attached.
- **Still missing:** DuskOnVita's frames — it publishes no VPK, so the comparison stays two ports.

## 7.20 What to implement for performance, in order, with what is already spent (2026-11-16)

**This is the entry point to §7.13–§7.19.** Each of those sections exists to settle one line of the tables
below, and none of them needs to be read first.

Asked directly, so this is the ranked answer grounded in measurements already in this document. **Most of the
obvious levers are already spent or already closed**, and saying so first stops the next session from
re-opening them:

| lever | state | evidence |
|---|---|---|
| clocks 333 -> 444 MHz | **already done** | `vita/src/main.cpp:68-71` sets ARM 444 / bus 222 / GPU 222 / xbar 166. Not a lever, it is the configuration all our numbers were taken in |
| draw batching | **closed** | 442 draws reach only 377 calls = 1.17x, and two earlier surveys over-counted it (§7.3c) |
| vertex decode cache | **built and kept, gain unproven** | 74 % hit rate, correct, halves decode work — and still not measurable in Vita3K (§7.9). It is the base Rank 2 extends, not a win already banked |
| code layout / hot ordering | **closed** | worth ~0.05 % of a frame; the cheap version made the hot veneer count worse (§7.18 → §7.19 → §7.19b → §7.19c) |
| direct GXM backend | **wrong lever first** | 1.11x Amdahl, and the most code of any option (§7.13 evidence, §7.14 model) |
| 4th core / affinity | **not yet, and not first** | mechanism built and verified in Vita3K, nothing pinned by default, no gain claimed (§7.23, §7.24) |

### Rank 1 -- a GX worker thread plus frame overlap. The biggest lever, and we have none of it.

Our replay runs **single-threaded**: no worker, no overlap. The sibling port measures threading plus
overlap at **20.5 -> 25.9 FPS (+26 %) on console at 75 %**, and it composes with everything else. The v61
profile says why: vertex preparation (42.9 %) and GX decode (20.1 %) are **63 % of the frame**, and both
are pure CPU that need not block the main thread.

The work: move `vita_gl_replay`'s decode-and-submit onto a second thread, double-buffer the command/vertex
arena, and let the main thread start the next frame's simulation while the worker drains. This is the
"~2.9x" row in §7.14's Amdahl table, and unlike GXM it deletes no functionality.

**Both prerequisites are already solved:** the heap is sane (§7.15 reclaimed 10.79 MiB, so a second stack
and arena fit), and `std::thread` works because pthread is linked properly (the
`--undefined=pthread_cancel` block in `CMakeLists.txt`). **Read §7.1's abort history before touching
threading** — thread-local allocation failures were the original symptom.

### Rank 2 -- resident / static geometry. Second biggest, and mostly a memory question.

Vertex preparation is the largest single component of the frame at **42.9 %** (§7.13's v61 profile). The
sibling port's `--vita-gxm-resident` keeps decoded vertices resident instead of re-decoding per frame, and
its `+6.2 %` from GX worker speed-ups stacks on that. §7.14's Amdahl row: resident/packed geometry is worth
**more than the backend and more than threading alone** (vertex prep −75 % gives 1.72x on its own).

The cost is **memory, not risk**: resident geometry trades our reclaimed heap for lookups. That is why Rank 1
comes first — it makes the frame cheaper before we spend 100 MB.

§7.9's vertex cache is the partial version and already works: **74 % hit rate**, correct, and it halves
decode work. Extending it from "cache the decode" to "keep the decoded meshes" is the incremental path, and
§7.21's measurement (decode 36.9 %) says how much that step is worth.

### Rank 3 -- GXM for the main pass only, keeping vitaGL for EFB copies. The honest hybrid.

The backend is worth **1.11x** and is the most expensive lever, so do it last or not at all (§7.13/§7.14).
It pays only in some scenes: **+18.7 % / +19.9 %** on worker-bound scenes, **−3.9 %** where the GPU binds
first. And their GXM backend still cannot do off-screen passes or EFB copies (shadows, heat haze, minimap),
which our vitaGL path already does correctly (§7.6).

If it is ever done, it is §7.13's second hybrid: GXM for the main pass, vitaGL for the EFB-copy and
off-screen passes. **Nobody has measured that, including them.** Do not start here.

### What is genuinely free, and worth doing before any of the above

- **A CPU profile of our own route.** Every percentage above is borrowed from another port. Both items
  once listed here are now done: the port has its own phase split (§7.21, refined by §7.25), and §7.14's
  stale "requests no clock change" sentence is corrected (`main.cpp:68` sets 444 MHz). What remains free
  is the one thing no profile supplies — a **console** frame time.

### The uncomfortable half of the answer

Ranks 1-2 are worth roughly **1.7x-2.9x** on the sibling port at 444 MHz, but our measured anchor is
**6.34 FPS in the house / 7.39 outside** (v61-equivalent, single core) against **12-28 FPS** for other
ports on the same class of hardware. That gap is bigger than any single lever, so the first question is
not "what do I implement" but **"where does our frame actually go?"** — unanswerable from here, because
Vita3K understates CPU-bound guest work by roughly an order of magnitude (§7.8).

**Recommendation: get a console.** One hardware profile turns this ranked list from inference into a work
order. Everything else here is already at the limit of what the emulator can honestly tell us.

### 7.20a The evidence behind each row, in its original order

Each subsection below settles exactly one row of §7.20 and keeps its number, so `§7.13`–`§7.19c` stay
citable from `PLAN.md`, `tools/compare_port_frames.py` and elsewhere. Read one only when its row is the one
you are acting on.

#### Evidence — 7.13 vitaGL vs GXM vs hybrid: what the numbers actually say (2026-11-12)

DuskOnVita is the only port shipping **both** backends, so it is the only source of a same-scene,
same-console A/B. Everything below is quoted from its `docs/benchmarks.csv` and `docs/PERFORMANCE.md` (clone
at `/tmp/DuskOnVita`). **None of it was measured on this port**; §7.14 does the arithmetic.

**The direct A/B** (build g2c, PS Vita 1000, 444 MHz, 23 Oct):

| Scene | vitaGL | GXM + G2 | delta |
|---|---:|---:|---:|
| Link's house | 20.24 | 19.45 | **−3.9 %** |
| Ordon, outside the house | 22.94 | 27.23 | **+18.7 %** |
| Faron fight | 11.71 | 14.04 | **+19.9 %** |

**The sign flips with the scene.** Link's house is *GPU-bound at full resolution*, so a cheaper CPU-side
backend buys nothing and GXM's submission costs 4 %; the two scenes gaining ~19 % are limited by the GX
worker or the main thread. **And it is not a pure backend swap:** `g2c-gxm` carries G2 (resident geometry,
packed 8/16-bit vertex formats, native quads/strips/fans), there is **no published "GXM without G2" run**, so
the backend's own share of that +19 % is unmeasured.

**Why the ceiling is ~20 %.** The GX worker's 37.9 ms per frame (g2c, Link's house):

| part | ms | share |
|---|---:|---:|
| **backend draws** | **10.9** | **28.8 %** |
| pipeline lookup | 8.2 | 21.6 % |
| XF: matrices, lights | 6.0 | 15.8 % |
| BP: TEV, blend, textures | 6.0 | 15.8 % |
| draw parsing | 2.9 | 7.7 % |
| CP: vertex arrays | 2.3 | 6.1 % |
| draw setup, command loop, static lists | 1.6 | 4.2 % |

A swap touches only the **10.9 ms** of backend draws, so even making them free cannot exceed about a quarter
of worker time — hence ~19 % on worker-bound scenes and negative where the GPU binds first. **The backend is
also not where the frame goes:** *vitaGL calls* are **16.2 %** of the v61 frame against 42.9 % for vertex
preparation and 20.1 % for GX decode (§7.14 prints that profile). The renderer is the **third-order** lever.

**What each non-renderer lever was worth** (Ordon village centre, 10 Nov, one thing added at a time):

| change | FPS | vs control |
|---|---:|---:|
| control (every new speed-up off) | 12.29 | — |
| GX worker speed-ups only | 13.05 | +6.2 % |
| + direct uniforms + actor fast paths | 13.87 | +12.9 % |
| + Performance (picture-only, opt-in) | 15.60 | +26.9 % |

Frame overlap alone, console, Ordon at 75 %: **20.5 → 25.9 FPS (+26 %)**. Clocks 333 → 444 MHz is ~1.33× on
paper. Both are larger than the backend swap, and they compose.

**Hybrid means two different things, and only one is interesting.** (1) *Both backends present, selectable at
run time* is what DuskOnVita does: cost is one function-pointer table, value is a fallback when one backend
cannot start (their GXM writes `gfx_init_failure` and exits if `sceGxmProgramCheck` or a pool allocation
fails) — robustness, not performance. (2) *One scene drawn by both, split by pass* is the only hybrid with a
performance story, and it comes out of their gap list: their GXM backend does **not** yet do off-screen
passes or EFB copies — shadows, heat haze, the minimap — which are exactly the paths vitaGL already
implements correctly here (§7.6: 11,338 resolve ops, ~11/frame, all reaching `draw_quad`). Such a hybrid
would run two GL contexts' worth of state on a 128 MiB GPU budget with no measured data behind it. **No one
has measured it.**

**What this predicts for `tp-vita`, and it is a prediction.** **All of the above transfers from another
codebase; no hardware run of this port has ever happened.** The closest anchor is **v61: 6.34 FPS in Link's
house, 7.39 outside**, at 333 MHz on one core with every draw — not the 12–28 FPS the other port reports,
because none of the levers that got it there exist here. This port requests 444 MHz
(`vita/src/main.cpp:68-71`), so the anchor understates our headroom. §7.6's 151.94 ms/frame is a Vita3K
number and says nothing about a Cortex-A9.

##### 7.13.1 What "G2" means, and a contradiction in their own docs (2026-11-12)

**"G2" is not a switch.** It is the **third build stage of the GXM backend** (`docs/ARCHITECTURE.md`): **G0**
the backend table and per-frame draw digest, **G1** the SceGxm backend itself, **G2** the three optimisation
switches below — all GXM-only, all **default `off`** in the options table:

| switch | values | default | what it does |
|---|---|---|---|
| `--vita-gxm-resident` | on/off | **off** | certified geometry and static-list indices stay in a GPU arena instead of being copied every frame |
| `--vita-gxm-compact` | off/on/colors | **off** | integer positions, normals and texture coords keep their GX format, scaled exactly in the vertex shader; `colors` also sends RGBA8 colours as bytes |
| `--vita-gxm-primitives` | on/off | **off** | quads, strips and fans drawn natively, without index lists (patch `aurora/0008`) |

**They are GXM-specific in implementation only.** Each removes a copy, a conversion or an index list — the
same three things a vitaGL port could stop doing. That is the transferable idea; the flags are not portable.

**The contradiction resolves.** The README says "GXM + G2" while the options table defaults all three to
`off`: the **play profile** (`main_vita.cpp:89`) carries all three `on`, and a launch selecting **no**
renderer option gets it implicitly (`implicitProfile`), so a normal launch has them **on**; selecting **any**
renderer option falls back to the table defaults, **off**. "G2 off" is the *explicit-option* state. The
`g2c-gxm` rows do not record which case they were, so **the +18.7 % / +19.9 % figures may or may not include
G2** — a gap in their record, not a conclusion here.

**Where the backend's own share IS separable, and it is small.** Two later GXM additions carry console
numbers (`main_vita.cpp:126-128`): the pipeline memo took the worker's pipeline step 10.7→5.1 ms in Ordon
centre and 13.6→3.7 ms in Hyrule Field, and direct default-uniform writes took the **backend step
24.0→23.1 ms — about 1 ms/frame**. That ~1 ms on a 24 ms step is the resolution a pure backend
optimisation has, consistent with §7.13's ceiling.

#### Evidence — 7.14 Which backend would theoretically be faster, and how much (2026-11-12)

**A model, not a measurement.** Every number is tagged as measured or assumed so it can be attacked. The
measurements it uses live in §7.13 and are printed there; this section only does arithmetic with them.

**Short answer: direct GXM, by roughly 1.1x** — only on scenes whose bottleneck is the GX worker, and
*slower* where the GPU binds first. Switching backend is the **third-largest** lever, behind threading
and the vertex path.

**Why: the frame does not spend its time in the backend.** Measured, v61 on the console, one core,
333 MHz, 154 ms/frame (`DuskOnVita docs/PERFORMANCE.md`) — the canonical copy of this table:

| component | ms | share | what a backend swap can do |
|---|---:|---:|---|
| vertex preparation | 66 | 42.9 % | **nothing** — happens before the backend |
| GX command decode | 31 | 20.1 % | **nothing** — happens before the backend |
| **vitaGL calls** | **25** | **16.2 %** | this is the whole target |
| J3D draw building | 20 | 13.0 % | **nothing** |
| game simulation | 12 | 7.8 % | **nothing** |

Even making the GL layer **free** caps the win at 1.19x. The Amdahl rows below use measured components
with **assumed** removal fractions — only the 154 ms total and the split are measured:

| change | frame | speedup |
|---|---:|---:|
| backend only (vitaGL calls −60 %, an **estimate**) | 139.0 ms | **1.11x** |
| + resident/packed geometry (vertex prep −75 %, assumed) | 89.5 ms | **1.72x** |
| + GX thread and frame overlap (2 cores busy) | ~54 ms critical path | **~2.9x** |

The ordering does not depend on the assumptions: a layer that is 16 % of the frame cannot beat changes that
address 43 % and 20 % of it. **A second, independent ceiling agrees** (§7.13's GX-worker decomposition):
backend draws are 10.9 ms of a 37.9 ms worker = 28.8 %, so a completely free backend buys at most **~22 % of
frame time** if the worker is ~76 % of the frame.

**Which backend for `tp-vita`.** §7.13's A/B decides it: −3.9 % on a GPU-bound scene, +18.7 % and +19.9 % on
worker-bound ones, so "which is faster" is **scene-dependent by sign**, and §7.13's prediction section covers
what that means for this port's build. Two further reasons it is not the first lever: our GL layer is a
*smaller* share than 16 % (the 25 ms is the whole GL cost inside an already optimised pipeline, while our
replay thread also does decode, state caching, fog-range LUT rebuilds and shadow-list work), and our nearest
anchor — 6.34 FPS in the house, 7.39 outside — is *exactly* the single-core, stock-clock, every-draw
configuration this port ships in, so the gap to the other port's 12–28 FPS is almost entirely the 1.7x and
2.9x rows.

**Stated plainly:** a direct-GXM rewrite is worth ~**1.1x** and is the most expensive of the three levers,
because it means reimplementing the GL surface the replay path uses. A GX worker plus frame overlap is worth
**more** and touches far less code. If the goal is frames, **the backend is the wrong thing to rewrite first**.

**What would falsify this:** a run showing our per-frame `vitaGL` time is a much larger share than 16 %
(instrument the replay's GL calls the way §7.9 instrumented decode — checkable without a console); a
GXM-without-G2 benchmark, which does not exist (§7.13.1); or any hardware run at all.

#### Evidence — 7.15 The x20 Link heap was live on Vita, and is now x3 — 10.79 MiB back (2026-11-16)

**Trigger:** DuskOnVita's `1b6472c4` ("Crash fix: Link's own heaps are three times the original's size, not
twenty", patch `dusklight/0077`) describes a failure mode that matches ours, and the check found it live here.

**The defect, and a guard that read as "PC only" while being live on Vita.** `daAlink_c::setOriginalHeap`
multiplies Link's two heaps by **20** under `#if TARGET_PC`:

```cpp
u32 size = ROUND(i_size, 16);
#if TARGET_PC
    size *= 20;   // "prevent mods from crashing with higher-quality models"
#endif
```

**This tree defines `TARGET_PC=1` for the Vita build as well** (`cmake/GameABIConfig.cmake:7`). Link's
archive heap became `0xA2800 * 20 + 0xA0 = 0xCB20A0` = **12.70 MiB**, taken in one piece from the game heap
every time Link is created — a stage change, or the restart after a fall. Our own `dvd_trace.txt` had it
recorded all along and nobody connected the number:

```
JKRExpHeap: create: size=0xCB20A0 aligned=0xCB20A0 parent=gameHeap parentFree=0x14385B0
```

The lesson is §8 trap 16's, one layer up: **a platform guard is only real if the macro is not also defined
for your platform** — check the compile definitions, not the `#if`.

**Fix, and the proof.** `#if TARGET_VITA` now does `size *= 3` before the `#elif TARGET_PC`. Same run, same
harness, only the multiplier changed:

| | request | MiB |
|---|---:|---:|
| before | `0xCB20A0` | 12.70 |
| after | `0x1E78A0` | **1.90** |

Both decompose exactly as `base * N + 0xA0`: `0xA2800*20 + 0xA0` and `0xA2800*3 + 0xA0`. The shield heap
moved the same way, `0x7D000*3 = 0x177000`. **10.79 MiB reclaimed per Link creation.** No `fatal.txt`, no
`crash.log`, frames render normally (all five captures `738x544` at the expected bbox), and the host suites
are unchanged: e2e 91 scenes / 14,266 checks / 0 failed, texture 3,780/0, crash PASS, printf clean.

**Not proven:** that this was the §7.1b abort. Those runs died in the **attract loop** while streaming
demo resources, before Link exists, and the failure carried no size. This fix removes a real 12.70 MiB
single-block request that could strand a stage change or a post-fall restart; whether it retires the
attract-loop abort is **untested**, and the `0xBF18265F` corrupted-size case remains unexplained. Do not
write "the heap abort is fixed".

**Their v0.9.0 console numbers, for the record:**

PS Vita 1000, 13 Nov, default "Speed-ups: Original": Snowpeak Ruins 19 FPS, Kakariko 18–19, Ordon village
14 standing / 16 walking, Hyrule Field enemy areas 14.5, Palace of Twilight 14, Ordon widest view 10. With
"Performance": Ordon village mostly 30, centre 22.6–24.4, Forest Temple 17.5–26.2.

Also recorded by them and relevant here: **the minimap is not drawn in play**, and neither are Link's
real-time shadow, water, bloom, depth of field or heat haze — the same class of gaps as §7.4b's list.
Their known issue "some textures flicker" is still open, and Shader compilation stalls ~0.4 s per new
stage with no warm-up bundle shipped.

##### The §7.12 blocker is closed, and one class of comparison is now possible

§7.12 said a three-way image comparison could not be produced because DuskOnVita "publishes no release
and no VPK". That is no longer true: `DuskOnVita.vpk` (11,867,758 bytes, SHA-256
`14c67742…8ed6b3`, verified against the published digest) is downloadable. **It does not make the
perf comparison possible** — Vita3K cannot resolve frame rate (§7.8) — but it does make the
**same-scene pixel comparison** possible, which is the one §7.12 was blocked on.

**§7.16 narrows the last sentence**: the capture is now possible and has been done, but the two ports
render at different widths (theirs 960, ours 738), so a same-scene pair is a comparison of two render
resolutions, not a like-for-like quality check. What the release does give is a runnable third port
whose structure can be inspected.

---

#### Evidence — 7.16 DuskOnVita 0.9.0 runs here, and it does NOT letterbox — §7.12's geometry claim was wrong (2026-11-16)

v0.9.0 (2026-11-14) is their first release with a VPK, so the third port is runnable here at last. It
installs, boots and reaches live 3D gameplay in Vita3K. Receipts: `build_version: DuskOnVita 00.90 build
72d8bc7d (2026-11-14)`, `arm_mhz: 444`, `gpu_mhz: 222`, `game_main_enter`.

Setup, and three things that each cost a run:

- **Verify the VPK first.** 11,867,758 B, SHA-256 `14c67742…8ed6b3`, checked against the digest in the
  release notes before use.
- **A symlink at their disc path does not work.** They read `ux0:data/twilight-vita/`, and a symlink there
  gives `disc_search: ux0:data/twilight-vita/game.iso=no_image` because Vita3K does not resolve symlinks
  through the guest filesystem. Use a real copy of the ISO (1.4 GB, reflinked).
- `libshacccg.suprx` must be at `ur0:data/external/`, not only `ur0:data/` — same as §7.4b.
- The first run died with `Unhandled SIGSEGV at rip 0x0000708900aeb38d` / `Unhandled access to
  0x460000000`. That RIP is a **host** address, i.e. a Vita3K fault during their GXM start-up, and the
  next run with identical inputs went through. Per-run emulator flake, not a defect.

##### The measured finding: their picture is 960 wide, ours is 738

Content box from the captures, non-black span inside the 1280x800 window:

| port | content box (window coords) | width | height |
|---|---|---:|---:|
| DuskOnVita 0.9.0 | `(160,128)-(1119,671)` | **960** | 544 |
| tp-vita | `(271,128)-(1008,671)` | **738** | 544 |

Both start at the same `y` and both fill the Vita surface vertically. **Theirs fills the full 960 px;
ours is pillarboxed to 738 with 111 px bars each side** (271 = 160 + 111). Three of their four captures
agree on `960x544`; `dov090_4_04.png` reports `960x408` at `y=205`, which is a cutscene or a dark scene —
**this detector cannot tell a black bar from a black picture**, so no conclusion rests on that frame.

Quote `tools/compare_port_frames.py`'s own `_content_box` ("any non-zero channel"), never a re-measured
guess: an ad-hoc harness at a `max > 8` threshold reported `960x391` at `y=206` for the same frame,
because a louder threshold clips the near-black edge rows. If this document quotes a different box than
the tool computes, a later session cannot reproduce it.

**This corrects §7.12**, which said the geometry was "NOT the blocker, and that was checked" because
"both ports letterbox to the same 738 px width at the same x". That came from *source*
(`tests/gxm_state_test.cpp`'s `viewport(118,0,724,544)`) and from other ports' captures — never from a
DuskOnVita frame, because none existed then. **The shipped build does not use the viewport its own test
file states.** `KNOWN_GEOMETRY` now holds the measured box, and the `--port-status` note that they "ship
no VPK" is corrected.

**For any future diff:** our 738 px is genuinely *inside* their 960 px, so the intersection is
legitimately 738 px wide — but a viewport difference that large means the pictures are **scaled
differently**, not just offset. A pixel difference between them measures the resolution mismatch before
it measures either port.

##### What this does and does not unblock

- **Unblocked:** three of three ports produce frames here, and structural questions about their UI can be
  answered by looking at it.
- **NOT unblocked:** a relative-quality claim. The widths differ, so a same-scene pair differs first by
  that, and the scene must match too — they reach gameplay on their own schedule, ours needs the
  frame-counted injector (§7.12c).
- **Still not measurable:** performance. Vita3K's noise exceeds the differences (§7.8), and their
  `prof_frame_p50_us` of 33.257 ms is the emulator pacing to the 30 Hz tick, **not** a hardware frame time.

#### Evidence — 7.17 Celosia: a second Vita port with a patched vitaGL, and what is actually liftable (2026-11-16)

**A survey of someone else's numbers, none of them verified here.** Read it for the ideas worth lifting and
the tree you must not copy, not as evidence about this port.

[`HenryKun55/celosia`](https://github.com/HenryKun55/celosia) — GPL-3.0, 76 stars, created 2026-10-02,
last push 2026-11-15 — is *Shadow of the Colossus* (PS2) statically recompiled to C++ with PS2Recomp,
rendering through Metal on Apple Silicon and **OpenGL ES / vitaGL on the Vita**. It is a second worked
precedent for the static-recompilation route and the most detailed public record this project has found
of vitaGL behaviour on real hardware.

##### It patches vitaGL, and the base is verifiably our pin's child

`PS2Recomp/ps2xRuntime/platform/vita/vitagl/celosia.patch`: **2,131 lines, 16 files, 107 hunks**, its
additions prefixed `vglCelo*`. The base is not a comment — the patch's blob hash for `source/buffers.c`
(`9ef4257`) resolves to vitaGL **`92888a7e`, 2026-09-24**, and our `vdpm` pin is **`2bdbe89`,
2026-09-23**:

    git merge-base --is-ancestor 2bdbe89 92888a7e  ->  true
    git rev-list --count 2bdbe89..92888a7e          ->  1

**Our installed r1488 is the direct parent of their patch base.** Best possible alignment, and the patch
still does not apply: with `--fuzz=0` on a pristine `2bdbe89`, `buffers.c` fails outright and `gxm.c`
loses 2 of 12 hunks; on **its own declared base** `92888a7e` it still fails 3 hunks and reports "patch
unexpectedly ends in middle of line". **It is a published diff, not an applicable patch series** — read
it as a *reference for what to change and why*, not as a vendor drop.

##### Their measured wins, which are the part worth reading

Theirs, measured on their port, none verified here:

| Their switch / patch | What it fixes | Their number |
|---|---|---|
| `SOTC_VGL_CIRCULAR_KB=3072`, `_IMMEDIATE_KB=64` (from 32768/4096) | the defaults are grossly oversized; immediate mode is unused but was 4 MiB | **29 MB** of main-RAM + phycont pools back |
| `vglCeloOwnMips` (`SOTC_GL_OWN_MIPS`) | vitaGL **ignored** the texels of mip levels >= 1 and downscaled level 0 with `sceGxmTransferDownscale`, an async GPU transfer | correctness |
| `vglCeloTexImageSwizzled` | uploads in GXM Morton order instead of rows | texel locality |
| `SOTC_GL_KEEP_LAYOUT` (`vglCeloLeanDraw` bit 2) | every mesh-pool switch re-patched the vertex program | **~170 re-patches/frame** avoided |
| `celo_unif_copy` (`vglCeloLeanDraw` bit 0) | default uniform buffers copied via the faster path instead of `sceClibMemcpy` | 0.3–3 KB × ~1,500 draws/frame |
| `vglCeloDepthTiled` | depth/stencil in GXM's tiled layout | **26.2 → 10.1 MB** depth traffic/frame |
| `vglCeloUniformPool` | the uniform pool could come round onto uniforms the GPU had not read | ring hazard |
| `SOTC_GL_KEEP_TARGETS` | **Vita3K** looks textures up in its colour-surface cache by address + stride and keeps a freed surface, so a later texture put there drew the old picture | emulator-only |
| `SOTC_VGL_POOLS=console` | sizes vitaGL's pools as on a console inside Vita3K instead of from the emulator's larger free memory | testing honesty |
| `SOTC_GL_INFLIGHT87` | GXM's **16 MB parameter buffer** holds every scene in flight; 2–3 frames in flight can overflow it into partial renders | they measured "matched, GPU idle between frames", so it **stays off** |

**The 16 MB GXM parameter buffer is a hard structural bound on frames in flight**, independent of
anything §7.13–7.14 counted. It is a third renderer constraint beside bandwidth and draw calls, and
§7.14's model does not include it.

**Their most valuable result is a negative:** they built the vitaGL-to-GXM **hybrid** by patching vitaGL
itself, not by bolting a second backend beside it, and still do not ship it as the default. That agrees
with §7.13 (the backend is not where the frame goes) and §7.14 (the levers' order).

##### Tooling worth adopting, which does not depend on their patch

`tools/vita_hot_order.py` + `vita_hot_order.ld` (hottest functions first in `.text`, from Vita3K profiles);
`game/pgo/vita-pgo.tar.xz` (PGO profile data — we have never tried PGO); `vita_profile.py` / `vita3k.sh`
(their harness, same shape as ours); and `-DPS2X_VITA_FUNCTION_SECTIONS=OFF`, i.e. they kept the A/B control.

##### Do not copy their tree: it contains Sony binaries

`PS2Recomp/ps2xRuntime/vita/module/` holds **real Sony modules**, not stubs — `libGL.suprx` 1,325,945 B,
`libGLESv2.suprx` 1,995,561 B, `libIMGEGL.suprx` 97,629 B, `libgpu_es4_ext.suprx` 39,821 B,
`libpvrPSP2_WSEGL.suprx` 17,869 B. Redistributing those is the same class of problem as shipping
`libshacccg.suprx`. Take their **patch, tools and numbers**; take nothing from that directory, and do not
vendor the repo wholesale.

#### Evidence — 7.18 `vita_hot_order.py` exists now, and the flag that makes it work is not the obvious one (2026-11-16)

**A tool, with a verified mechanism and no measured win.** §7.19 asks whether it is worth running here, and
the answer is no; read this for the flag that works and the caveat about `-T` fragments.

Celosia's hot-code idea is worth having and does not need their patch, so it is now a skill tool:
`~/.roo/skills/vita-port/scripts/vita_hot_order.py`. It reads `<profile>:<elf>` pairs (Vita3K's
`<thread> <pc> <lr> <weight>` samples), attributes each PC with `nm -n -S`, normalises each profile so a
long run cannot outvote a short one, and writes a linker-script fragment listing the hottest functions
first.

**Verified here, not assumed:** the generator resolves PCs and orders by weight (a four-function fixture
heavy-to-light emitted `main, fn_b, fn_c, fn_a`, reproduced twice); `-Wl,-T,<fragment>` works, with the
symbols at offsets 0/4/8 in the requested order and `.rodata`/`.data`/`.bss` intact (36 sections);
`-Wl,--section-ordering-file` **does not** work — `output section '.text.<name>' must already exist` —
because GNU ld orders *output* sections, not per-function input sections (trap 26); and
`-Wl,--sort-section,name` reorders alphabetically, not by heat.

**Caveat before use on `tp-vita`:** a `-T` fragment can displace the default script's entry-point and
segment handling (on a bare test link the entry point came out `0x0`). Our VPK goes through
`vita-elf-create` and `vita-make-fself`, so the fragment must be checked against the whole packaging
chain, not just the ELF.

**What we still lack** to apply it here: `-ffunction-sections` is **not** enabled (our ELF has one
`.text` and zero `.text.*` sections), and nothing in `tests/vita3k/` captures a CPU profile. So this is a
prepared tool with a verified mechanism, not a measured win. Two prerequisites, both small: add
`-ffunction-sections` behind an option, and run Vita3K with its profiler on for a scripted route.

#### Evidence — 7.19 Whether hot-ordering buys anything HERE: the veneers are real, but only 47 are hot (2026-11-16)

§7.18 prepared the tool. This measures whether it is worth running, and the answer is narrower than the
premise. **Our `.text` is 18.55 MiB against a 16.00 MiB Thumb-2 `BL` reach**, so the constraint is real
and the binary is 2.55 MiB over it. `arm-vita-eabi-nm` finds **316 `_veneer` symbols**, i.e. the linker
genuinely had to stub 316 call sites.

**But a veneer is not evidence that a hot call is paying for it.** Classifying all 316 by resolved target:

| Class | Count | Hot? |
|---|---:|---|
| C++ runtime: exceptions, iostream, locale, chrono, filesystem | **156** | no |
| other libc (`rename`, `vsnprintf`, `atan`, `remainderf`, `__init_vita_heap`, `__sinit`) | 72 | mostly no |
| **libc inner loops** (`memcpy`, `memset`, `malloc`, `fwrite`, `strtol`, `fflush`, `fgets`) | **31** | **yes** |
| **libgcc** (`__aeabi_idiv`, `__aeabi_ldivmod`, `__aeabi_l2d`, `__aeabi_ul2d`, `__aeabi_d2ulz`) | **11** | **yes** |
| **`operator new` / `delete`** (`_Znwj`, `_ZdlPv`, `_Znaj`, `_ZdaPv`) | **5** | **yes** |

**So roughly 47 of 316 are on hot paths**, and they are the ones that hurt: allocation, `memcpy`, integer
division and float conversion are called from inside inner loops.

**The mechanism is not "hot code is far from libc".** Measured: `memcpy` is at `0x82273cb8`, i.e. **18.45
MiB into `.text`** — the very end. Every call site in the **first 2.45 MiB** is out of range of it. The
veneers cluster around `0x813f8xxx` (≈4.0 MiB in), where code crossing the limit begins.

**So the suspected fix was narrower than a profile-driven hot set:** move the ~47 hot libc/libgcc/
new-delete targets from the end of `.text` to the **start**, put them in reach of the whole 18.55 MiB
(18.55 < 2 × 16), and drop those veneers with no profile at all — a link-order fix for a few known
libraries, not a hot-code problem.

**What is NOT claimed:** that removing a veneer is worth a measurable frame time. A veneer is one extra
branch through a stub plus an extra instruction fetch — plausibly a few cycles per call on a Cortex-A9
with a small BTB, so 47 sites in inner loops is a real but small effect. **Vita3K cannot resolve it**
(§7.8), so measure it on hardware or do not claim it.

**Cheapest experiment:** ~~order the hot libraries first~~ — **DONE AND IT FAILED, §7.19b**. The only
remaining option is function-granular: `-ffunction-sections` plus a CPU profile through
`vita_hot_order.py` (§7.18).

#### Evidence — 7.19b Experiment 1 was run and it FAILED: moving libc first made the hot veneers worse (2026-11-16)

**A failed experiment, kept so it is not repeated.** §7.19 predicted that moving the hot
libc/libgcc/new-delete code to the front of `.text` would remove roughly 47 veneers **without any profile**.
Tested on the real binary; it is **wrong** (trap 28).

**Method, a controlled A/B.** The baseline ELF was saved, then relinked from the *identical* object files by
replaying `build/CMakeFiles/tpv_vita.dir/link.txt` with one fragment inserted:

    SECTIONS { .text.hotlibs : {
        *libc.a:*(.text .text.*)  *libgcc.a:*(.text .text.*)
        *libsupc++.a:*(.text .text.*)  *libstdc++.a:*(.text .text.*)  *libm.a:*(.text .text.*)
    } }
    INSERT BEFORE .text;

`INSERT BEFORE` was chosen over §7.18's plain `-T` fragment because it merges with the default script instead
of replacing it, and it worked: `.text.hotlibs` appeared at `0x81000010`, before `.text` at `0x81099580`,
with 4,921 functions moved into it.

**Result: worse.**

| | total `_veneer` | **hot** veneers | cold veneers |
|---|---:|---:|---:|
| baseline | 316 | **58** | 258 |
| libc-first | 310 | **90** | 220 |

The total fell by 6 but the number that matters **rose by 32**. Only `_ZdlPv` and `__aeabi_d2ulz` were
removed; `_ZnwjRKSt9nothrow_t`, `__aeabi_d2lz`, `__aeabi_f2lz`, `__aeabi_uidiv`, `calloc`, `realloc`,
`sprintf` and `strcpy` were added.

**Why: `libc.a` is not a pile of leaf functions.** It is mostly stdio, locale, time and filesystem code, so
moving the whole archive forward put that bulk *between* the game code and where `memcpy`/`malloc` had been —
and those two did not move at all (still ~18.4 MiB out, still out of range of the first 2.4 MiB).

**Killed:** §7.19's claim that this needs no profile and no `-ffunction-sections`; it moves 4,921 functions to
reach perhaps 40. **Not killed:** the constraint (`.text` 18.55 MiB against a 16.00 MiB reach). The next step
is function-granular: `-ffunction-sections`, a CPU profile, and `vita_hot_order.py` naming the ~40 targets
individually. **No source change was made** — the build was restored and verified (316 veneers, `memcpy` back
at `0x82273cb9`).

#### Evidence — 7.19c Is any of this worth a frame? No — the arithmetic says ~0.05 % (2026-11-16)

**The verdict, and the end of this thread.** The constraint is real and the cheap fix failed (§7.19b). This
prices what remains, so nobody spends a day on it. A veneer costs **one extra branch** (caller `BL` -> stub
-> `B` -> target) plus one extra instruction fetch. At 444 MHz a cycle is **2.25 ns**, and a 30 Hz frame is
**33,333 us**:

| cost/call | 1,000 calls/frame | 10,000 | 100,000 |
|---|---:|---:|---:|
| 2 cycles (4.5 ns) | 4.5 us (0.01 %) | 45 us (0.14 %) | 450 us (1.35 %) |
| 4 cycles (9.0 ns) | 9.0 us (0.03 %) | 90 us (0.27 %) | 901 us (2.70 %) |
| 10 cycles (22.5 ns) | 22.5 us (0.07 %) | 225 us (0.68 %) | 2,252 us (6.76 %) |

~40 hot veneers, each hit ~50 times a frame, at ~4 cycles: **18 us, i.e. 0.05 % of the frame.** Even the
absurd ceiling — 100,000 veneered calls every frame at 10 cycles — is 6.8 %.

**So hot-ordering has no measurable value here.** The sibling port's levers were 18–20 % for the backend and
up to 40 % for non-renderer work; 0.05 % is not in that conversation, and it sits far below the ~20 % noise
floor — which is why Vita3K could never have shown it (§7.8). What it was worth instead: a **verified
mechanism** for a port that needs it (§7.18), since it pays where a hot set is far from its dependencies —
not our case, with 258 of 316 veneers cold C++ runtime — and a **closed question with evidence**, so a future
session reading §7.17's enthusiasm does not retry it.

**Do not spend more time on code layout here.** If the frame budget matters, §11's answer stands: hardware.

### 7.21 Where OUR frame actually goes, measured — and it vindicates Rank 1 (2026-11-16)

Every percentage this port had quoted about its own frame was **borrowed** from another port: §7.14's
"vertex prep 42.9 %, GX decode 20.1 %" came from a Wii/PS2 profile. It is now measured.

**Instrumentation** (`vita_gl_replay.cpp`): five disjoint phases per frame over the same 120-frame window
the existing probe reports, plus a breakdown of the remainder. The boundaries follow *what could move to
another thread*, because that is the decision the numbers inform:

| phase | what it covers | can it leave the main thread? |
|---|---|---|
| `decode` | GX vertex decode / line expansion into the scratch buffer | **yes** -- pure CPU, no GL |
| `submit` | the `glDraw*` calls (`submit_geometry`) | no, GL thread |
| `pass` | program/uniform/texture binds, fog-range LUT upload | mostly yes |
| `resolve` | EFB copies | no |
| `other` | remainder of `replay()`: setup, clear, per-op binds | -- |

The five sum to 100.01 % over 9 gameplay windows, which is the check that the bookkeeping closes.

#### The measurement (9 steady gameplay windows, frames 600-1680, 148-272 draws)

| phase | mean | sd | min | max |
|---|---:|---:|---:|---:|
| **decode** | **36.9 %** | 3.7 | 27.9 | 39.6 |
| submit | 14.7 % | 1.7 | 10.2 | 15.6 |
| **pass** | **38.4 %** | 6.4 | 34.6 | 55.1 |
| resolve | 1.8 % | 0.3 | 1.2 | 2.2 |
| other | 8.3 % | 1.3 | 5.5 | 9.8 |

`other` decomposed per frame: **setup 0.10 %, clear 0.79 %, tail 0.38 %.** So `other` is *not* per-frame
overhead hiding the truth -- it is genuinely small, and the four draw phases really are the frame.

#### What this says, and it confirms §7.20 rather than overturning it

1. **decode + submit + pass = 89.9 %** of a gameplay frame, and every one of those three can move off the
   critical path (decode entirely, submit is GL-thread but can be overlapped, pass mostly). **This is the
   measured justification for Rank 1: a GX worker + frame overlap has ~90 % of the frame to work with**,
   not the 23.6 % an earlier read of mine suggested.
2. **decode alone is 36.9 %**, within noise of the borrowed "vertex preparation 42.9 %". The sibling port's
   split generalised. **Rank 2 (resident/static geometry) has a real target**: the largest single phase.
   §7.9's vertex cache already halves it at 74 % hit rate, so keep decoded meshes rather than build a new
   decoder.
3. **`pass` at 38.4 % is the largest phase and was not in the plan at all.** It is binds and the fog-range
   LUT — per-draw GL state work — the *third* lever §7.20's ranking missed: fewer state changes per draw. It
   is also what the §7.3c batching survey measured from another angle, so its evidence is reusable even
   though batching is closed. **Caveat added after §7.25: this is gameplay with the worker off.** On the
   synthetic 393-draw benchmark `pass` is 2.1 % and `submit` is 85 %. Different scenes — and the 56–72 %
   §7.22 attributed to `pass` was the decode hand-off booked into an enclosing span.

#### The mistake that produced a wrong answer first, recorded deliberately

An earlier pass reported **decode 3.3 %, other 59.7 %**, on which a whole section declared Rank 2 dead. It
was the **wrong scene**: the modal frame had 240 draws but was a *menu/loading* composition, and the run's
gameplay windows were classed as "huge" outliers and excluded. Re-cutting the same log by frame *range*
gave the table above. This is §7.8's lesson repeated: a population chosen by one threshold (`draws == mode`)
is not the population you meant (playable gameplay). When a phase split decides a work order, state **which
frames** were averaged and check the split against the frame and draw counts first.

**What is still not claimed:** these are emulator ratios, not console ratios. Vita3K runs guest ARM far
faster than a Cortex-A9 on some paths, and the 91.6 ms/frame mean here is emulator-paced. The *shares* are
the useful output and the best evidence available without hardware. §11's conclusion is unchanged: a console
profile is what converts this into a work order.

### 7.22 Rank 1, built and measured: the overlap worked, but per-draw hand-off made it 19 % slower (2026-11-17 — superseded by §7.25)

**Read §7.25 before acting on this section.** The headline number below (19 % *slower*) came from the
per-draw hand-off, not from the idea; with a coarse release the same worker is a **3 % WIN**. The section is
kept because the design reasons and the correctness proof still hold.

§7.20 ranked a GX worker plus frame overlap first, and §7.21 measured 89.9 % of a gameplay frame as
moveable (decode 36.9 %, submit 14.7 %, pass 38.4 %). This is what happened when it was built.

#### What was built

`vita_gl_replay.cpp` gained a long-lived detached decode thread behind `TPV_ENABLE_DECODE_WORKER`. Decode
is the right thing to move: it is a PURE function of `(PipelineConfig, DrawData, Frame)`, with no GL call
and no dependence on draw order. Making that true in fact rather than appearance required compiling
`vita_vertex.cpp`'s cache bookkeeping out with `if constexpr (kVertexCacheEnabled != 0)` — while the cache
was merely bypassed, `decode_draw` still wrote `gVertexCachePendingKey` on every call, and a second thread
would have raced on it.

| choice | why |
|---|---|
| one thread, created once, detached | per-frame creation is the §7.1 abort history; a detached thread parks on a condition variable and costs nothing at teardown |
| 24 reusable slots, not a per-frame arena | a heavy frame cannot balloon the heap, and the consumer frees a slot as soon as the draw is issued |
| a wait, never an inline decode, when a result is late | decoding inline would steal the core the worker is using |
| the whole draw list published before the op loop | the worker has the frame queued while this thread does setup and the first passes |
| three monotone atomics, not a lock per draw | the first of two real performance findings |

**Correctness is proven, not asserted.** `TPV_VERIFY_DECODE` decodes every worker result inline a second
time and `memcmp`s it: **23,600 compared, 0 differed**, and all 91 host scenes still pass (14,266 pixel
checks). It is now opt-in, because while it ran by default it double-decoded in the worker-on build only,
which made the first three A/B runs measure the verifier (trap 31).

#### The measurement, and the result

`--bench <scene> [frames]` in the e2e harness replays ONE recorded frame many times, so composition is
identical by construction (the Vita3K route cannot answer the question — trap 29). The scene is a
synthetic 47,200-draw frame, 393 draws per frame, every iteration recording the same bytes.

| | median, 4 interleaved rounds |
|---|---|
| worker OFF (inline, the old path) | **47.7 ms** |
| worker ON (overlapped) | **57.0 ms** |

**19 % slower**, consistently, in every round:

```
decode worker: 11.6% of frame decoded off-thread (47201 draws, 408 ms),
               rendezvous 0.2% (6.3 ms), 0 inline fallbacks, 24 slots, 2 threads
decode worker waits: 47200 calls, 87 blocked (0.18% of draws)
```

**0.18 % of draws ever block**, so virtually all decode did leave the critical path — and it still lost:
decode is only 11 % of this frame, and the hand-off plus a second runnable thread on a 16-thread llvmpipe
rasteriser cost more than that. The per-draw hand-off alone is 393 `notify` calls and 393 atomic publishes
per frame (a mutex plus condition variable per draw was **22 %** slower; monotone atomics and `notify_one`
recovered about 3 points, not the rest).

**Verdict: the machinery is correct, the overlap is real, and on the only proxy available it did not
pay.** Gated OFF rather than deleted — §7.25 shows the hand-off granularity, not the idea, was the cost.

#### What this does and does not settle

**Settled:** decode CAN move off the GL thread with byte-identical results at a 0.18 % stall rate. That
part of Rank 1 is done and reusable.

**What was built is intra-frame pipelining** — the worker decodes this frame's draws while the GL thread
issues this frame's GL calls. The **cross-frame** version (decode frame N+1 while frame N issues) was NOT
built: it needs the recorder's four buffers double-buffered so `begin_frame` can append while the previous
frame's bytes are still being read. That is the version that hides a whole phase.

**Not settled: the Vita number.** The benchmark is llvmpipe on 16 host cores; a Vita is a quad-core
Cortex-A9 of which a game may use three, so a second thread is scarce and contended, not one of fifteen
idle ones. And decode is 37–43 % of a *console* frame (§7.21, DuskOnVita's profile), not the 11 % measured
here — 12 % of a frame is not worth a hand-off, 40 % plausibly is. §7.25 later ran the coarser hand-off
and got a **3 % win**, confirming that the 19 % loss was the per-draw granularity, not the idea.

#### The lever this section thought it had found, and why it was wrong

`pass` read **56–72 %** on every window of this benchmark, so it looked like the largest single phase —
and, being GL calls, one that cannot leave the thread. **That figure was an artefact.** With the worker
off, `pass` on the same benchmark is **2.1 %**: the larger number was the decode hand-off booked there,
because `pass` is measured as an enclosing span (§7.25, and trap 33 in the skill's measurement reference).
Corrected attribution leaves `pass` at 2 % and `submit` at 85 %.

#### Instrumentation bug this session found (and fixed)

`other split of frame: setup … | clear … | tail …` printed **0.0 % for all three columns**: the
accumulators are reset at the top of `replay()` and the report runs later in the same call. §7.21's
numbers were correct (taken before the per-frame reset was added); the reporting order broke afterwards.
Now snapshotted at end of frame (`sLastSetupMs` / `sLastClearMs` / `sLastTailMs`). Three columns of
confident nothing for a whole session is trap 32.

#### Files

| file | change |
|---|---|
| `vita/aurora/overlay/gfx/vita_gl_replay.cpp` | decode worker, counter handshake, A/B verification, `--bench` reporting; `other`-split reporting bug fixed |
| `vita/aurora/overlay/gx/vita_vertex.cpp` | cache bookkeeping compiled out so `decode_draw` is pure |
| `tests/host/e2e/e2e_main.cpp` | `--bench <scene> [frames]` mode and the `bench_heavy` scene |
| `tools/ab_decode_worker.py` | compares two Vita3K runs by WORKLOAD, and refuses to if the scenes differ |

`tools/ab_decode_worker.py` exists because the obvious comparison is wrong in a way that produced a 70 %
"improvement" before it was caught: matching on frame number compares different scenes, since game time in
this port is wall-clock. It refuses to substitute a frame-number match.

### 7.23 Can the port use all four cores? Two different questions, and the cheap one is unanswered (2026-11-17)

"Use the 4th core" conflates two things. They have different costs and only one is worth doing first.

#### A. CapUnlocker (releasing the 4th core) -- possible, but not the first move

A Vita is a quad-core Cortex-A9. A game may use **three** cores: `SCE_KERNEL_CPU_MASK_USER_0/1/2` =
`0x10000/0x20000/0x40000`, `_ALL` = `0x70000`. The **4th is reserved for system tasks**, and a kernel
plugin (CapUnlocker, as used by Halo CE Vita and mh3-wii) can release it.

Verified in this tree: the port requires **no kernel plugin today** — no `kubridge`, no CapUnlocker, no
`SCE_KERNEL_SYSMODULE` loads. Adding one is a real distribution cost: the user must install a `*.skprx`
and edit `ur0:tai/config.txt`; CapUnlocker is firmware-version sensitive, and forcing a plugin on users of
a build that already runs is a downgrade in usability; and it gains **one** contended core, not four. On a
Cortex-A9 at 444 MHz shared with the renderer, audio and the guest's own threads, a 4th core is not
automatically worth the install. Possible, therefore, and it belongs on the hardware-tuning list — not at
the top.

#### B. Actually using the cores we already have -- and this port does not, because nothing is pinned

The more important finding, and it is about the **three** cores, not the fourth.

Verified in this tree: there is **no CPU affinity control anywhere**. No
`sceKernelChangeThreadCpuAffinityMask`, no `cpuAffinityMask` on any `sceKernelCreateThread`, no
`pthread_attr_setaffinity_np`. Every thread inherits the mask of whichever thread created it, so the game
thread, the GL replay, the file/memcard threads (dusklight runs those on detached `std::thread`s) and the
audio mixer all spread across the three user cores by scheduler default. pthreads are genuinely live
(CMake forces the four weak `pthread_*` symbols in so `__gthread_active_p()` is true), but nothing decides
*where* any of it runs.

That matters because both porting references in the skill found pinning itself a win, independent of any
new thread. **KOTOR II** pins every thread to a fixed 3-core layout and keeps a *thread census* so it can
list which core is busy and with what, plus a `THREAD_PINNING` toggle so one console session can A/B pinned
against unpinned. **Halo CE Vita** found its render thread on core 0 was *the* limit — a diagnosis you
cannot make without affinity control.

So the cheapest next experiment is not "add a 4th core" and not "add another thread". It is: **build a
`vita-cpu-census` that reports each thread's mask and which core it is on, then pin the two threads that
matter** — the game/GL thread to one core, everything streaming (file reads, memcard, audio) to another.
No plugin, no new dependency, and it addresses the same `pass`/`submit` phases §7.22 left standing.

#### C. Does any of this rescue the §7.22 decode worker?

Partly, and it changes *what to fix*, not the verdict. The 19 % loss on the host benchmark came from
decode being only 11 % of that frame while the hand-off plus a second runnable thread cost more. On a Vita
the arithmetic differs: decode is 37–43 % of a real frame there, and there is no 16-thread llvmpipe
rasteriser to compete with — just one GPU driver thread and the game threads. The mechanism has a better
chance on hardware than on the proxy. But it would still be measured against **393 hand-offs per frame**,
the number §7.22 identified as pure overhead. The order that follows:

1. **Estimate the upper bound before touching a console.** §7.22's arithmetic inverts on the Vita: if
   decode is 40 % of a 154 ms frame (DuskOnVita's own figure) and can be fully hidden, the ceiling is
   ~61 ms saved. If it is 11 %, the ceiling is ~17 ms against a hand-off that already lost 19 % on a
   faster CPU. Do that sum before any hardware run.
2. **Coarsen the hand-off** (draw ranges of 8–32, or the whole next frame) to ~13–50 hand-offs per frame
   instead of 393. Do this *before* spending a hardware session: it is the difference between testing the
   mechanism and testing the overhead.
3. **Then pin, and then measure on hardware.** On a console the switch is a FILE, not an env var —
   `ux0:data/tpvita/decode_worker` turns the worker on, `ux0:data/tpvita/no_decode_worker` forces it off
   (§7.27; the env var only ever worked where a shell exists). Only a console run settles the sign.
4. CapUnlocker last, if ever: a distribution cost for one core, and cores 1–2 are still idle.

#### The honest summary

- CapUnlocker: **yes, the port could use the 4th core, and it does not today.** Nothing here requires it,
  and it should not be the first step.
- All four cores: **no — and not for want of a plugin, but because nothing in this port sets an affinity
  mask at all.** Three cores are available now and are used by accident rather than by design.
- Whether either buys frame time is **unverified on hardware**, and §7.22 records what happens when this
  project assumes an answer to a threading question instead of measuring it.

### 7.24 Thread census, affinity control, CapUnlocker and kubridge — built, and verified in Vita3K (2026-11-17)

§7.23 asked two questions and answered neither. This is the implementation, and what a run proves.

#### What was added

`vita/src/cpu_placement.{hpp,cpp}` — one module, three things kept deliberately separate because they
have different costs:

| part | what it does | cost |
|---|---|---|
| **census** | every thread the port creates registers name/role/preferred-core; the report prints its thid, the mask it had, the mask it now has, and the core it prefers | free |
| **affinity** | `sceKernelChangeThreadCpuAffinityMask` on registered threads, toggled at runtime | free, no plugin |
| **4th core** | probes `SCE_KERNEL_CPU_MASK_SYSTEM` by *trying it* and reading the mask back | no plugin needed to probe |
| **kubridge** | `kuPowerGet/SetSysClockFrequency` through the **weak** stub | one link entry |

Wiring: [`vita/src/main.cpp`](vita/src/main.cpp:1) inits it and registers the main thread before the log
opens; the decode worker registers itself in `decode_worker_main`; the census writes into `boot.log`; and
`vita_gl_replay.cpp` guards its one call with `#ifdef __vita__` because that file is also compiled for the
host harness.

**kubridge is linked as `kubridge_stub_weak`, placed after `taihen_stub`.** That is the whole trick: when
the plugin is not installed the symbols still exist, so the port boots exactly as before and the call
returns an error instead of failing to link or aborting at startup. A required kernel plugin would be a
regression for every user who does not have it.

#### Verified in Vita3K (not on hardware)

Unpinned, the shipped default:

```
cpu: 4th core: refused: the system core is not released (CapUnlocker absent or inactive) (set rc=-2147319771 readback=0x70000)
cpu: clocks: ARM 444 MHz, kubridge UNAVAILABLE (plugin not loaded)
cpu: placement is unpinned (scheduler decides); 1 thread(s) registered
cpu:   main       main   thid   8 core=0 mask 0x70000 -> 0x70000
```

With `ux0:data/tpvita/pin_threads` present:

```
cpu: pinning REQUESTED; 1 thread mask(s) accepted
cpu: placement is PINNED; 1 thread(s) registered
cpu:   main       main   thid   8 core=0 mask 0x70000 -> 0x10000 (applied)
```

Three things this establishes, and each was a guess in §7.23:

1. **The main thread really did have all three user cores** (`0x70000`) and nothing pinned it.
2. **Pinning works**: the mask goes to `0x10000` (core 0 only) and the kernel confirms it.
3. **The 4th-core probe is a real test, not an assumption.** `rc = -2147319771 = 0x80000025`
   (`SCE_KERNEL_ERROR_ILLEGAL_CPU_MASK`) with `readback = 0x70000` is exactly what "no plugin" looks like.
   With CapUnlocker installed and active the same code should report `accepted` — **that half is untested**,
   because no emulator can load a kernel plugin. The `kubridge UNAVAILABLE` line is the same kind of
   evidence, untested for the same reason.

#### Two limits, stated rather than glossed

- **This is a registry, not a kernel walk.** VitaSDK does not define `SceKernelThreadInfo` (declared in
  `thread.h`, never defined) and has no thread-enumeration function; kubridge exposes no affinity or
  thread-list call either (its exports are `kuKernelAllocMemBlock`, `FlushCaches`, `CpuUnrestrictedMemcpy`,
  `MemProtect`, `MemReserve/Commit/Decommit`, the exception handlers, `kuPowerGet/SetSysClockFrequency`).
  Threads the port did not create (SDL's, vitaGL's internals) are therefore **invisible** to the census,
  and the report says so.
- **Nothing is pinned by default.** The layout (main→core 0, decode→core 1, stream→core 2) is a
  HYPOTHESIS: on a Cortex-A9, concentrating work can hurt as easily as help. `pin_threads` (or
  `TPV_PIN_THREADS` on host) toggles it — a file on the console as of §7.27 — so one session can A/B it.

#### What is still not known

Whether any of it is faster. This proves the mechanism, not a gain. Three experiments would settle it, in
order of cost: hardware with pinning on vs off at the same scene; hardware with CapUnlocker installed, to
turn `refused` into a real 4th core; and the decode worker re-measured with pinning on. Until then the
census runs always, and pinning and the 4th core are off.

### 7.25 `pass` attributed, and the decode worker is a 3 % WIN once the hand-off stops per-draw (2026-11-17)

Two results, and the second one reverses §7.22.

#### Where `pass` actually goes (worker off)

`pass` was measured as one blob. Split into its five parts inside `draw_pass()`, gated behind
`TPV_PASS_SPLIT` because an instrumented arm is not a control arm (measurement.md §2.7):

| part of `pass` | share of `pass` | of the frame |
|---|---|---|
| `get_program` + `use_program` + `refresh_derived_textures` | 53 % | 1.1 % |
| `upload_uniforms` | 37 % | 0.8 % |
| `apply_pass_state` | 5 % | 0.1 % |
| `bind_textures` | 2 % | 0.05 % |
| `bind_fog_range` | 2 % | 0.05 % |

`pass` is **2.1 % of the frame** and `submit` is **85 %**; two independent builds, with and without the
split timers, agree to 0.1 %. So §7.22's "56-72 % on every window" was wrong: it was measured with the
decode worker running, and `pass` is an ENCLOSING span (`whole draw_pass - submit`), so the hand-off cost
was booked inside it. The real per-draw GL-state work is 2 % of the frame, and `GlCache` plus
`upload_uniforms`' `sameBlob` test already suppress almost all of it: 118 texture binds reached `gl*` over
47,200 passes.

**The lever moved.** Not `pass` (2 %), not decode (11 %): `submit`, at 85 %.

#### The hand-off was the real cost, and coarse release fixes it

Timing just the release in `draw_op` gave the attribution: **24-29 % of the frame over 47,200 calls**, about
0.5 us each, entirely booked inside `pass`. And 88-92 % of those releases found the worker parked and had to
wake it — 47,200 wake-ups per frame, not wasted notifications.

Gating the notify on a "someone is parked" counter changed nothing (23.9 % -> 23.9 %), because the worker
is parked almost always on this frame. What worked is what the exercise kept pointing at: **hand off a
range, not an item.** The consumer publishes its slot every 16th draw (`kReleaseStride`), and the parked
worker waits in a 1 ms looping `wait_for`, so a missed signal costs latency instead of a stall.

| | before | after |
|---|---|---|
| release cost | 23.9 % of frame | **2.9 %** |
| releases that signalled | 91.7 % | **6.0 %** |
| frame time, worker OFF | 46.65 / 46.67 / 47.00 / 46.65 ms | same |
| frame time, worker ON | 45.64 / 45.30 / 44.68 / 44.66 ms | **~3 % faster** |

Four interleaved rounds, and ON is faster in every one. `decode` collapses to 0.2 % (the work left the
critical path) and `submit` rises to 92-94 % because it now contains the whole frame minus the remainder.

**This reverses §7.22's sign on this proxy, and does not settle the Vita.** What changed is the hand-off
granularity, the diagnosed overhead; what is unchanged is that the proxy's absolute times are llvmpipe's,
not a Cortex-A9's.

#### The bug the verifier caught, and it is the interesting part

The first version of the time-bounded wait used a bare `cvSlotFree.wait_for(lock, 200us, pred)` and then
carried on. **`wait_for` returns on timeout with the predicate still false**, so after 200 us the worker
overwrote a slot the consumer was still reading. The frame looked great — release 24 % -> 2.8 %, frame ~3 %
faster — and 29 of 23,600 decoded results differed.

That is the trade this project refuses: a speedup whose correctness is broken. The fix is a `while` loop
around the timed wait, so a timeout means "check again", never "proceed". Back to 0 differed (trap 37).

#### Files

| file | change |
|---|---|
| `vita/aurora/overlay/gfx/vita_gl_replay.cpp` | `pass` split (`TPV_PASS_SPLIT`), release probe, `kReleaseStride` coarse release, waiter-gated notify, looping timed wait, `TPV_ENABLE_DECODE_WORKER` value parsing, duplicate A/B report line removed |
| `HANDOVER.md` | a redirect only: this record was merged into `PLAN.md` on 2026-12-09, unrenumbered |

Verified: byte-exact A/B 23,600 compared / 0 differed; e2e 91 scenes / 14,266 pixel checks / 0 failed;
vertex 71,063 checks; texture 3,780; shader; disc 10,686; crash PASS; `tpv_vita` cross-build links.

### 7.26 `submit` split: the draw call is 99.7 % of it (2026-11-17)

`submit` is 85 % of the benchmark frame (§7.25), so it got the same treatment as `pass`: `TPV_SUBMIT_SPLIT`
times the two kinds of work it contains and counts the calls.

| part of `submit` | share | of the frame |
|---|---|---|
| `set_vertex_pointers` (one `glVertexAttribPointer` per attribute, per draw, plus a bitmask diff) | **0.3 %** | 0.25 % |
| `glDrawElements` / `glDrawArrays` | **99.7 %** | 84.7 % |

Counted: 47,200 `set_vertex_pointers` calls and 47,200 draw calls per window, so one of each per draw, and
the `MaxArrayVertices` split (49,152 vertices) never fires because this scene draws 1,536 at a time.

**What this rules out, which is the useful half.** Re-pointing attribute pointers only when the layout or
vertex buffer actually changed is a real idea with a real cache-bug risk, and its ceiling is **0.3 % of the
frame**. Not worth writing. Same answer as §7.9 for the vertex cache and §7.3c for batching: measured,
small, closed.

**What is left is the draw call itself**, the one thing no host instrumentation can attribute further: on
this host it is llvmpipe's rasteriser, on a Vita it is vitaGL's command submission into GXM. Both are "the
driver", and the two are not comparable. `submit` at 85 % here against 14.7 % in §7.21's gameplay frame is
itself the tell: the benchmark is 400 large untextured draws, a real scene is 148-272 small textured ones
with a much larger decode and `pass` share.

So after §7.25 and §7.26 together: **every phase of this port's replay has been attributed, and the two
that were large on the benchmark are either the driver (`submit`) or the hand-off (closed by §7.25).** What
is left to gain is not in the replay loop. That is a reason to measure the real scene on hardware, not a
reason to keep optimising this one.

### 7.27 Before the console, three things had to be fixed — and the decode worker was unreachable there (2026-11-17)

The next step for this project is a hardware profile. Checking what a console run would actually need
found that one of the two features it exists to measure **could not be switched on at all**.

#### The defect: an optimised path that only the emulator could reach

`decode_worker_allowed()` ended with `if (std::getenv("TPV_ENABLE_DECODE_WORKER") == nullptr) return
false;` and, beside it, a marker file `ux0:data/tpvita/no_decode_worker` whose only power was to turn the
worker OFF. **A Vita has no shell**, so the env var can never be set, and the worker could therefore never
be enabled on hardware. §7.24 and §7.25 both describe it as "behind a flag", which was true only where a
shell exists. The console A/B that would settle whether the ~3 % win is real was untestable, and nothing
in a compile or an emulator run could reveal that.

Fix: a matching `ux0:data/tpvita/decode_worker` file enables it, the same pattern
`placement_requested()` in `vita/src/main.cpp` already used for pinning. Precedence is now
**disable-file, disable-env, enable-env, enable-file** — the disable side first on both channels, so one
`touch` always forces the control arm. An arm that cannot be forced OFF is worse than one that cannot be
forced ON.

#### The bug that fix introduced, caught by the test written for it

The first version of the OFF test looked at only the first character (`0`/`n`/`f`). **`"off"` starts
with `o`**, so `TPV_ENABLE_DECODE_WORKER=off` *enabled* the worker — which is §7.25's trap recurring in a
new spelling: an A/B control arm silently running the feature under test. A 10-case gate test caught it
at 2 failures before it shipped. The check now lowercases and compares whole words: `0`, `no`, `off`,
`false`, `disable`, `disabled`, empty.

That is worth stating plainly because it is the second time in two days: **a boolean switch read from
`getenv` needs its OFF spellings enumerated and tested, not inferred from a first letter.**

#### The other two changes

| change | why |
|---|---|
| `TPV_DECODE_SLOTS` build override (`#ifndef`, default 24) | the ring is the largest allocation this port adds, on a heap §7.15/§7.1 show is tight. A shallower ring only reduces run-ahead; the ordinal handshake already tolerates the worker waiting, so it cannot affect correctness. `-DTPV_DECODE_SLOTS=8` is the intended first console build. |
| ring footprint report | `peakSlotBytes` sums `capacity()` over the slots, recomputed **only when a slot grew** (unguarded it is a 24-slot loop ~400 times per frame). Deliberately NOT reset per window: it is a lifetime high-water mark, and resetting would print 0 for every warm scene. `capacity()`, not `size()` — a vector keeps its capacity. |

#### Verification

| check | result |
|---|---|
| new suite `tests/host/gate` | **19 checks, 0 failed** (10 originally; the OFF-spelling and ON-spelling loops were added after the fix) |
| e2e, default and `TPV_DECODE_SLOTS=8` | 91 scenes, 14,266 pixel checks, 0 failed, both |
| byte-exact A/B, worker ON | 80 results compared, **0 differed** |
| vertex / texture / shader / disc / crash | 71,063 / 3,780 / ok / 10,686 / PASS |
| `tools/build.sh release` | VPK built, 16,680,967 bytes |

`decode worker: ENABLED by TPV_ENABLE_DECODE_WORKER=1` appears in the log, so the enable path is proven
end to end rather than merely compiled.

**What this does not claim:** nothing here measures a Vita. It makes the console test possible and
reduces the chance that it fails for a reason unrelated to the question. The three arms to run are
worker off, worker on, and the vertex cache on (§7.9, one constant, already correct).

### 7.28 The instrument was not free, and a console run would have measured it (2026-11-18)

Before shipping the console test, one question had to be answered: **is the measurement apparatus
itself inside the number it reports?** It was.

#### What was wrong

The `pass` and `submit` **split** timers were correctly gated behind `TPV_PASS_SPLIT` /
`TPV_SUBMIT_SPLIT` (§7.25, §7.26 both say why). The **phase** timers were not gated at all, so the
shipping VPK contained this:

```cpp
void submit_geometry(...) {
  const auto submitStart = std::chrono::steady_clock::now();
  struct SubmitTimer { ... ~SubmitTimer() { sPhase.submitMs += ms_since(start); } } submitTimer{submitStart};
```

Two clock reads **per `glDraw`**, inside the span they measure. At ~400 draws that is ~800 clock reads
folded into the `submit` figure -- and `submit` is the phase whose 85 % share is the entire basis for
the current work order. On this host `steady_clock::now()` is a cheap vDSO read and the cost vanishes;
on a Cortex-A9 it is a counter read costing on the order of microseconds, which is not nothing against
a 30-50 ms frame.

This is trap 31's failure mode in a new place. Trap 31 is "only one arm of an A/B carries the
instrumentation". This is worse in one respect: **a single build whose readings are inflated by its own
instrument**, so the number looks precise and is biased, and turning a feature off does not turn the
bias off.

#### The fix, and the measurement that proves it

`TPV_NO_PHASE_TIMERS` compiles the phase instruments out (the default stays ON, so no existing result
moves). Every per-draw and per-op span is gated: `SubmitTimer`, `PassTimer`, the inline-decode span, the
release probe, the drain, the worker's own decode span, the rendezvous wait, the resolve span, the
`other` breakdown, and the shader-compile span. `frameStart` deliberately remains in **every** build --
the ms/frame line is the decision, and one read per frame is genuinely negligible.

The gate was verified by **disassembling the object**, not by reading the source or the preprocessor:

| build | `steady_clock::now()` call sites | on a per-draw path |
|---|---:|---:|
| instrumented (default) | **32** | yes |
| timing-clean (`-DTPV_NO_PHASE_TIMERS`) | **9** | **0** |

The 9 that remain are one per frame, one per window, and static init. Object size drops by 4.6 KiB.

That check cost three attempts because of trap 44: the first two "0 occurrences" results came from a
**failed** preprocessor run and from compiling `build/aurora_lib` -- the ASSEMBLED COPY, not the edit.
Both produced a clean-looking answer to the wrong question. Disassembly of a freshly assembled tree gave
the numbers above.

#### The report had no exit path

Every report fired on `sFrameIndex % 120 == 0` and there was **no flush at shutdown**, so a console
session shorter than 120 frames -- or one where the player quits from a menu -- produced **no numbers at
all**. The e2e harness, which is exactly that shape, printed nothing: it runs `95 frames`.

Now `report_final_phases()` runs at the top of `shutdown_gl()` and reports the **partial** window,
labelled as partial so a 95-frame figure is not averaged as if it were 120. A second form,
`note_final_phases()`, hands the same summary to the crash recorder through `tpv_crash_note()` once per
window; that is the only form that survives a fatal path that cannot flush, which is why `boot.log` was
empty in §7.9. It is `#if defined(__vita__)` because `crash_record.cpp` is not in the host target.

#### Two VPKs, with distinct title ids

`-DTPV_TIMING_CLEAN=ON` builds the console-measurement target into `build-timing/` and **changes the
title id to `TPLG30001`**, so both can be installed on one console and a log line, screenshot or savedata
folder is always attributable to the build that produced it. That is not tidiness: this project has
already had an A/B arm silently run the other arm's feature (§7.25, §7.27).

| build | title id | VPK bytes | text->data gap |
|---|---|---:|---:|
| instrumented | `TPLG00001` | 16,679,958 | 23,524 B |
| timing-clean | `TPLG30001` | 16,679,430 | 25,120 B |

#### The link broke, and the guard named the fix

Adding this code grew `.text` by about 7 KiB and pushed the text segment's end across a 64 KiB
boundary, leaving a gap of **7140 bytes** against the 8192 `vita-elf-create` needs. The link failed with
`tools/check_text_gap.py`'s message rather than a cryptic "segment 1 overlaps", which is the guard
working as designed. `TPV_TEXT_PAD_KIB` went 32 -> 16, restoring **23,524 bytes** of headroom. The gap
depends on text size *modulo* 64 KiB, so the remedy is to move the end away from the boundary, not to
enlarge the image.

#### Verified

| check | result |
|---|---|
| gate test (new suite) | 19 checks, 0 failed |
| e2e, timers ON and OFF | 91 scenes, 14,266 pixel checks, 0 failed, identical on both |
| byte-exact A/B, worker ON | 80 compared, **0 differed** |
| vertex / texture / shader / disc / crash | 71,063 / 3,780 / ok / 10,686 / PASS |
| final report on exit | fires in BOTH builds: `95 frames, PARTIAL 95-frame window` |
| both VPKs | built; `check_text_gap.py` passes on both |

**What to read on the console:** ms/frame from the **timing-clean** build for the decision (worker off
vs on vs cache on), and the phase split from the **instrumented** build for attribution only. A number
from one must never be compared against a number from the other.

### 7.29 Rank 1 taken as far as a proxy allows: a latent ABI defect found, and why frame overlap stays unbuilt (2026-12-09)

Three things were asked for and the honest answer differs on each.

**The decode worker already existed and was measured.** §7.22 built it, §7.25 found it a ~3 % win once
the release went coarse, §7.27 made it reachable from a console. So "do Rank 1's worker thread" was not
outstanding work. What *was* wrong is that its justification comment still opened with §7.22's
**16 % slower**, a number §7.25 had already overturned — the same stale-headline hazard as §7.12, in
source rather than prose. Replaced with both measurements and the reason the flag stays off: 3 % on an
llvmpipe host where decode is 11 % of the frame is not the same claim as 3 % on a Cortex-A9 where
decode is 37–43 % (§7.21), which only a console A/B settles.

**Frame overlap is deliberately not built, and §7.26 is why.** Overlap needs a CPU front-end large
enough to hide the other thread's work. §7.26 measured **99.7 % of `submit` inside `glDrawElements`**,
i.e. **84.7 % of the frame is inside vitaGL's command submission**. Overlapping that requires a second
GL command buffer — a much larger change than the worker — and it cannot be validated on the host at
all, because the host's `glDrawElements` is llvmpipe and the Vita's is GXM. Building it now would add
an unmeasurable, unvalidated code path to a port that has never been on hardware, which is exactly what
§11 and `measurement.md` §2.7 warn against. **Decode is the only cheaply-overlappable share, and the
worker already takes it.**

**A latent ABI defect was found and fenced rather than fixed.** This port compiles
`-fno-short-enums`; `libvitaGL.a` from `vdpm` was built with the SDK default `-fshort-enums`. Almost all
of the GL boundary is safe because it crosses as fixed-width typedefs (`GLenum`, `GLint`, `GLsizei`),
but three functions take a bare `typedef enum` **by value**:

| function | header line | consequence |
|---|---|---|
| `vglAlloc(uint32_t, vglMemType)` | `vitaGL.h:1163` | parameter is `uint8_t` in the archive, `int` here |
| `vglMemFree(vglMemType)` | `:1229` | same |
| `vglMemTotal(vglMemType)` | `:1232` | same |

The port calls **none** of the three, so nothing is broken today — and `-Wno-psabi` is why no
diagnostic has ever mentioned it. `vita_gl.hpp` now carries a `static_assert(sizeof(vglMemType) ==
sizeof(int))` with the reasoning, verified to compile clean under the port's flags and to **fire**
under `-fshort-enums`. It is a guard on our side of the boundary, not a fix: the mismatch is a property
of the prebuilt archive and is identical under GCC and Clang, so switching compilers would move it, not
remove it.

**`cmake/toolchain-clang.cmake` was added and is inert.** It is referenced nowhere, so every existing
variant keeps using `arm-vita-eabi-gcc`. It encodes what the toolchain sources say, including the part
that is usually got wrong: Clang has **no Vita target**, so the triple is `armv7a-none-eabihf` plus
`--sysroot=$VITASDK/arm-vita-eabi`, and `__vita__` must be supplied by hand. It has not produced a
passing build; the known first failure is this file's own GCC-only warning flags
(`-Wno-multichar`, `-Wno-template-body`, `-Wno-psabi`, `CMakeLists.txt:167-171`), which is documented
in the file rather than papered over.

**What this section does not claim.** No frame time, no console number, no Clang result. The decode
worker's 3 % remains a host measurement; frame overlap remains unbuilt and unmeasured; the Clang route
remains unexercised. The only new *facts* are the ABI boundary and the stale comment.

## 8. Traps and gotchas

1. **`build/` and `deps/` are gitignored, so a commit does not protect the tree you build from.** Snapshot
   `build/aurora_lib` before a sweeping change (`.snapshot-pre-aurora-upgrade-20261029/` is the precedent).
   The dusklight fixes live in that separate checkout and are **not** in the `tp-vita` remote, so
   `git status` is clean while the game is patched.
2. **Never edit `build/aurora_lib` or upstream `extern/aurora/lib`.** Both are ineffective — edit `overlay/`
   or `patches.py`, then re-configure (trap 43 is the measurement version of this).
3. **`patches.py` anchors must match exactly once.**
4. **A short Vita3K run gives blank screenshots.** Use `75 4`, not `40 2` (trap 20).
5. **Delete `dvd_trace.txt` before each run.**
6. **On `TARGET_PC`, allocation failure = `abort()`.** `CRASH` → `OSPanic` → `Log.fatal` (`[[noreturn]]`).
   There is no soft failure path.
7. **Symbolise the fault PC before theorising.** `r2 == 6` at `_kill_r` means `abort()`, not a segfault.
8. **clangd reports bogus errors here** (`initArena2` undefined, missing `SDL3/*`,
   `GXRenderModeObj is not a type name`). Confirm with a real build; do not chase them.
9. **`<aurora/gfx.hpp>` is unusable on the host** — it includes `<webgpu/webgpu_cpp.h>`.
10. **Do not hand-build link lines or `-I` paths for the host tests.** Each has a `run.sh`.
11. **`dusklight/` modifications are uncommitted.** 14 files differ from `77705f8`; capture with
    `git -C dusklight diff` before any re-clone.
12. **Re-symbolise a recorded guest address before trusting it.** §7.2 carried two stale ones, one
    mis-added. The address must land inside the function's `nm` size *and* decode as an instruction.
13. **`J3DJoint::getType()` returns the constant `'NJNT'` and never reads `this`**, so
    `pJoint->getType() == 'NJNT'` is **not** a null check: the compiler may fold the following member
    access into a read of a small absolute address. Test `pJoint != NULL`.
14. **vitaGL's `glPixelStorei` accepts `GL_UNPACK_ROW_LENGTH` only.** Every other `pname` sets a sticky
    `vgl_error = GL_INVALID_ENUM`, so a later `glGetError()` reports someone else's failure. Never set
    alignment on Vita; verify from the archive, never the header
    (`arm-vita-eabi-ar x .../libvitaGL.a textures.o` then `objdump -d`).
15. **A GL error boolean is worthless; keep the enum.** Log each distinct `(label, code, size)` once, or one
    broken path buries 30k identical warnings.
16. **GameCube *physical* addresses still compare against relocated Vita pointers, and the compares can
    pass.** `OSGetArenaHi() > 0x81800000` looked obviously dead and removed 24 MiB per run (§7.1). The same
    class hides in arena limits, MEM1/MEM2 ranges, `0x80000000` validation and `OSPhysicalToCached`. **Do
    not reason about these branches, measure them** — log both operands, then compare against the same run
    with the block compiled out.
17. **A defect being real is not evidence that it caused the symptom.** Before writing "root-caused", ask
    whether a second build that lacks the fix also lacks the symptom; if one exists, write "latent defect
    fixed, causality unproven" (§7.2).
18. **Validate an instrument against a known-good input before pointing it at a foreign file.** The
    "encrypted eboot" claim cost two wrong conclusions; comparing against our own eboot was one command.
19. **At most 10 images may be in one model prompt.** Eleven or more fails the whole request with HTTP 400
    `At most 10 image(s) may be provided in one prompt` and the turn is lost; this killed two sessions.
    Batch in tens, and prefer the numeric decode in §3, which costs no images at all.
20. **Blank frames are timing evidence, not failures.** A 263-byte `mode=1` capture means the surface had
    not been presented yet. Blank shots at 20/23/26 s are what proved a START injected at frame 300 lands
    inside the boot→title transition and is discarded (§7.12c) — why one press did nothing and three
    worked. Keep them.
21. **A source claim that fits the symptom is not a verified cause — check the launcher, not only the
    callee.** §7.12c blamed `--dvd` after reading `m_Do_main.cpp`; the harness passes no `--dvd` at all
    (`in_container_script.sh:32`). When a cause names an input, find where that input is supplied.
22. **A shallow clone with one squashed commit cannot answer "is anything new upstream".** Both `git log`
    and `git fetch` read as "nothing new" whether or not upstream moved. Get the tip from the GitHub
    commits API (measured 2026-11-12: `6bf5f57d`, 2026-11-10, same as the clone).
23. **Never tune a detector until it agrees with you.** `compare_port_frames.py` refused a verified
    same-screen pair at 0.538 while scoring a known-different pair 0.533 (§7.12c); lowering the threshold
    would have admitted both. Keep the strict guard, add an explicitly-labelled operator assertion, and
    state which half of the result is computed and which is a human claim.
24. **A viewport constant in a repository is not the viewport of the shipped build.** §7.12 took
    DuskOnVita's geometry from a test file and concluded both ports letterboxed to 738 px; their v0.9.0
    release renders **960 px, the full surface** (§7.16). Only the running binary settles what it renders.
    This is trap 21 one level down.
25. **A published patch is not an applicable patch.** Celosia's `celosia.patch` declares a base one commit
    past our pin and still fails 3 hunks on that base, ending mid-line (§7.17). Resolve its `index` blob
    hashes to a real commit, then apply with `--fuzz=0` to a **pristine** checkout — never to a tree you
    have already modified, where the failures cascade and the count becomes fiction.
26. **A linker flag that exists is not a linker flag that does the job.** GNU ld 2.46 accepts
    `--section-ordering-file` and still cannot order per-function code: it orders *output* sections that
    must already exist (§7.18). The same idea needs `-Wl,-T,<fragment>` here, while LLD uses the first flag
    with a different format. Confirm with two `nm` calls on two links, never by the flag being accepted.
27. **Check WHICH frames your phase split averaged.** §7.21's first pass reported decode 3.3 % / `other`
    59.7 % and Rank 2 was written off; the windows had been selected by `draws == modal count`, which
    picked a menu composition. Re-cutting by frame *range* gave decode 36.9 %, pass 38.4 % — the opposite
    conclusion. Print frame numbers, draw counts and window time beside the percentages.
28. **An archive is not a set of leaf functions.** `*libc.a:*(.text .text.*)` looks like "put libc first"
    and relocates 4,921 functions, most of them stdio/locale/time bulk, while `memcpy` and `malloc` do not
    move at all — the hot veneer count went 58 → 90 (§7.19b). Go function-granular and verify the specific
    symbols' addresses, not the section layout.

---

29. **Two Vita3K runs of the same waits script are NOT in the same scene, so never pair them by frame
    number.** Game time is wall-clock while the input script advances with RENDERED frames: measured
    2026-11-17, one run reached frame 3480 and the other 9480, with 2.6× the draws. Pairing by frame
    number produced a "70 % improvement" that was pure scene content, and a frame-time-vs-draws fit gave
    R² = 0.014. Use `e2e --bench` (one frame replayed, composition constant) or a **ratio within a single
    run**, which cancels composition by construction.
30. **Check that the workload you are pipelining has more than one item in it.** `bench_heavy` issued 400
    `GXBegin` calls per frame and the recorder merged them into ONE draw (adjacent draws merge only when
    their uniform BYTES are identical), so the "pipelining does not pay" result was a single decode with
    the consumer blocking on 100 % of waits. One `GXSetTevColor` per iteration fixed it. Diagnose with a
    count: `waits: N calls, M blocked` with M == N means nothing was overlapped.
31. **An instrument that changes only one arm of an A/B is not an instrument, it is the experiment.** The
    byte-exact verifier auto-ran for the first 60 frames and double-decodes, so only the worker-on arm
    paid for it; three A/B rounds "showed" a 20 % regression that was mostly the verifier. Build-toggled
    instrumentation must be OFF while measuring and switched on deliberately to prove correctness.
32. **A report that reads accumulators after they are reset prints confident zeros.** The per-frame
    `setup`/`clear`/`tail` accumulators were reset at the top of `replay()` while the report runs later in
    the same call, so all three printed 0.0 for a whole session. Snapshot into `Last*` at end of frame,
    and sanity-check any diagnostic read at a different point from where it is written.
33. **A kernel plugin must not become a boot requirement.** `libkubridge_stub.a` (the strong stub) makes
    the link succeed and the process abort at startup when the plugin is absent, breaking a port that used
    to boot. Link `libkubridge_stub_weak.a` and detect absence by the error (`kubridge UNAVAILABLE`).
    CapUnlocker has no userland API: the only test is to request a mask containing
    `SCE_KERNEL_CPU_MASK_SYSTEM` and read it back (`rc = 0x80000025`, mask unchanged = no plugin).
34. **A census of "all threads" is not possible from userland, so do not name it that way.** `SceKernelThreadInfo`
    is declared and never defined; there is no enumeration function and kubridge has no thread-list call. A
    module claiming to enumerate threads sees only its own. Register explicitly and say so in the report.
35. **An enclosing-span timer books other people's costs to the phase you name.** `pass` was measured as
    `whole draw_pass - submit`, so adding the decode release inside it took `pass` from 2.1 % to 26 % and
    the release alone was 24 %. A larger figure is not a slower phase. Split it and time the calls inside.
36. **An env var whose PRESENCE enables a feature cannot be turned off by setting it to 0.**
    `getenv(x) == nullptr` made `x=0` mean ENABLED, so the "control" arm ran the feature and reported
    "2 threads". Parse the value (`0`, `off`, `no`, `false`, empty all disable), or the control is not a
    control — and see traps 40/41 for the console half of this.
37. **`condition_variable::wait_for` RETURNS ON TIMEOUT, and the predicate may still be false.** As a bare
    statement it means "wait a bit, then do the thing anyway": the worker overwrote a buffer the consumer
    was reading, the frame got ~3 % faster, and 29 of 23,600 results differed (0.12 %). Wrap a timed wait
    in a `while` over the predicate. A bug at this rate is invisible in a screenshot and obvious to a
    verifier — which is why the verifier runs BEFORE the timing.
38. **Do not pass `-c user.email=...` to `git commit`; the repo already knows the identity.** An ad-hoc
    override wrote a personal address that is not the GitHub account's, and a commit with no identity set
    fell back to `Zoo <zoo@local>`. Eight of 37 commits ended up with three author identities and had to
    be rewritten, which rewrites every SHA and needs a force-push. Set `git config user.email` once
    (here `Yannis100 <3008631+Yannis100@users.noreply.github.com>`) and never override per commit.
39. **`git filter-branch -- --all` also rewrites `refs/remotes/origin/*`**, so `git status` then lies about
    ahead/behind and a later push can look like a no-op. Restore it with
    `git update-ref refs/remotes/origin/main <pre-rewrite remote HEAD>`, then `git fetch` to confirm.
40. **A `getenv` switch is not a switch on a Vita: there is no shell.** A feature gated on
    `getenv(...) != nullptr` with no file-based alternative is *dead code on hardware* while the docs call
    it "behind a flag" — which is exactly the state the decode worker was in until §7.27 (only a
    disable-only file existed). Ship a `ux0:data/tpvita/<name>` file, **both** an enable and a disable
    one so either A/B arm can be forced. `placement_requested()` in `vita/src/main.cpp` was already right.
    Grep for `getenv` before shipping and ask of each one "how does a console set this?".
41. **A boolean read from `getenv` needs its OFF spellings enumerated, not guessed from a first letter.**
    Two bugs in two days: `getenv(...) == nullptr` treated `=0` as ON (§7.25), then a leading-character
    check treated `=off` as ON because `off` starts with `o` (§7.27). Both times an A/B *control* arm ran
    the feature, producing a null result that looks real. Lowercase and `strcmp` whole words: `0`, `no`,
    `off`, `false`, `disable`, `disabled`, empty. `tests/host/gate` holds this and caught the second bug.
42. **`-- '*.png'` as a git pathspec silently matches nothing; use a pipe to `grep`.** A whole-history
    audit written as `git ls-tree -r --name-only "$c" -- '*.png'` returned an empty list over 38 commits
    that did contain 17 PNGs — a clean result from a broken query. `... | grep '\.png$'` found all 17.
    When an audit answers "nothing found", re-run it against a known positive.
43. **`build/aurora_lib/` is a generated copy, not your source.** Editing `vita/aurora/overlay/...` and
    then compiling `build/aurora_lib/...` by hand measures the **previous** revision and returns a
    plausible, stale number: the overlay had 9 `steady_clock::now()` sites, the copy still had 34. The
    tell is that compiler output names the `build/aurora_lib/` path, not the file you just saved. Re-run
    `tools/build_aurora_tree.py` after any overlay edit, and put a token from the *new* code into the
    probe so a zero result fails loudly — a first attempt at this count returned `0` in **both**
    configurations because the probe failed to compile and printed nothing.
44. **A few KiB of `.text` growth can break `vita-elf-create`, and the failure looks unrelated to the
    edit.** The SCE-data gap depends on text size **modulo 64 KiB**, so adding ~7 KiB of code (§7.28)
    can land the segment boundary badly and produce `gap 7140 < 8192 bytes; vita-elf-create will fail
    to place its SCE data` on a change that has nothing to do with linking. `tools/check_text_gap.py`
    prints the gap and names the padding variable; changing `TPV_TEXT_PAD_KIB` (32 -> 16 here, which
    moved the boundary the other way) restored a 23,524-byte gap. When a link fails this way, change
    the padding, not the code. And check the VPK's timestamp afterwards -- a build that failed can
    still leave the previous VPK in place, so a stale artifact passes a "did it build" eyeball test.
45. **SELF flag `0x100c0` is not an encryption marker, and an eboot with no `strings` is compressed, not
    opaque.** A `SELF` is a header plus zlib streams; finding none of your symbols means you are reading
    compressed bytes, not that the image is protected. Two more facts that cost time in
    `tools/unpack_self.py`: the program headers are **not** `Elf32_Phdr` even though `e_phentsize` is 32
    (they are SCE segment descriptors, so walking them yields plausible nonsense such as
    `type=0x0159a284`), and the working method is to scan for zlib stream headers and inflate each in
    place. Validate the unpacker on **your own** build first, against tokens you know are present.

## 9. Files the port owns (`tp-vita/`)

```
tp-vita/
├── CMakeLists.txt              top-level build; text-gap check; VPK packaging
├── PLAN.md                     route to a playable port; milestones M1..M5
├── README.md                   build, install, run
├── HANDOVER.md                 redirect to PLAN.md (merged 2026-12-09)
├── NOTICE                      every component, its exact pin and licence
├── LICENSES/                   the upstream licence texts NOTICE refers to
├── cmake/                      aurora.cmake, aurora_gx.cmake
├── vita/
│   ├── src/                    main.cpp, boot_diag.hpp, text_pad.cpp, input_script.cpp,
│   │                           crash_record.cpp, crash_symbols.cpp, dusk_ui_*_stub.cpp
│   └── aurora/
│       ├── backend.cpp         Aurora backend wiring (path ownership, per-frame input)
│       ├── patches.py          exact-once patches onto upstream aurora/lib
│       └── overlay/
│           ├── gx/             texture.cpp, vita_shader.cpp, vita_vertex.cpp, …
│           └── gfx/            vita_gl_replay.cpp, vita_frame.{hpp,cpp}, vita_texture.cpp, …
├── tools/                      build_aurora_tree.py, check_text_gap.py, map_symbols.py,
│                               unpack_self.py, fetch_deps.sh, build.sh
└── tests/
    ├── host/{vertex,shader,texture,disc,crash,e2e}/   each with run.sh
    └── vita3k/                 headless runner (run.sh, README.md) and screenshots/
```

The Vita-specific rendering work lives in `vita/aurora/overlay/gfx/vita_gl_replay.cpp` (GLES2 replay of the
recorded frame) and `vita/aurora/overlay/gx/vita_shader.cpp` (GX TEV/lighting → GLSL ES 1.00).

---

## 10. Suggested reading order for a new session

**Do not read this file front to back.** It is a record, not a narrative, and §7 in particular is ordered by
when things were measured, not by what a reader needs. Pick the route:

**Route A — "what is this and does it work".** §1, §2, then §3d's four-row table. Stop there unless the task
is performance.

**Route B — "what should I implement".** §11 for the single next thing, then §7.20's tables, which name the
evidence section for every lever. Read a §7.13–§7.19 section only when its row is the one you are acting on;
each says at its top whether it is evidence, a model, or a closed question.

**Route C — "the picture or the boot is wrong".** §3d (route to gameplay), §3c (the borealis FATAL), then §8's
trap list. §7.3 is the worked example of a rendering defect found by measurement rather than by looking.

Whichever route, these are worth reading in full and are short:

1. **§11 and Honesty above** — the next thing to do, and what is not proven.
2. `README.md` — build/run, and what a pass proves.
3. `tests/vita3k/README.md` — what an emulator run proves and does not.
4. `vita/aurora/patches.py` — the header comment; it explains why `505b5eb` must not be adopted.
5. `vita/aurora/overlay/gfx/vita_gl_replay.cpp` — the renderer.

---

## 11. If you have to choose one thing to do next

**Produce runs whose screenshots can be judged.** The desktop reference render is de-scoped (§7.4);
the user validates the picture from run screenshots. Drive far enough to show gameplay, save each
screenshot durably with the frame it came from, and **do not call a screenshot "the scene looks
right" unless it was compared to something**.

**Do not spend more time on frame-rate micro-optimisation in Vita3K, and draw batching is closed.**
§7.8 and §7.9 reach the same answer: its noise is ±100 ms, and it runs guest ARM about an order of
magnitude faster than a Cortex-A9, so CPU gains do not transfer. The vertex cache is the worked
example — correct, 74 % hit rate, halves decode work, still not measurable. Batching was the last
candidate that could show up here, and it is closed on evidence at 1.17× (§7.3c). If a future
session wants a rendering win, the honest position is that none is left that this tool can prove.

**Re-ranked twice: once when the decode worker was measured (2026-11-17), once when it was found to
be a WIN at coarse granularity (§7.25).** The order below is the current one.

**Re-ranked twice: once when the decode worker was measured (2026-11-17), once when it was found to be
a WIN at coarse granularity (§7.25).** The order below is the current one.

1. **Hardware — a console profile, now that it is runnable and instrumented honestly.** This is first
   because everything downstream is a guess without it, and because it is the only way to settle the two
   levers a proxy has already got wrong in **both** directions: the vertex cache (§7.9) and the decode
   worker (19 % loss per-draw in §7.22, **3 % win** once the release went coarse in §7.25). §7.27 made
   the worker reachable from a console (`ux0:data/tpvita/decode_worker`) and §7.28 produced a build whose
   timers do not measure themselves (`TPLG30001`). Arms to run on one scene: worker off / worker on /
   vertex cache on. Take **ms/frame from the timing-clean VPK** and the phase split from the instrumented
   one — never compare a number across the two. CapUnlocker (the 4th core) is a distribution cost, a
   user-installed kernel plugin, for one core: last, not first.
2. **`submit` -- the draw calls themselves, once the ranking's premise was corrected.** §7.25 split
   `pass` and found it is **2.1 %** of the benchmark frame, not 56-72 %: the larger figure was the
   decode hand-off booked into an enclosing span, and per-draw GL-state work is already almost entirely
   suppressed by `GlCache` and `upload_uniforms`' `sameBlob` test (118 texture binds reached `gl*` over
   47,200 passes). `submit` is **85 %** and is the only phase left that is both large and unattacked. It
   is GL, so it cannot move to another thread; it needs fewer or cheaper draw calls, and §7.3c's 1.17x
   batching arithmetic applies again (but NOT via merging, which is closed). Split `submit` the way
   `pass` was split before choosing: how much is `set_vertex_pointers`, how much
   `glDrawElements`/`glDrawArrays`, and how many `glDrawArrays` calls the `MaxArrayVertices` split makes.
3. **Thread placement -- the free half of "use all four cores" (§7.23).** Nothing in this port sets a
   CPU affinity mask; three user cores are available and used by accident. `pin_threads` now exists
   (§7.24) so a console session can A/B it. KOTOR II and Halo CE both treat pinning as a win in itself.
   Do this before asking for a 4th core.
4. **Cross-frame overlap** (or draw ranges of 8–32, if §7.25's `kReleaseStride=16` is not coarse
   enough) — the version of Rank 1 that hides a whole phase instead of pipelining within one. Do the
   ceiling arithmetic in §7.23 first: at 40 % decode it is worth ~61 ms a frame; at 11 % it is ~17 ms.

**But scope (2) correctly, because §7.16 changed it.** The third port now runs, and it renders **960 px wide**
while ours renders **738**. So it is not a drop-in pixel reference: a same-scene pair differs first by that
resampling, and only what survives a downsample to 738 can be attributed to the ports. Either compare at a
common reduced scale and accept that the comparison is coarse, or treat their frame as a *structural*
reference — is the HUD where it should be, is the minimap drawn (§7.15 says theirs is not) — rather than a
pixel oracle. Stating which of the two is being attempted is part of the job.

**If a run dies:** §7.1's arithmetic is now sane (24 MiB more arena), so watch whether the `0xBF18265F` rate
changes before doing anything else; the failure path already records `caller=%p`, and now also carries the
last window's phase split (§7.28).

**The honest position as of this revision.** The port boots, reaches the main loop, renders
correctly shaped and correctly coloured frames, and reaches gameplay in an emulator. A separate port
does the same on real hardware at 12–28 FPS with working saves (§7.5), so feasibility is settled.
Both console switches and both builds exist (§7.27, §7.28), so the next session's job is to **run
them on a Vita and report ms/frame**, not to add another lever. Still unproven here: save reload,
performance, audio, and all hardware behaviour. §2 carries the full status.

---

## Part II — The route and the milestones (formerly `PLAN.md`)

## State at 2026-10-22 — HISTORICAL, do not read as current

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


## Milestones

### M1. Everything compiles for ARM — DONE
- JSystem + all game code build for `arm-vita-eabi` (see Current state).

### M2. Real GX frontend linked, VPK builds — DONE
- `tpv_vita` ELF links, SELF/VPK build with `-DTPV_PACKAGE=ON` (`check_vpk.py`: 8 entries,
  0 errors, 0 warnings).
- The no-op GX stubs are gone: the real Aurora GX frontend (GX API, FIFO, BP/XF register
  decode, command processor, display-list parser) is compiled from a merged tree
  (`build/aurora_lib` = upstream `lib/` + `vita/aurora/overlay/` + `vita/aurora/patches.py`,
  assembled by `tools/build_aurora_tree.py`). The draw replay and texture modules that were
  placeholders at this milestone are implemented in M3 below.

### M3. vitaGL renderer for the Aurora frontend — CODE WRITTEN, builds+links; partly host-tested
**Verification status (checked 2026-10-26):**
| Piece | Evidence |
|---|---|
| Vertex decode (`vita_vertex.cpp`) | host tests, 71,063 checks vs an independent reference, ASan/UBSan (`tests/host/vertex/run.sh`) |
| Shader generator (`vita_shader.cpp`) | host test (`tests/host/shader/run.sh`, sanitizers via `TPV_CXXFLAGS`/`TPV_LDFLAGS`): 7,000 random valid configs (seed 7, ASan/UBSan) all compile+link as GLSL ES 1.00 on Mesa, incl. ~12% line/point configs since 2026-10-26; 0 segment-table errors; u32-lane flag contract holds on every config. Pixel output only for the e2e scenes. Not tested: vitaGL's Cg-based translator. Line/point configs add vertex attributes: the fuzz reaches 19 (vitaGL cap 16) in 9 of 7,000 configs, but those are not TP configs. **Measured against what TP draws (2026-10-27, `scenes_tp_lines.hpp`, 7 scenes built from the game's real line/point draws):** the largest decodes 6 attributes (declares 6), far under 16; behaviour above 16 on vitaGL stays unverified, and nothing TP draws needs it |
| Texture decoders (`vita_texture_convert.cpp`) | host differential test: byte-identical to upstream Aurora's converter for all colour + palette formats, 3,780 checks (`tests/host/texture/run.sh`). Not tested: GL upload, samplers, caches |
| GL replay, EFB/present | host end-to-end harness (`tests/host/e2e`, 2026-10-26/27): **91 synthetic GX scenes** (+ a teardown check) through the real command processor -> `vita::replay` -> EFB -> present on Mesa, **14,266 pixel checks**, plain and AddressSanitizer both clean, **133 scripted negative controls** (`tests/host/e2e/controls/`; each runs the whole suite and must fail exactly the scenes written next to it): core state (blend, depth, matrices, lighting and per-draw light masks, scissor/viewport, EFB copy re-use), ortho + perspective fog and the fog-range table, texture formats through GL (CMPR, I/IA, RGB565/5A3, wrap, mips, C4/C8 palettes, palette after EFB copy), indirect/bump TEV, TP's real line/point draws, alpha write masks and dst-alpha replace, offscreen targets (`GXCreateFrameBuffer`), present scaling to 960x544 and other sizes. It found and fixed: u32 light masks read as float denormals (every light skipped); a texture-unit-15 cache overflow (ASan); the palette pass never wired (`prepare_texture_for_sampling` never called); `shutdown_textures()`/`gx::shutdown()` never called (ASan use-after-free at exit); per-frame array offsets (`cachedRange`) kept across frames. **Not live in this build, so no scene:** the dst-alpha clear quad (`JFWDisplay::clearEfb` is `STUB_RET()` under `TARGET_PC`, its only caller of `GXSetDstAlpha`) and `GXSetZTexture` (nothing decodes it); offscreen targets are live (shadows, map, bloom, blur). Not covered or hardware-only: max-LOD clamp (not implemented), 1/128-texel indirect rounding, alpha bump / dynamic indirect matrices / emboss, RGB5A3 quantisation and 6-bit EFB alpha, Z8/Z16 copies (unsupported), `gl_FragCoord.z` precision, unit-15 sampling, NPOT wrap/mips, oversized or negative-origin `glViewport` (the bloom pass), >16 attributes, vitaGL's Cg translator and limits |
| First-boot screens, boot log, shader dump | host tests (`tests/host/disc/run.sh`: 14 + 10,686 checks, ASan/UBSan; 23 scripted controls in `disc_controls.py`; `check_printf_formats.sh`), **and one headless Vita3K run (2026-10-27, v0.2.1 build 4236, firmware 3.74, `tests/vita3k/`)**: the VPK installs, the eboot loads, three screens render (no disc / short-copy / wrong game + RVZ), `boot.log` is written and rotated, O/X exits with code 0. The run found that the VitaSDK's newlib has no `%z` (log line printed `zu`); fixed. Vita3K is an emulator: no game frame, no vitaGL, no `libshacccg.suprx`, no real controller; the game log location is still unverified because the game never started |
| Backend, ImGui renderer | **never executed anywhere** (compile + link only) |
| Uniform caps (Vita: 128 vertex / 16 fragment vec4) | vertex side mitigated 2026-10-26: a draw whose matrix index is provably 0 (no `GX_VA_PNMTXIDX` in the format **and** `GXSetCurrentMtx` value 0, `pn_mtx_provably_zero`) uploads one pn/nrm matrix bank, moving unskinned lit + dynamic texture matrix from 138 → 84 vertex vec4 (`run.sh canon` pin I). The first version trimmed on "no `GX_VA_PNMTXIDX`" alone, which is wrong: `aPnMtxIdx` is always a decoded attribute holding the draw's current matrix and the game uses `GXSetCurrentMtx(3)` (= PNMTX1, `d_home_button.cpp`), so those draws would have read past the uploaded bank. The program cache is keyed on the trim; pin I2 (current matrix 1) keeps full banks (138, residual overflow). Fragment side stays a warning guard; random heavy configs still exceed (fs max 30, vs max 152). **Light slots (2026-10-26):** the upstream blob carries 8 lights (40 vec4); the generator now carries only as many `Light` slots as a draw enables. The replay reads the draw's light-mask lanes (`light_mask_location` + `lights_in_use`), picks a bucket of 1/2/4/6/8 slots and keys the program cache on it (3 bits; emboss texgens raise the count). Skinned + lit + dynamic texture matrix: 138 (8 slots) → 108 / 118 / 128 vec4 at 2 / 4 / 6 slots, all inside the cap (`run.sh canon` pins J2/J4/J6; fuzz contracts for the segment table, the u32 lanes, the slot count and the mask lookup). **Residual:** 7 or 8 enabled lights on that material still reach 138, and how often Twilight Princess does that is unknown (masks come from the disc's model data) |
| Fog range table | implemented 2026-10-26, **corrected the same day**: shader samples `uFogRange` (unit 15, 1-row RGBA8) at `gl_FragCoord.x * uFogRangeSize.x` and multiplies `fogBase`; replay `bind_fog_range()` re-encodes the table from `frame.storage` each time it differs. The first version clamped the factors (always >= 1) to [0,1] in 8 bits, so every texel was exactly 1.0 (a silent no-op), sampled at `+0.5` past the pixel centre (texel boundary), skipped `fogRangeBase == 0`, and cached by (base, width) although offsets repeat each frame. Now 16-bit fixed point over [0, 32] (`fog_range_encode`), host-tested on Mesa incl. a GPU decode round trip (`tests/host/shader/run.sh fog`) with negative controls. TP enables it (`d_kankyo.cpp`). The sampling on vitaGL (`gl_FragCoord`, unit 15, NEAREST) is hardware-unverified |
| Depth EFB copies (Z8/Z16) | **not supported** (white fill, as before). A CPU readback was tried and removed: `glReadPixels(GL_DEPTH_COMPONENT)` is invalid in GLES2 and in vitaGL (colour formats only, `GL_INVALID_ENUM`), so it left an all-zero depth texture (= "everything at the near plane", worse than white). Route: `vglTexImageDepthBuffer(GL_TEXTURE_2D)` + conversion shader; needs vitaGL built with `STORE_DEPTH_STENCIL=1` (unverified for the vdpm build), hardware-only |
| FBO row order (`kFboRowsFlipped`) | assumption, unverified (depends on how the vdpm vitaGL was built) |

Architecture (kept from upstream, backend swapped):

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

### M4. System HAL — input/audio DONE (code level), rest pending hardware
- **Input: DONE (code).** `aurora::input::initialize()` in `aurora::initialize`; `aurora_update()`
  pumps SDL events and handles GAMEPAD_ADDED/REMOVED (controller hotplug). SDL3 Vita backend maps
  the physical pad to a virtual controller; on-hardware mapping check still pending.
- **Audio: DONE (code).** `dusk::audio::Initialize()` runs via `JAUInitializer` (TARGET_PC) →
  software DSP (DuskDsp) + SDL3 stream → SceAudio. DspStub CRASH paths replaced with safe no-ops
  (dead code; the real DSP is DuskDsp). On-hardware audio open still pending.
- `nod_lite` (already present) reads a plain GameCube ISO/CISO; untested (no disc image here).
  **First boot: handled in code (probe logic host-tested; injection never run on a Vita).** Nothing else tells the game where
  the disc is: with no `--dvd` and no saved `backend.isoPath` it enters `launchUILoop()`, which waits for
  the RmlUi pre-launch UI (stubbed here) and would loop on a blank screen. `vita/src/main.cpp` therefore
  searches `ux0:data/tpvita/`, `ux0:data/tpvita/rom/` and `ux0:data/tpvitaskel/rom/` (`vita/src/disc_probe.hpp`)
  for a plain `.iso`/`.gcm` or `.ciso` whose game ID is GZ2E01/GZ2J01/GZ2P01 (what nod_lite can read and the
  game's catalog accepts; `GZ2E01.*` first) and injects `--dvd <path>`. The README documents the location.
  **Diagnosis (code done 2026-10-26; the screens are host-tested as pixels, never shown on a display):** `main()` now writes
  `ux0:data/tpvita/boot.log` (firmware, free memory, argv, whether `libshacccg.suprx` exists, every disc-like file
  with its game ID, the game's own `dusk::iso::inspect` verdict) and runs the pure decision `tpv::decide_disc`
  (found disc -> saved `backend.isoPath` from config.json -> error). If no disc is usable it draws a text screen
  straight to the display (`boot_screen.cpp`: CDRAM block + `sceDisplaySetFrameBuf`, 5x8 font drawn for this
  project) saying why (no disc / wrong game / Wii disc / RVZ etc. / a plain image shorter than 1,459,978,240 bytes)
  and waits for O or X. It does not stop for a missing `libshacccg.suprx`: Vita3K may not need it, so that is a log
  warning. The game's own log is flushed from Info up (`borealis_cli_stub.cpp`), so a crash loses little; it lives in
  `ux0:/data/TwilitRealm/Dusklight/logs/` (SDL3's Vita pref path, read from `libSDL3.a` strings, not run). The GL replay
  logs `compiling gx-XXXXXXXX ...` before each program, `ready in N ms` after, `frame N` for the first five frames
  and every 300th, and the GL strings; a program the translator refuses is saved to
  `ux0:data/tpvita/shader_fail/gx-XXXXXXXX.{vert,frag}.glsl` (at most 8 pairs).
  **Still open:** none of this has run on a Vita. In Vita3K (headless, 2026-10-27) the CDRAM framebuffer recipe displays the
  screens and O/X exits; on hardware it is untested, and so is the location of the game log (the game never started).
- `pc_os/vi`: VI framebuffer ↔ vitaGL surface; OS time/threads.
- `pc_card`: save files under `ux0:data/tpvita/` (the path `backend.cpp` uses).

### M5. Bringup, perf, packaging — BRINGUP REACHED (2026-10-29), perf and hardware pending
- ✅ **Boot and main loop reached in Vita3K**: `mDoMch_Create()` returns 1, `main01()` enters
  `do { … } while (dusk::IsRunning)` and iterates; real frames rendered with a content bbox of
  `(271,128)–(1008,671)` on the 1280×800 emulator canvas (the pixel-exact prediction of the
  608×448 EFB plus `present()`'s aspect fit). Zero failing allocations on a clean run.
- Still open: title-screen/gameplay milestone beyond the main loop, reference comparison of the
  rendered output, real-hardware run, and all performance work (no FPS measurement exists).
- `ATTRIBUTE2=12` (365 MiB main) already set in CMake; heap/stack retuned by measurement
  (see §4.4 — root reserve 192 KiB, game heap 23 MiB); the game asks
  `aurora_initialize` for `mem1Size=256 MiB`.
- **Feasibility on real hardware is no longer an open question.** A separate port
  ([`NathanKneT/DuskOnVita`](https://github.com/NathanKneT/DuskOnVita)) runs this same game code
  on a PS Vita 1000 at **12-28 FPS**, with working saves, input, touch and gyro, and a native GXM
  renderer as its default backend. Its first build did 6.3 FPS on 22 Oct. Its base commit is 3
  commits behind ours on the same Aurora pin, so the route is confirmed. This does not validate
  *our* port, but it removes the risk that the approach cannot work. See §7.5.

## Key facts

| Item | Value |
|---|---|
| Game code | Dusklight (CC0), branch `vita`. Checkout `a69adc9`, **one commit past the `77705f8` pin** (that commit installs the borealis `log::Options::onFatal` hook). It carries **18 uncommitted edits** (checked 2026-12-09), incl. endian.h ARM LE, mods/api.h 64-bit-only checks, d_event_lib.h `_C` macro, main.h no process restart, audio/DspStub.cpp CRASH → no-op, heap sizes + root reserve + the `!TARGET_VITA` guard on the retail arena trim in m_Do_machine.cpp, JKRExpHeap `dataPtr` ordering, and the J3DJointTree null-deref fix |
| Backend today | Aurora WebGPU/Dawn (desktop) → **vitaGL/GXM** (Vita) |
| GX entry points the game calls | ~325 across `GX*`/`GD*` (per undefined-symbol scan), many via J3D `J3DGDWrite*` |
| Proven reference | ACGC (GameCube C decomp → Vita GX-HLE on vitaGL, 52 precompiled TEV shaders, playable) |
| Memory | `ATTRIBUTE2=12` → 365 MiB main; game wants 256 MiB MEM1 + 24 MiB MEM2 |

## Honesty

- Everything compiles, links and packages. **Nothing has run on a Vita.** In Vita3K (headless) the VPK installs,
  and with a user-supplied disc image in `ux0:data/tpvita/` the game **boots, reaches its main loop and renders
  frames** (bbox `(271,128)–(1008,671)`; after the 2026-11-02 texture-upload fix, 78,360–87,870 distinct
  colours per screenshot, up from ~1,600–4,000 while every texture upload was silently failing). Nobody has confirmed the
  rendered scene is the *correct* scene — there is no reference comparison against a real GameCube or the desktop
  build. Audio is disabled, and card saves, the pause menu and most content are untested. One unexplained
  intermittent crash remains (§7.1, ~1 run in 7); its size arithmetic is now sane
  (the retail arena trim that silently removed 24 MiB per run is guarded, arena 40 → 64 MiB) but the
  failing 3.0 GiB allocation itself is still unexplained and must not be described as solved. The GL
  replay has also run on the host against Mesa (synthetic scenes only, no game content, no vitaGL).
  See the M3 verification table.
- Two claims were **downgraded** after the DuskOnVita audit (§7.5): the J3DJointTree
  null dereference is real and fixed but *latent*, since that port ships byte-identical code and
  boots, so it is not established as our crash cause; and feasibility is no longer an open question,
  because that port runs on hardware at 12-28 FPS.
- **Not releasable as a binary yet.** vitaGL is LGPL-3.0-or-later and we link the prebuilt VitaSDK
  archive rather than a named source revision, so the relink right is not demonstrable. `NOTICE`
  records the two ways to fix it. Until then this is a source-only project.
- The Aurora `gfx/*` + `webgpu/*` layer is deeply wgpu-typed and is **not**
  carried to Vita; we implement the narrow surface the game + command processor
  actually need (state + draw + texture + TEV).
- Final FPS is unverified on hardware; multi-month effort for full playability.
