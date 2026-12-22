#!/system/bin/sh

MODDIR=${0%/*}
LOG=$MODDIR/service.log

log_once() {
    state_file=$1
    message=$2
    previous=$(cat "$state_file" 2>/dev/null)
    if [ "$previous" != "$message" ]; then
        echo "$(date): $message" >> "$LOG"
        echo "$message" > "$state_file"
    fi
}

while true; do
    for policy in /sys/devices/system/cpu/cpufreq/policy*; do
        [ -d "$policy" ] || continue
        node="$policy/scaling_governor"
        [ -e "$node" ] || continue

        state_file="$MODDIR/.${policy##*/}.state"
        mode=$(stat -c %a "$node" 2>/dev/null)
        if [ "$mode" != 644 ]; then
            chmod 0644 "$node" 2>/dev/null
            mode=$(stat -c %a "$node" 2>/dev/null)
        fi

        if [ "$mode" = 644 ]; then
            log_once "$state_file" "$node is root-writable (mode 644)."
        else
            log_once "$state_file" "$node remains read-only (mode ${mode:-unknown}); chmod may be denied."
        fi
    done
    sleep 15
done
