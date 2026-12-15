#!/bin/sh
# Host-testable predicate only. This script does not mount or alter anything.
# The supplied mountinfo must be from init's namespace.
# Failing the check does not identify which mnt_may_suid condition failed.
safe_mount_flags() {
    [ "$#" -eq 2 ] || return 1
    [ -r "$1" ] || return 1
    awk -v target="$2" '
        $5 == target {
            count++
            n = split($6, opts, ",")
            for (i = 1; i <= n; ++i) if (opts[i] == "nosuid" || opts[i] == "noexec") bad = 1
        }
        END { exit !(count == 1 && !bad) }
    ' "$1"
}

same_namespaces() {
    [ "$#" -eq 4 ] && [ -n "$1" ] && [ -n "$2" ] && [ "$1" = "$2" ] &&
        [ -n "$3" ] && [ -n "$4" ] && [ "$3" = "$4" ]
}
