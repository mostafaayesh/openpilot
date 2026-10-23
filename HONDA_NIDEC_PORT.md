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

**After cherry-picking, check that comma didn't drop or move anything we rely on:**

- `CM_ "IMPORT _community.dbc";` is still the first line of the 7 Nidec DBCs in
  `opendbc_repo/opendbc/dbc/generator/honda/` (ilx_2016, rdx_2018, civic_touring_2016,
  clarity_hybrid_2018, crv_touring_2016, odyssey_exl_2018, odyssey_twn_2018)
- the modified EPS firmware strings `39990-TBA,A030` (Civic) and `39990-TLA,A040` (CR-V 5G)
  are in `opendbc_repo/opendbc/car/honda/fingerprints.py`
- `enableGasInterceptor` is still in `CarParams.deprecated` in `opendbc_repo/opendbc/car/car.capnp`
- `CHECKSUM_PEDAL` handling is still in `opendbc_repo/opendbc/can/dbc.py`

## Rebuilding the panda firmware (WSL Ubuntu)

One-time setup (`arm-none-eabi-gcc` is already installed in WSL):

```bash
python3 -m venv ~/.venvs/panda-build && ~/.venvs/panda-build/bin/pip install scons
```

Build and sign. `sign.py` has Windows line endings, so scons can't run it directly; call it with
`python3`:

```bash
cd /mnt/c/Users/mostafa/Dev/openpilot/panda
export PYTHONPATH=/mnt/c/Users/mostafa/Dev/openpilot/opendbc_repo
export GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=safe.directory GIT_CONFIG_VALUE_0='*'
~/.venvs/panda-build/bin/scons -j8 board/obj/bootstub.panda_h7.bin board/obj/panda_h7/main.bin
SETLEN=1 python3 board/crypto/sign.py board/obj/panda_h7/main.bin board/obj/panda_h7.bin.signed board/crypto/certs/debug
cat board/obj/version   # expect DEV-<commit>-DEBUG
```

Clean up and commit only the firmware. `panda/board/obj` is in `.gitignore`, but its files are
tracked, so `git add` still picks up changes:

```powershell
git checkout -- panda/board/obj/cert.h   # only line endings change
Remove-Item -Recurse -Force panda/.sconsign.dblite, panda/board/board, panda/board/crypto/board, panda/board/stm32h7/board
git add panda/board/obj
git commit -m "panda: build H7 firmware with Honda Nidec gas interceptor safety"
```

## Deploying

1. Run the Honda tests on the device:
   `cd /data/openpilot && PYTHONPATH=/data/openpilot /usr/local/venv/bin/python -m unittest opendbc.car.honda.tests.test_honda`
2. Replace the branch: `git push -f origin release-tizi-honda-new:release-tizi-honda`
3. On the device, while parked: `cd /data/openpilot && git fetch origin && git reset --hard origin/release-tizi-honda && sudo reboot`
4. pandad reflashes the panda on boot. Check that `/data/log/swaglog.*` contains `done flashing panda`.
   A failed flash can't brick the panda; it recovers through the ROM DFU loader.
