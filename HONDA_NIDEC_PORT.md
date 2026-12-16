# Honda Nidec port on release-tizi

Current base: `openpilot v1.0` from commaai `release-tizi-staging`.

This branch is commaai `release-tizi` plus:

- Nidec gas interceptor (pedal on `0x200`/`0x201`)
- `EPS_MODIFIED` detection and tunes (Civic, CR-V 5G)
- Nidec longitudinal tuning: grade compensation, `accel / 4.0` gas, brake modifier
- a custom panda firmware build, needed because comma's signed firmware blocks the pedal command

Learned pedal factors are saved to `/data/honda_nidec_learning.json` every 60 s while driving.
Delete that file to reset learning. They're kept out of Params on purpose: new Params keys need a
rebuilt `libparams_c.so`, and release branches ship that prebuilt.

## Rebasing onto a new release-tizi

comma's release branches are squashed, so the new release shares no history with the old one. That
doesn't stop `git rebase --onto`, which replays patches and doesn't need a common ancestor:

```powershell
git fetch https://github.com/commaai/openpilot.git release-tizi-staging
git branch backup/release-tizi-honda-<old-version> release-tizi-honda   # keep the old tip
git rebase --onto FETCH_HEAD <old-base> release-tizi-honda   # <old-base> = the "openpilot vX.Y.Z" commit under ours
```

`git cherry-pick <old-base>..release-tizi-honda` onto a branch off the new release does the same
thing if you'd rather not move the branch ref.

**The safety code is a moving target.** In v1.0 comma moved every safety global into two structs
for the redundancy checks (`SafetyState` reached through the `safety` macro, `SafetySetup` through
`safety_setup`, both in `opendbc/safety/declarations.h`). Our additions live there now:
`safety_setup.honda_gas_interceptor` (set in `honda_nidec_init`, cleared in `honda_bosch_init`).
`SafetyState` is zeroed on mode init, `SafetySetup` is not, so a new setup field has to be assigned
in every init hook that can run. Expect these conflicts to need rewriting rather than merging; the
patch is only a handful of lines in `declarations.h`, `longitudinal.h` and `modes/honda.h`.

Check the result with the safety tests, which build `libsafety` themselves:

```bash
cd opendbc_repo && uv sync --extra testing && uv run unittest-parallel -j4 && uv run ruff check .
```

**Panda firmware commit** (`panda: build H7 firmware ...`): don't merge these binaries, they're
build output of the old safety code. Drop the commit (`git rebase --skip`, or
`git cherry-pick --skip`) and rebuild below. If you skip rebuilding, the stock firmware comes back:
brakes work, gas doesn't. Since v1.0, `panda/board/obj/gitversion.h` is no longer tracked; only
`version`, the two `.bin`s, `panda_h7.bin.signed` and the two `.elf`s are.

**Check that nothing our commits import went away.** Our UI commits reference files that existed in
the old base but that a new release may have deleted. A rebase happily carries the import across
with nothing behind it, `python -m compileall` still passes, and the device boots to a frozen logo
because `ui` dies on import and manager restarts it forever. This is what happened on the v1.0
rebase: `widgets/exp_mode_button.py` and its icons were gone. From the repo root:

```bash
grep -rhoE "^from (openpilot[a-zA-Z0-9_.]*) import" --include=*.py openpilot/ | awk '{print $2}' |
  sort -u | while read -r m; do p="${m//.//}"; [ -e "$p.py" ] || [ -d "$p" ] || echo "MISSING $m"; done
```

Same trap for assets: a `gui_app.texture("icons/foo.png", ...)` whose png the release deleted fails
at runtime, not at import. Grep the texture paths our commits add and check they exist under
`openpilot/selfdrive/assets/`.

And for params. `Params` validates every key against `common/params_keys.h` and raises
`UnknownKeyName`, so a key a release retired takes down whatever process touches it - that is how
the second boot hang happened, on `ExperimentalMode`, which v1.0 removed along with experimental
mode itself. This over-reports (any `dict.get("x")` matches) but it is quick to eyeball:

```bash
grep -rhoE '\.(get|get_bool|put|put_bool|remove)\("[A-Za-z0-9_]+"' --include=*.py openpilot/ |
  grep -oE '"[A-Za-z0-9_]+"' | tr -d '"' | sort -u |
  while read -r k; do grep -q "\"$k\"" openpilot/common/params_keys.h || echo "UNKNOWN $k"; done
```

`ruff check --select F openpilot/` is worth running too - it catches undefined names, which is the
same bug one layer up.

**After cherry-picking, check that comma didn't drop or move anything we rely on:**

- `CM_ "IMPORT _community.dbc";` is still the first line of the 7 Nidec DBCs in
  `opendbc_repo/opendbc/dbc/generator/honda/` (ilx_2016, rdx_2018, civic_touring_2016,
  clarity_hybrid_2018, crv_touring_2016, odyssey_exl_2018, odyssey_twn_2018)
- the modified EPS firmware strings `39990-TBA,A030` (Civic) and `39990-TLA,A040` (CR-V 5G)
  are in `opendbc_repo/opendbc/car/honda/fingerprints.py`
- `enableGasInterceptor` is still in `CarParams.deprecated` in `opendbc_repo/opendbc/car/car.capnp`
- `CHECKSUM_PEDAL` handling is still in `opendbc_repo/opendbc/can/dbc.py`

## Rebuilding the panda firmware

No separate toolchain install: panda's own `dev` extra ships
`comma-deps-gcc-arm-none-eabi` (13.2.1, the version comma builds with). This works on macOS and
Linux alike; the old WSL recipe is no longer needed.

```bash
cd panda
uv sync --all-extras                      # pulls scons, cppcheck and arm-none-eabi-gcc into panda/.venv
PATH="$PWD/.venv/bin:$PATH" PYTHONPATH=<repo>/opendbc_repo ./.venv/bin/scons -j8
cat board/obj/version                     # expect DEV-<commit>-DEBUG
```

**`PYTHONPATH` is not optional.** `panda/pyproject.toml` pins `opendbc` to a GitHub commit, and
`SConscript` builds against whatever `import opendbc` resolves to. Without the override you get a
firmware with stock Honda safety and no pedal support, which looks like a successful build. Check it:

```bash
./.venv/bin/python -c "import opendbc; print(opendbc.INCLUDE_PATH)"   # must be <repo>/opendbc_repo
```

and confirm the safety actually landed by preprocessing the firmware's translation unit:

```bash
./.venv/bin/arm-none-eabi-gcc -E -DSTM32H7 -DSTM32H725xx -DALLOW_DEBUG -DGITVERSION='"x"' \
  -DHEALTH_PACKET_VERSION=0U -DCAN_PACKET_VERSION_HASH=0U \
  -I. -Iboard/stm32h7/inc -I<repo>/opendbc_repo board/main.c | grep -c honda_gas_interceptor
```

The build is reproducible: two runs give byte-identical binaries.

Commit only the `panda_h7` artifacts. The build also rebuilds `body_h7` and
`tests/libpanda/libpanda.so`, which are tracked and must be reverted - the device has a panda, not
a body, and `libpanda.so` would become a macOS dylib. `panda/board/obj` is in `.gitignore` but its
files are tracked, so stage with `git add -u` (plain `git add` refuses on an ignored path):

```bash
git checkout -- panda/board/obj/body_h7 panda/board/obj/body_h7.bin.signed \
                panda/board/obj/bootstub.body_h7.bin panda/tests/libpanda/libpanda.so
git add -u panda/board/obj   # expect exactly 6 files: version, 2 .bin, .bin.signed, 2 .elf
git commit -m "panda: build H7 firmware with Honda Nidec gas interceptor safety"
```

`board/obj/cert.h` is regenerated but should come out unchanged; if it shows as modified it's a
line-ending artifact, `git checkout --` it.

### MISRA

The same venv has `cppcheck`, so both checks can run:

```bash
cd opendbc_repo/opendbc/safety/tests/misra && \
  PATH="<repo>/panda/.venv/bin:$PATH" ./test_misra.sh
cd panda/tests/misra && \
  PATH="<repo>/panda/.venv/bin:$PATH" PYTHONPATH=<repo>/opendbc_repo ./test_misra.sh
```

opendbc's passes. panda's reports one `misra-c2012-8.7` on `opendbc/safety/ignition.h`
(`ignition_can_reset`); that reproduces against a pristine v1.0 `opendbc_repo`, so it is upstream's.
Note panda's MISRA script runs a build of its own - rebuild with the right `PYTHONPATH` afterwards.

## Deploying

1. Run the Honda tests on the device:
   `cd /data/openpilot && PYTHONPATH=/data/openpilot /usr/local/venv/bin/python -m unittest opendbc.car.honda.tests.test_honda`
2. Replace the branch: `git push -f origin release-tizi-honda-new:release-tizi-honda`
3. On the device, while parked: `cd /data/openpilot && git fetch origin && git reset --hard origin/release-tizi-honda && sudo reboot`
4. pandad reflashes the panda on boot. Check that `/data/log/swaglog.*` contains `done flashing panda`.
   A failed flash can't brick the panda; it recovers through the ROM DFU loader.
