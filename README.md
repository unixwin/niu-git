# niu-git

Native Windows Git without MSYS: the upstream git-for-windows source, rebuilt
with MSVC + CMake + vcpkg into a MinGit-style layout. `usr\bin\git.exe` (in
wpm/niubash's flat layout, or `mingw64\bin\git.exe` in the standalone zip) is
the real git binary — no POSIX emulation layer, no bundled bash or perl, no
launcher or shim hop. Shell-scripted git features (hooks, `git filter-branch`,
`git mergetool`, `git submodule`, ...) run through the `sh` found on `PATH`,
normally the one provided by [niubash](https://github.com/unixwin/niubash).

## Quick start

### Use it inside niubash

Current niubash bundles niu-git. In a default niubash session the bundled git
leads the effective `PATH`, so no setup is needed:

```sh
git --version
# git version 2.56.0.windows.4.niugit
```

### Install or refresh it with wpm

The published `niugit` package is available for Windows x64 and ARM64:

```sh
wpm update winuxcmd        # use WinuxCmd/wpm 1.1.10 or newer
wpm install niugit
wpm install niugit --force  # refresh an existing install
```

### Download the standalone zip

Release [`v2.56.0.3`](https://github.com/unixwin/niu-git/releases/tag/v2.56.0.3)
ships both architectures:

- x64: [`niu-git-2.56.0.windows.4-x64.zip`](https://github.com/unixwin/niu-git/releases/download/v2.56.0.3/niu-git-2.56.0.windows.4-x64.zip)
- ARM64: [`niu-git-2.56.0.windows.4-arm64.zip`](https://github.com/unixwin/niu-git/releases/download/v2.56.0.3/niu-git-2.56.0.windows.4-arm64.zip)

Unzip it and run `mingw64\bin\git.exe`, or put that directory on `PATH`. The
archive uses the MinGit-style layout: `mingw64/bin`, `mingw64/libexec`, and
`etc/gitconfig`.

## What ships

- Upstream baseline: git-for-windows `v2.56.0.windows.4`; distribution
  release: `v2.56.0.3`.
- Architectures: Windows x64 and ARM64. CI builds both on `windows-2025` and
  smoke-tests the ARM64 binary on a native `windows-11-arm` runner.
- TLS: schannel only; no OpenSSL is bundled.
- zlib and iconv are linked statically, so `git.exe` does not depend on
  `zlib1.dll` or `iconv-2.dll`.
- No MSYS2 runtime, bash, perl, Tcl/Tk, git-gui, or gitk.
- Perl-backed commands (`git send-email`, `git svn`, `git cvsimport`, ...) do
  not work: their scripts are present in `libexec/git-core`, but running one
  fails with `appears to be a git command, but we were not able to execute it`.
- `git grep -P` is not enabled; use WinuxCmd's `grep -P` when PCRE2 is needed.

## Compared with Git Bash

|  | Git Bash (Git for Windows) | niu-git |
|---|---|---|
| git binary | MSYS2 runtime + `cmd\git.exe` launcher | real git C source built with MSVC; no POSIX layer |
| `git --version` | 45-103 ms | **11-14 ms** |
| POSIX tools / shell | bundled (bash, coreutils, openssl, perl) | none bundled — `sh` and coreutils come from niubash/WinuxCmd |
| TLS | OpenSSL (bundled) or schannel | schannel only, no OpenSSL |
| perl commands (`send-email`, `svn`, `cvs*`) | bundled with perl | not available |
| `git grep -P` (PCRE2) | yes | no — use WinuxCmd's `grep -P` instead |
| git-gui / gitk (Tcl/Tk) | bundled | not shipped |
| credential helper | Git Credential Manager in Git for Windows' system gitconfig | deliberately unset in niu-git's system gitconfig; see below |
| ARM64 | yes | **yes — `v2.56.0.3` ships both `-x64.zip` and `-arm64.zip`** |

`git --version` carries both the upstream suffix and the distribution marker
(`2.56.0.windows.4.niugit`), so a bug report identifies both the base and the
rebuild.

## Credentials

A credential helper you configured yourself keeps working unchanged: niu-git
reads the same user and repository gitconfig files, so host-scoped helpers,
Git Credential Manager (GCM), and `gh auth git-credential` are still honored.

Inside a niubash session, when bundled niu-git leads the effective `PATH` and
no unscoped global `credential.helper` or `GIT_ASKPASS` is configured, niubash
automatically probes for a host GCM installation — including the `ucrt64`
layout used by current Git for Windows — and seeds it through
`GIT_CONFIG_COUNT`/`GIT_CONFIG_KEY_N`/`GIT_CONFIG_VALUE_N`. If no host GCM is
found, it falls back to niu-git's bundled `wincred` helper. Existing user
helpers are not overridden.

Standalone niu-git — invoked directly outside niubash, for example from
PowerShell, cmd, or an IDE — deliberately sets no `credential.helper` in
`etc/gitconfig`. Git consults helpers in system → global → local order, so a
system-level default would otherwise answer before a helper the user chose.
If you use standalone niu-git with private HTTPS remotes, choose a helper
explicitly:

```sh
git config --global credential.helper wincred                     # bundled helper
git config --global credential.helper manager                     # host GCM, if installed
git config --global credential.helper '!gh auth git-credential'   # GitHub CLI tokens
```

The bundled `wincred` helper is git's own small Windows Credential Manager
helper, built from `contrib/credential/wincred`; it reads the same
`git:<protocol>://<host>` credential entries that GCM writes.

## Speed

Startup cost of the `git` on `PATH`, measured on Windows x64 with a warm cache
(Python `subprocess` timing, 15 iterations, small repository, 2026-10):

| `git` on PATH | `git --version` | `git status --porcelain` |
|---|---:|---:|
| **niu-git (flat layout)** | **13.7 ms avg / 11.5 ms min** | **22.6 ms avg / 17.4 ms min** |
| Git for Windows `mingw64\bin\git.exe` | 51.3 ms avg | 30.6 ms avg |
| Git for Windows `cmd\git.exe` (the usual PATH entry) | 45.3 ms avg | 50.1 ms avg |
| `time git …` inside a MINGW64 Git Bash prompt | 73-103 ms real | — |

The difference is structural rather than tuning: niu-git starts one native
process. There is no MSYS runtime initialization, no `cmd\git.exe` launcher,
no fork, and — because the binary self-locates its payload — no wrapper hop.

## Patches carried

This repository is patch-only: upstream source is fetched during the build
and never committed. The current patch series in `patches/` is:

1. Tolerate a stale `http.sslBackend` left by another Git distribution on a
   single-backend schannel build.
2. Accept existing POSIX-shaped path arguments such as `/d/repo/...` without
   rewriting message payloads.
3. Self-locate the system prefix so the bare `usr\bin\git.exe` in wpm's flat
   layout finds its exec-path, templates, and system config.
4. Write CMake's `GIT-BUILD-OPTIONS` even when `BUILD_TESTING=OFF`, fixing a
   clean upstream CMake build.
5. Fail cleanly when a command needs a POSIX shell but no `sh` is on `PATH`.
6. Name the missing shebang interpreter instead of reporting the hook or
   script file itself when spawn fails.

## Build

CI is the builder of record. `.github/workflows/build-niugit.yml` builds x64
and ARM64 side by side, verifies the runtime layout, runs the launcher
differential suite on x64, packages both architectures, and smoke-tests ARM64
on a native ARM64 runner. It also has an upstream test step, which currently
runs no tests (see [Test](#test)).

For a local build you need Windows, Python, CMake, MSVC, vcpkg, and both `git`
and a POSIX `sh` on `PATH`. Set `NIUGIT_VCPKG_ROOT` when vcpkg is not at
`D:/vcpkg`; each architecture uses the `<arch>-windows` and
`<arch>-windows-static-md` triplets.

```sh
python scripts/build.py               # x64: fetch (if needed), patch, build into dist/
python scripts/build.py --prepare     # same, after re-extracting a fresh source tree
python scripts/build.py --arch arm64  # ARM64: collect into dist-arm64/
python scripts/check-dist.py dist --require-dumpbin
python scripts/check-dist.py dist-arm64 --require-dumpbin
```

`scripts/package.py` writes a deduped archive (one copy per unique file plus
`links.json`) and a fully expanded `-compat.zip`; `--verify` proves that the
materialized deduped tree is byte-identical to the compat tree. Installers
that do not materialize `links.json` should consume the compat archive.

## Test

After a build, run the curated upstream `t/` subset against it with a real Git
Bash. The suite needs that POSIX harness plus a perl (Strawberry if installed,
otherwise Git Bash's MSYS perl):

```sh
env -u MSYS_NO_PATHCONV -u MSYS2_ARG_CONV_EXCL -u MSYS \
  "/c/Program Files/Git/bin/bash.exe" scripts/test.sh
```

With no argument the list in `scripts/test-globs.txt` is run; a first argument
such as `"t0*"` selects bare test names or wildcards instead. Logs land in
`testlog/`.

`scripts/build.py` configures with `-DBUILD_TESTING=OFF`, so it does not build
upstream's `test-tool` helper. Without it every test file bails out with
`You need to build test-tool` and the script reports `ok=0 notok=0`. It also
exits 0 whatever happens, so the CI test step is green without testing
anything: read the logs, not the exit code.

Last recorded curated-subset baseline, from the 2.55.0 series: 2861 ok / 14
`# TODO known breakage` / 0 hard failures, with `t0001-init` at 102/103 (only the `includeIf.onbranch` re-init edge case fails).

The launcher differential suite is retained even though the flat layout no
longer ships a root launcher. Run it after a full build:

```sh
python scripts/build.py --entry-only
python scripts/test-launcher.py
```

It compares launcher and real-binary stdout, stderr, exit codes, HEAD message
bytes, reflog, and status in twin repositories.

## License

Upstream git is GPLv2. This repository contains only the patches, build
scripts, and packaging metadata needed to reproduce the distribution; the
upstream source tree is fetched, verified, and patched during the build.
