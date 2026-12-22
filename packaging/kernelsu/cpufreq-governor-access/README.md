# Surya CPUFreq Governor Access (KernelSU module)

The AnyKernel installer copies this module to
`/data/adb/modules/surya_cpufreq_governor_access`. At boot, its `service.sh`
attempts to change only each `scaling_governor` sysfs node's mode to `0644`,
allowing root-mediated tools to select a governor. It does not select a
governor, alter min/max frequencies, change SELinux policy, or modify
system/vendor partitions.

After reboot, inspect
`/data/adb/modules/surya_cpufreq_governor_access/service.log`. If `chmod` is
denied, the log reports that the node remains read-only; no SELinux changes are
attempted.

To undo, remove or disable the module in KernelSU Manager and reboot. The
original ueventd permissions will then apply again.
