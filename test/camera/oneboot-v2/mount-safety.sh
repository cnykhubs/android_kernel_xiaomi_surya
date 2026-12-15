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

same_tmpfs_mount() {
    [ "$#" -eq 3 ] && [ -r "$1" ] || return 1
    awk -v scratch="$2" -v target="$3" '
        $5 == scratch || $5 == target {
            type = ""
            for (i = 7; i < NF; ++i) if ($i == "-") { type = $(i+1); break }
            if ($5 == scratch) { sc++; sid=$3; stype=type; sroot=$4 }
            if ($5 == target) { tc++; tid=$3; ttype=type; troot=$4 }
        }
        END { exit !(sc == 1 && tc == 1 && sid == tid && stype == "tmpfs" &&
                     ttype == "tmpfs" && sroot == "/" && troot == "/cameraserver") }
    ' "$1"
}
