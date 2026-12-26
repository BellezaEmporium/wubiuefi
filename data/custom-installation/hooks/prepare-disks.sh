#!/bin/sh
set -eu

if [ "$#" -eq 0 ]; then
    echo "Usage: $0 disk.disk [...]" >&2
    exit 2
fi

map=/run/wubi-loop.map
: > "$map"

for disk do
    case "$disk" in
        *.disk) ;;
        *)
            echo "Not a .disk file: $disk" >&2
            exit 2
            ;;
    esac

    if [ -L "$disk" ] || [ ! -f "$disk" ]; then
        echo "Not a regular disk file: $disk" >&2
        exit 1
    fi

    if blkid -p "$disk" >/dev/null 2>&1; then
        :
    else
        status=$?
        if [ "$status" -ne 2 ]; then
            echo "Could not inspect $disk (blkid exited with $status)" >&2
            exit "$status"
        fi
        case "$disk" in
            */swap.disk|swap.disk) mkswap "$disk" ;;
            *) mkfs.ext4 "$disk" ;;
        esac
    fi

    loopdev=$(losetup -j "$disk" | cut -d: -f1)
    if [ -z "$loopdev" ]; then
        loopdev=$(losetup -f --show "$disk")
    fi
    printf '%s %s\n' "$disk" "$loopdev" >> "$map"
    echo "$disk -> $loopdev" >&2
done