#!/system/bin/sh

MODDIR=${0%/*}
LOG=$MODDIR/service.log

{
    echo "=== Surya CPUFreq governor permissions: $(date) ==="
    for policy in /sys/devices/system/cpu/cpufreq/policy*; do
        [ -d "$policy" ] || continue
        node="$policy/scaling_governor"
        [ -e "$node" ] || continue

        echo "--- $node"
        if chmod 0644 "$node"; then
            mode=$(stat -c %a "$node" 2>/dev/null)
            if [ "$mode" = 644 ]; then
                echo "Governor node is now root-writable (mode $mode)."
            else
                echo "chmod returned success but mode is ${mode:-unknown}; verify manually."
                ls -l "$node"
            fi
        else
            echo "chmod failed; governor sysfs remains read-only"
        fi
    done
} > "$LOG" 2>&1
