#!/bin/sh
set -eu

replay="$(realpath "$(dirname "$0")/replay.py")"
host_mount="$(readlink /proc/self/ns/mnt)"
host_net="$(readlink /proc/self/ns/net)"
exec unshare --user --map-root-user --mount --net --propagation private sh -eu -c '
  test "$(readlink /proc/self/ns/mnt)" != "$1"
  test "$(readlink /proc/self/ns/net)" != "$2"
  exec python3 -I -B "$3"
' sh "$host_mount" "$host_net" "$replay"
