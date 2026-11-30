# LadybugDB release builds: design

> **Created by Claude, awaiting proofread.** Not reviewed by a human — do not submit or circulate as approved.

This repository builds LadybugDB, the graph database behind mee-pdn's `graph-query-engine` crate, for every platform mee-pdn and its apps run on, with its vector extension linked in. It publishes the builds as immutable GitHub Releases with build provenance. mee-pdn names a release in its Cargo configuration, and the `lbug` crate downloads that release's archive when it builds, instead of compiling LadybugDB from source, which takes about 20 minutes per target. mee-pdn's CI does not change.

The repository holds no copy of LadybugDB's source. It holds the pins (`pins.env`), the two patches, a harness crate that builds and tests the engine, and the release workflow. It is not a fork, and it stops being needed on the day LadybugDB's own releases carry what is described here (see [Retiring this repository](#retiring-this-repository)).

## Why

LadybugDB's build does not belong in the mee-pdn monorepo. The graph query engine stays in mee-pdn; the database it links is built here, because:

- **Build time.** LadybugDB compiles for about 20 minutes on a developer machine, and every CI job that tests the engine would compile it again.
- **Complexity in the monorepo.** Building it in mee-pdn took two scripts, a `just` recipe, a CI step and a source tree outside git, none of it about mee-pdn.
- **A dependency is maintained by whoever takes it.** Linking LadybugDB means owning its build for our platforms. This repository is where that ownership lives, visibly.
- **No binaries in git.** GitHub builds for each operating system and architecture and publishes the results as release assets; developers fetch a release by a pinned version.

## What upstream publishes, and what is missing

LadybugDB's release v0.22.1 (`LadybugDB/ladybug`, published 2026-10-28) is immutable and carries static libraries for Linux (x86-64 and aarch64, in `compat` and `perf` variants), macOS (x86-64 and arm64) and Windows (x86-64 and arm64). mee-pdn cannot use them as they are:

| need | upstream v0.22.1 |
|---|---|
| The vector extension (HNSW index) linked into the engine | Not linked in. On desktop the engine downloads extensions at run time; on a phone it cannot. |
| Android arm64 | No archive. The C API also does not compile against the NDK's C++ library, which lacks `std::atomic_ref`. |

The `lbug` crate, though, already knows how to use a release: given `LBUG_GITHUB_REPOSITORY` and `LBUG_VERSION`, its build script downloads `liblbug-static-<system>-<architecture>.tar.gz` from that repository's release `v<version>` and links it. This repository's releases use the same names and layout, so the crate takes them as it takes upstream's.

## What a release contains

### Targets

| Rust target | archive | used by | built on | tested on |
|---|---|---|---|---|
| `x86_64-unknown-linux-gnu` | `liblbug-static-linux-x86_64-compat.tar.gz` | developers and mee-pdn's CI | Linux x86-64 runner | the runner |
| `aarch64-unknown-linux-gnu` | `liblbug-static-linux-aarch64-compat.tar.gz` | ARM Linux hosts | Linux arm64 runner | the runner |
| `aarch64-apple-darwin` | `liblbug-static-osx-arm64.tar.gz` | developers on a Mac | macOS arm64 runner | the runner |
| `aarch64-linux-android` | `liblbug-static-android-arm64.tar.gz` | the phone apps | Linux x86-64 runner with the NDK | a phone, before the release is published (below) |
| `x86_64-linux-android` | `liblbug-static-android-x86_64.tar.gz` | apps on the Android emulator | Linux x86-64 runner with the NDK | an x86_64 emulator on the runner, at API 24 |

The Linux archives carry upstream's `compat` name, the variant the crate asks for by default: `compat` runs on any x86-64 or arm64 processor, while upstream's `perf` variant also uses 16-byte atomic operations. No `perf` variant is built. iOS and Windows are left out: nothing that links the engine builds for them yet. Adding a target is a line in the workflow's matrix and one in `scripts/package.sh`.

### What linking an archive needs

| archive | needs at least | set by |
|---|---|---|
| Linux | glibc 2.38 and the libstdc++ of GCC 13.2 (`GLIBCXX_3.4.32`): Ubuntu 24.04, Debian 13, Fedora 39 or newer | LadybugDB's C++20 code |
| macOS | macOS 13.3 | `MACOSX_DEPLOYMENT_TARGET` in `pins.env` |
| Android | API level 24 | `ANDROID_API` in `pins.env` |

LadybugDB uses `std::format` and `std::to_chars` throughout, which need the libstdc++ of GCC 13. That sets the Linux floor, and building against an older glibc would gain nothing: the four functions that need glibc 2.38 (`__isoc23_strtol` and its relatives) come with every system that ships GCC 13's libstdc++, and the rest of the engine needs glibc 2.33. `scripts/check-archive.py` measures both from the archive's undefined symbols when it is packed, records them in `BUILD-INFO.json`, and fails the build if they exceed `LINUX_GLIBC_MAX` and `LINUX_GLIBCXX_MAX`, so a runner image that moves to a newer compiler cannot raise the floor unnoticed. For macOS it checks that every object in the archive is built for `MACOSX_DEPLOYMENT_TARGET`. A Rust build that links the macOS archive sets the same `MACOSX_DEPLOYMENT_TARGET` or a later one; with Rust's default, the linker warns once for every object.

### One archive per target

The layout is flat, as upstream's is, because the `lbug` crate takes the archive's directory both for the library and for the headers:

```
liblbug.a            the engine, its bundled libraries, and the vector extension merged in
lbug.h               the C API header
lbug.hpp             the single-file C++ header
libssl.a             Android only: OpenSSL 3, which LadybugDB needs and Android does not offer
libcrypto.a          Android only
BUILD-INFO.json      what the archive was built from and with
LICENSES/            LadybugDB, its extensions, its bundled libraries, OpenSSL
```

The vector extension's archive is merged into `liblbug.a`. The `lbug` crate links `liblbug.a` whole (`+whole-archive`), so the extension's objects, and the registration that loads it with the database, reach every binary built against the crate, an Android library included, with nothing for the consumer to add.

`BUILD-INFO.json` records the release tag, the target, what linking the archive needs (above), the `lbug` crate version and its crates.io checksum, the extensions commit, the patches, the CMake build type, `rustc` and the C++ compiler, and for Android the NDK version, the API level and the C++ library (`c++_shared`).

**Example:** the Android archive of `v0.22.1-mee.1` records `lbug` 0.22.1, extensions commit `119912e604ebbaad64072a701698d6fcf4140051`, NDK 27.1.12297006, API 24 and `c++_shared`. An app built with another NDK major version links another C++ library and must not use it.

### Tags

A release is tagged `v<LadybugDB version>-mee.<n>`, for example `v0.22.1-mee.1`; `pins.env` names both parts, and the workflow refuses a tag that does not match. The number after `mee.` starts at 1 for each LadybugDB version and goes up when anything else changes: the extensions commit, a patch, the NDK, a target added. A tag is never reused.

### Each release also carries

- `SHA256SUMS`, the digest of every archive.
- A build provenance attestation for every archive, made in the job that built it, so `gh attestation verify <archive> --repo MeeFoundation/ladybug` proves which workflow run, commit and runner produced it.
- The release attestation GitHub makes when an immutable release is published.

## How a release is built

### Inputs, all pinned here

- **The engine's source:** the `lbug` crate from crates.io at the version `pins.env` names, whose `lbug-src` directory is the engine the crate's Rust bindings were written against. Cargo checks it against the crates.io index's checksum, which `harness/Cargo.lock` records. It is the tree mee-pdn built from source before, so moving the build here changes nothing in the engine.
- **The extensions:** `github.com/ladybugdb/extensions` at the commit LadybugDB pins, with `extension_config.cmake` set to `add_static_link_extension(vector)` and nothing else.
- **Two patches**, both applied by `scripts/assemble-source.sh`, both worth offering upstream:
  - The C API swaps a database's and a connection's handle with `std::atomic_ref`, which the NDK's C++ library lacks; where it is missing, the compiler's own `__atomic_exchange_n` does the same (`scripts/lbug_ndk_atomic_ref.py`).
  - The extensions' CMake writes each archive into the source tree, where one target's build overwrites another's; the patch writes it into the build directory as `libvector_static.a`.
- **Toolchains:** the Rust toolchain mee-pdn uses (`harness/rust-toolchain.toml`), the NDK version and API level, the macOS deployment target, OpenSSL for Android, and the runner images. OpenSSL is built by the `openssl-src` crate at the version `pins.env` names, as Rust's `openssl` crate builds it, through the small project in `android/openssl`, whose `Cargo.lock` fixes every crate that build runs.
- **The crates that run during the build**, fixed by `harness/Cargo.lock` and `android/openssl/Cargo.lock`: the `cc`, `cmake` and `cxx-build` crates and their dependencies compile and drive the engine's build, so they are as much an input as the engine's source.

### The quarantine

Every crate version in the two lockfiles, and the extensions commit, must be at least 7 days older than the commit a release is built from (`QUARANTINE_DAYS` in `pins.env`). A compromised release, published with a stolen token or by a maintainer turned hostile, is usually found and yanked within days, and the quarantine keeps it out of a release for that time. mee-pdn applies the same rule to its own `Cargo.lock`. `scripts/check-pin-ages.py` reads each version's publish time from the crates.io index (its `pubtime` field) and the commit's date from GitHub, and the release workflow runs it before anything is built.

**Example:** `v0.22.1-mee.1` was built before the check existed, from a commit of 2026-11-27, and its lockfile held `cc` 1.12.0, published that morning, and four other crates under 7 days old. `v0.22.1-mee.2` pins `cc` 1.11.3 (2026-11-20) instead; the check run against `mee.1`'s commit names all five.

A lockfile is regenerated with `cargo update`, then any version the check refuses is moved back with `cargo update -p <crate> --precise <version>` to the newest one outside the quarantine.

### Built through the `lbug` crate itself

`scripts/build.sh <target>` assembles the source, then runs a release build of the crate in `harness/`, which depends on `lbug = "=<version>"` and points the crate's source build at the assembled tree. Building through the crate, rather than calling CMake directly, keeps every CMake definition and compiler flag the one a source build of the crate uses. `scripts/package.sh <target>` then merges the extension into the engine's archive, adds the headers, licences and `BUILD-INFO.json`, and writes `dist/<archive>.tar.gz`.

For Android the build goes through `cargo ndk`, with the NDK's CMake toolchain wrapped by `android/android.toolchain.cmake`, which points LadybugDB's search for OpenSSL at the Android build of OpenSSL and away from the build machine's.

### Checked before it is published

Two test suites run against every archive whose code a runner can run: Linux x86-64, Linux arm64 and macOS. A job whose tests fail publishes nothing.

- `harness/tests/vector.rs`, a smoke test, opens a database, creates a vector index, adds three vectors and checks the two nearest come back in order.
- mee-pdn's `graph-query-engine` tests, about 50 of them, run against the packed archive by `scripts/check-mee-pdn.sh`: it fetches mee-pdn at `MEE_PDN_COMMIT` and points the `lbug` crate at the archive through `LBUG_LIBRARY_DIR` and `LBUG_INCLUDE_DIR`. They exercise the archive the way its main consumer does: bulk loads, catch-up, queries, the vector index.

Android code runs on a hosted runner only in an emulator, and an emulator needs KVM, which only the x86-64 Linux runners offer: the arm64 Linux runners do not expose it, and the macOS runners allow no nested virtualisation. So the x86_64 Android archive is tested on the runner: `scripts/android-emulator.sh` boots an x86_64 emulator at API 24, the oldest level the archives claim, and `scripts/check-mee-pdn-android.sh` builds mee-pdn's `graph-query-engine` tests for it against the archive and runs them over `adb`. That checks everything the Android build does differently from the desktop ones (the NDK, the `atomic_ref` patch, OpenSSL for Android, `c++_shared`, bionic), on another processor than the phones'.

The arm64 archive, the one the phones run, is checked on a phone. The workflow therefore creates a **draft** release; drafts stay editable. Before publishing, a person runs the same script with the phone attached, against the draft's arm64 archive: `sh scripts/check-mee-pdn-android.sh <unpacked archive> arm64-v8a`. Publishing the draft makes the release immutable: from then on its assets and its tag cannot change.

### The workflow, in order

1. A push of a tag `v*-mee.*` starts `.github/workflows/release.yml`.
2. A first job checks the tag against `pins.env` and every pin against the quarantine.
3. One job per target builds, runs the smoke test where it can, packs the archive (checking what linking it needs), runs mee-pdn's tests against it where it can (on an emulator for x86_64 Android), and attests its provenance.
4. A last job collects the archives, writes `SHA256SUMS`, and creates the draft release with all of them.
5. A person checks the arm64 Android archive on a phone and publishes the draft.

Started by hand from the Actions tab, the same workflow is a dry run: it checks the pins, builds and tests every target, and keeps the archives as the run's artifacts, but attests nothing and creates no release. A dry run before tagging finds what would fail the release, and its arm64 Android artifact can go through the phone check before the tag exists.

The repository's settings turn on immutable releases and protect `v*` tags.

### Building locally

`sh scripts/build.sh x86_64-unknown-linux-gnu` produces the same archive in `dist/`. It needs CMake, a C++ compiler and OpenSSL 3's development files; the Android build also needs the NDK (`ANDROID_NDK_HOME`) and `cargo-ndk`.

## How mee-pdn uses a release

### Two settings, nothing else

mee-pdn's root `.cargo/config.toml` names the release:

```toml
[env]
LBUG_GITHUB_REPOSITORY = "MeeFoundation/ladybug"
LBUG_VERSION = "0.22.1-mee.1"
```

The `lbug` crate's build script then downloads the archive for the build machine from that release, into its own build directory, and links it. Nothing runs before cargo: no script, no `just` recipe, no CI step. A clean build downloads the archive once; CI's cache of `target/` keeps it.

Because the archive arrives already built, nothing in mee-pdn depends on CMake any more. Linking still needs OpenSSL 3 on Linux and macOS, as the engine always did.

**What the download trusts.** The `lbug` crate checks no digest. An immutable release stands in for one: once published, no asset of the release can be replaced, and its tag cannot be moved. The repository must therefore stay public, so that every developer and CI can download without a token, and its releases immutable.

### Android

The `lbug` crate picks an archive by the build machine's system, so a build for Android on Linux would fetch the Linux archive. A build for Android names the Android archive itself: it downloads `liblbug-static-android-arm64.tar.gz`, checks it against the release's `SHA256SUMS`, and sets `LBUG_LIBRARY_DIR`, `LBUG_INCLUDE_DIR` and `OPENSSL_DIR` to its directory, which the crate then links in place of any download. `OPENSSL_DIR` matters as much as the other two: without it, the crate adds the build machine's library directories (`/usr/lib/x86_64-linux-gnu` among them) to the link, ahead of the NDK's, and the Android link fails on the build machine's `libc` and `libstdc++`. An application that builds the engine for Android does this in its own build. mee-pdn's own Android build (`pdn-mobile`) does not link the engine.

### What left mee-pdn

| before, in mee-pdn | now |
|---|---|
| `scripts/lbug-vector-source.sh` | `scripts/assemble-source.sh` here |
| `scripts/lbug_ndk_atomic_ref.py` | `scripts/lbug_ndk_atomic_ref.py` here |
| `just lbug-vector-source`, and its two CI steps | nothing: the `lbug` crate downloads the release |
| `LBUG_BUILD_FROM_SOURCE`, `LBUG_SOURCE_DIR` in `.cargo/config.toml` | `LBUG_GITHUB_REPOSITORY`, `LBUG_VERSION` |
| the crate's `build.rs`, linking the extension's archive | nothing: the extension is inside `liblbug.a` |
| `[profile.dev.package.lbug] opt-level = 3` | nothing: the engine arrives optimized |

## Advisories

A consuming workspace's `cargo deny` sees the `lbug` crate and nothing compiled into an archive: not the engine's bundled C++ libraries (each named in the archive's `LICENSES/`), not the vector extension, and not OpenSSL in the Android archive. Their advisories are this repository's to follow, from LadybugDB's security advisories on GitHub, the extensions repository, OpenSSL's vulnerability list, and the bundled libraries' own projects.

An advisory is answered the way mee-pdn answers one for a crate:

- **It reaches an archive** (the affected code is compiled in, and the engine can reach it): a new `-mee.<n>` release takes the fix at once, even inside the quarantine, together with a review of the fix's diff, recorded in the release's notes. A fix answering an advisory is where a backdoor would ride, because the advisory makes the upgrade look mandatory; the review is what lets it in early.
- **It reaches none**: the fix waits for the quarantine like any update, and the advisory is listed below with why it does not apply and the date its fix clears the quarantine. By that date the fix is taken, or the entry is argued again with a new date.

No advisory is listed yet.

## Upgrading LadybugDB

1. Here: change `pins.env` and `harness/Cargo.toml` to the new version and the extensions commit LadybugDB pins, regenerate `harness/Cargo.lock` within the quarantine, check that both patches still apply or are no longer needed, run the workflow by hand as a dry run, and push a tag `v<new version>-mee.1`.
2. Here: check the draft's arm64 Android archive on a phone, then publish it.
3. In mee-pdn: change `lbug = "=<new version>"` in the crate's `Cargo.toml` and `LBUG_VERSION` in `.cargo/config.toml`, in one pull request, so the crate's bindings and the library they link come from the same version. Other workspaces that link the engine follow.

A mismatch between the bindings and the archive shows at compile or link time, never silently: the bindings compile against the archive's own headers.

## Retiring this repository

The best outcome is that LadybugDB publishes this itself. What to ask of LadybugDB's maintainers:

- Static archives with the vector extension linked in, or the extension's static archive beside the engine's, for each platform they already publish.
- An Android arm64 archive, with the `atomic_ref` fallback merged upstream.
- The extension archive written into the build directory, with that patch merged upstream.

Once a LadybugDB release carries all of it, mee-pdn's `.cargo/config.toml` names `LadybugDB/ladybug` and its version, and this repository is archived with a note pointing there.

## Open questions

- **Who administers the repository**: turns on immutable releases, protects `v*` tags, and publishes drafts after the phone check.
- **Who contacts LadybugDB's maintainers**, and whether a shared community channel exists.
- **The repository's name.** `MeeFoundation/ladybug` carries upstream's name, which can read as a fork; the README says what it is, but a name such as `ladybug-builds` would say it before anyone opens it. Renaming changes `LBUG_GITHUB_REPOSITORY` in every workspace that names this repository.
- **Targets beyond the five above**: iOS when an iOS app links the engine, and Windows.
- **OpenSSL for Android after 3.6.3.** The `openssl-src` crate's last OpenSSL 3 release is 300.6.1+3.6.3 (2026-06-09); its later releases pack OpenSSL 4.0. A fix for OpenSSL 3.6 would therefore need another way to build OpenSSL, or a move to 4.0, which LadybugDB has not been tried against. When the OpenSSL project ends its support for 3.6 decides how soon.
- **mee-pdn's commit for the tests.** `MEE_PDN_COMMIT` points at a commit of mee-pdn's `draft/graph-query-engine` branch, since the crate is not on mee-pdn's `main` yet. Once it is, the pin moves to a commit on `main`, which stays fetchable after the branch is deleted.
