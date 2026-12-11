#!/bin/sh
set -eu

if [ "$#" -ne 2 ]; then
  printf '%s\n' 'Usage: sh run.sh /path/to/prometheus /path/to/promtool' >&2
  exit 2
fi

replay="$(realpath "$(dirname "$0")/replay.py")"
host_mount="$(readlink /proc/self/ns/mnt)"
host_net="$(readlink /proc/self/ns/net)"
exec unshare --user --map-root-user --mount --net --propagation private sh -eu -c '
  test "$(readlink /proc/self/ns/mnt)" != "$1"
  test "$(readlink /proc/self/ns/net)" != "$2"
  ip link set dev lo up
  shift 2
  exec python3 -I -B "$@"
' sh "$host_mount" "$host_net" "$replay" "$1" "$2"
