#!/bin/sh
export PYTHONUTF8=1 PYTHONIOENCODING=utf-8
case $0 in
    */*) script_dir=${0%/*} ;;
    *) script_dir=. ;;
esac
script_dir=$(CDPATH= cd -P "$script_dir" && pwd) || exit 3

try_python() {
    interpreter=$1
    shift
    case "$interpreter" in
        */[Ww][Ii][Nn][Dd][Oo][Ww][Ss][Aa][Pp][Pp][Ss]/*) return 1 ;;
    esac
    [ -x "$interpreter" ] && [ -f "$interpreter" ] || return 1
    "$interpreter" -B -E -S -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)' \
        >/dev/null 2>&1 || return 1
    exec "$interpreter" -B "$script_dir/doctor.py" "$@"
}

names="python3.13 python3.12 python3.11 python3 python"
if [ -n "$BROWSER_PILOT_PYTHON" ]; then
    try_python "$(command -v "$BROWSER_PILOT_PYTHON")" "$@"
fi
if [ -n "$HOME" ]; then
    for name in $names; do
        try_python "$HOME/.local/bin/$name" "$@"
    done
fi
for name in $names; do
    rest=$PATH:
    while [ -n "$rest" ]; do
        dir=${rest%%:*}
        rest=${rest#*:}
        [ -n "$dir" ] && try_python "$dir/$name" "$@"
    done
done
if [ "$1" = doctor ]; then
    host=auto mode=all json=no
    while [ "$#" -gt 0 ]; do
        case "$1" in
            --json) json=yes ;;
            --host) case "$2" in auto|codex|antigravity) host=$2 ;; esac ;;
            --mode) case "$2" in all|demo|test) mode=$2 ;; esac ;;
            --host=auto|--host=codex|--host=antigravity) host=${1#*=} ;;
            --mode=all|--mode=demo|--mode=test) mode=${1#*=} ;;
        esac
        shift
    done
    if [ "$json" = yes ]; then
        printf '{"schema_version":1,"host":"%s","mode":"%s","status":"NOT_INSTALLED","runtime_verified":false,"checks":[{"id":"python","status":"NOT_INSTALLED","required":true,"message":"Python 3.11+ required."}],"next_actions":["Set BROWSER_PILOT_PYTHON to a Python 3.11+ executable."],"duration_ms":0}\n' "$host" "$mode"
        exit 3
    fi
fi
echo "Python 3.11+ required. Set BROWSER_PILOT_PYTHON." >&2
exit 3
