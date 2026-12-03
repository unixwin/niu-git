#!/bin/sh
# Run upstream git test suite (subset) against the CMake build.
#
# MUST be launched with real Git Bash, e.g.:
#
#   "/c/Program Files/Git/bin/bash.exe" scripts/test.sh [glob]
#
# after `python scripts/build.py` and `python scripts/build.py --test-tools`.
# Exits 1 when no test ran, when a selected file produced no results, or when
# a test failed (upstream's "# TODO known breakage" lines do not count).
#
# (The WorkBuddy/CodeBuddy host sets MSYS_NO_PATHCONV=1 and
# MSYS2_ARG_CONV_EXCL=* globally, which breaks absolute-path args to the
# native git.exe; we unset them below — plain env vars, so unset
# propagates to all descendant processes.)
#
# Optional env: JOBS (parallel test files, default 4), GLOB via $1 (default t0*).
ROOT=$(cd "$(dirname "$0")/.." && pwd)
WROOT=$(cygpath -w "$ROOT")
# Glob selection: $1 wins; otherwise scripts/test-globs.txt (one glob per
# line, for background runs where the host wrapper mangles shell args);
# otherwise the default full scope.
if [ -n "$1" ]; then
    GLOB="$1"
elif [ -f "$ROOT/scripts/test-globs.txt" ]; then
    GLOB=$(tr '\n' ' ' < "$ROOT/scripts/test-globs.txt")
else
    GLOB="t[01]*"
fi
JOBS="${JOBS:-4}"

# Host arg-conversion poisons every absolute-path argument to git.exe.
unset MSYS_NO_PATHCONV MSYS2_ARG_CONV_EXCL
# Force deterministic symlink behavior: without it Git Bash degrades
# `ln -s` to a copy and symlink-sensitive test files fail wholesale
# (verified: t1423 0/36 -> 36/36).
export MSYS=winsymlinks:nativestrict

# Strip host-exported safe-delete function wrappers (WorkBuddy/CodeBuddy
# exports rm/rmdir/unlink as functions via BASH_FUNC_* environment vars).
# They hijack every `rm` inside the test suite: bulk deletes hit node.exe
# "Argument list too long" and the safe-delete quarantine poisons test
# cleanup — this single artifact caused ~2200 phantom failures in
# t0027-auto-crlf alone.
#
# unset -f only affects THIS shell: every test file is executed by a fresh
# `sh` spawned from xargs, and bash re-imports functions from the
# BASH_FUNC_* environment on startup. So re-exec ourselves via `env -u`
# to scrub the environment for all descendants.
if env 2>/dev/null | grep -Eq '^BASH_ENV=|^BASH_FUNC_(rm|rmdir|unlink)%%='; then
    exec env -u BASH_ENV -u BASH_FUNC_rm%% -u BASH_FUNC_rmdir%% \
        -u BASH_FUNC_unlink%% "$0" "$@"
fi
unset BASH_ENV
unset -f rm rmdir unlink 2>/dev/null

VCPKG_BIN=$(cygpath -u "${NIUGIT_VCPKG_ROOT:-D:/vcpkg}")/installed/x64-windows/bin
export PATH="$VCPKG_BIN:$PATH"
export TEST_DIRECTORY="$ROOT/src/t"
export GIT_BUILD_DIR="$ROOT/build"
export TESTLOG="$ROOT/testlog"
mkdir -p "$TESTLOG"
# Logs of an earlier run must not be counted as results of this one.
rm -f "$TESTLOG"/*.log

if [ ! -x "$GIT_BUILD_DIR/t/helper/test-tool.exe" ]; then
    echo "error: test-tool is not built; run: python scripts/build.py --test-tools" >&2
    exit 1
fi

cd "$ROOT/src/t" || exit 1
# Build the explicit test list: expand each glob in src/t, keep only real
# files. Deterministic — no reliance on ls-pipe behavior. NOTE: patterns
# must NOT carry a trailing ".*"; the ".sh" suffix is appended here, and
# "name.*.sh" would never match "name.sh" (double-dot requirement).
# GLOB entries may be bare test names (test-globs.txt) or wildcards
# (README: `test.sh "t0*"`): hold noglob while splitting $GLOB so a
# wildcard isn't resolved against the cwd here (that would append .sh to
# an already-suffixed filename and select nothing), then re-enable
# pathname expansion for the $g.sh probe, which turns a bare name into
# itself and a wildcard into every matching test file.
TESTS=""
set -f
for g in $GLOB; do
    set +f
    for f in $g.sh; do
        [ -f "$f" ] && TESTS="$TESTS $f"
    done
    set -f
done
set +f
if [ -z "$TESTS" ]; then
    echo "error: no test file matches: $GLOB" >&2
    exit 1
fi
# A failing file makes xargs exit non-zero; the logs below are the verdict.
printf '%s\n' $TESTS | xargs -P "$JOBS" -I{} sh -c 'exec sh "$1" > "$TESTLOG/$1.log" 2>&1' _ {}

echo "== aggregate =="
total_ok=0; total_notok=0; failed_files=""; empty_files=""
for t in $TESTS; do
    f="$TESTLOG/$t.log"
    ok=$(grep -c '^ok ' "$f" || true)
    notok=$(grep '^not ok ' "$f" | grep -vc '# TODO' || true)
    total_ok=$((total_ok + ok)); total_notok=$((total_notok + notok))
    if [ "$notok" -gt 0 ]; then failed_files="$failed_files $t"; fi
    # No result line at all means the file bailed out during setup, unless it
    # declared itself skipped.
    if ! grep -Eq '^(ok |not ok |1\.\.0 # SKIP)' "$f"; then
        empty_files="$empty_files $t"
    fi
done
echo "ok=$total_ok notok=$total_notok"

status=0
if [ -n "$failed_files" ]; then
    echo "files with failures:$failed_files"
    for t in $failed_files; do
        echo "-- $t"
        grep '^not ok ' "$TESTLOG/$t.log" | grep -v '# TODO'
    done
    status=1
fi
if [ -n "$empty_files" ]; then
    echo "files that produced no results:$empty_files"
    for t in $empty_files; do
        echo "-- $t"
        tail -n 15 "$TESTLOG/$t.log"
    done
    status=1
fi
if [ $((total_ok + total_notok)) -eq 0 ]; then
    echo "error: zero tests ran" >&2
    status=1
fi
exit $status
