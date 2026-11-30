# LadybugDB release builds

> **Created by Claude, awaiting proofread.** Not reviewed by a human — do not submit or circulate as approved.

Prebuilt [LadybugDB](https://github.com/LadybugDB/ladybug) static libraries with the vector extension (HNSW index) linked in, for the platforms MeeFoundation's apps run on, Android among them (arm64 for phones, x86_64 for the emulator). mee-pdn's `graph-query-engine` crate links them instead of compiling LadybugDB itself.

This is not a fork. The repository holds no LadybugDB source: only the pins, two small patches, a harness that builds and tests the engine, and the release workflow. LadybugDB is developed upstream.

## Using a release

In a Cargo workspace that depends on the `lbug` crate, name the release in `.cargo/config.toml`:

```toml
[env]
LBUG_GITHUB_REPOSITORY = "MeeFoundation/ladybug"
LBUG_VERSION = "0.22.1-mee.1"
```

The `lbug` crate's build script downloads the archive for the build machine and links it. A build for Android sets `LBUG_LIBRARY_DIR`, `LBUG_INCLUDE_DIR` and `OPENSSL_DIR` to the unpacked `liblbug-static-android-arm64.tar.gz` (or `-x86_64` for the emulator) instead, since the crate picks an archive by the build machine. Without `OPENSSL_DIR`, the crate looks for OpenSSL in the build machine's library directories, and the link picks up that machine's libraries. The crate's build script does not re-run when `OPENSSL_DIR` changes, so after setting it for the first time run `cargo clean -p lbug` for the Android target.

Linking an archive needs, at least:

| archive | needs |
|---|---|
| Linux | glibc 2.38 and the libstdc++ of GCC 13.2 (Ubuntu 24.04, Debian 13, Fedora 39 or newer) |
| macOS | macOS 13.3; set `MACOSX_DEPLOYMENT_TARGET=13.3` or later for the Rust build, or the linker warns for every object |
| Android | API level 24 |

Each archive's `BUILD-INFO.json` records what it needs and what it was built from.

Releases are immutable and every archive carries a build provenance attestation:

```bash
gh attestation verify liblbug-static-linux-x86_64-compat.tar.gz --repo MeeFoundation/ladybug
```

## Making a release

1. Set the versions in `pins.env` (and `harness/Cargo.toml` when LadybugDB's version changes), and keep both lockfiles within the quarantine: `python3 -I scripts/check-pin-ages.py` names any crate version, or the extensions commit, younger than 7 days.
2. Run the Release workflow by hand (Actions, "Run workflow"). It builds every target, tests each where a runner can run it (the x86_64 Android archive on an emulator), mee-pdn's `graph-query-engine` tests included, and keeps the archives as the run's artifacts.
3. Push the tag `pins.env` names, `v<LBUG_VERSION>-mee.<MEE_RELEASE>`. The workflow does the same again and creates a draft release.
4. Check the draft's arm64 Android archive on a phone: with the phone attached over `adb`, unpack the archive and run `sh scripts/check-mee-pdn-android.sh <unpacked archive> arm64-v8a` (it needs the NDK in `ANDROID_NDK_HOME` and `cargo-ndk`). Then publish the draft.

To build one target locally: `sh scripts/build.sh x86_64-unknown-linux-gnu`, which leaves the archive in `dist/`.

The design, and what to ask upstream so this repository can be retired: [docs/design.md](docs/design.md).
