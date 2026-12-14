#!/system/bin/sh
. "$MODPATH/guard.sh" || abort 'Missing checks'
compatible "$MODPATH" || abort 'Wrong ROM, non-stock camera files, QCFA armed, or incompatible KernelSU.'
set_perm "$MODPATH/post-mount.sh" 0 0 0755 || abort 'Cannot set post-mount permissions'
touch "$MODPATH/armed" || abort 'Cannot arm trial'
ui_print '- Single boot trial. Leave this module disabled after it runs.'
ui_print '- Do not install QCFA or other camera modules. Reboot again to revert.'
