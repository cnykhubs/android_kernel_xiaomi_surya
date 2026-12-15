#!/system/bin/sh
. "$MODPATH/guard.sh" || abort 'Missing compatibility checks'
compatible "$MODPATH" || abort 'Incompatible device, ROM, stock files, or KernelSU'
set_perm "$MODPATH/post-mount.sh" 0 0 0755 || abort 'Cannot set post-mount permissions'
touch "$MODPATH/armed" || abort 'Cannot arm test'
ui_print '- Experimental one-boot trial, not a verified 64 MP fix.'
ui_print '- Leave disabled after trial; reboot again to restore stock.'
ui_print '- Do not enable QCFA or other camera modules.'
