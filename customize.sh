#!/system/bin/sh
MODDIR=$MODPATH
. "$MODDIR/common.sh"
firmware_guard && need_tools || abort 'Unsupported firmware/root or missing tools'
[ "$(hash "$PAYLOAD")" = "$CANDIDATE" ] || abort 'Payload hash mismatch'
pkg_apk >/dev/null || ui_print "Fossify Messages absent; first boot will fetch $FOSSIFY_URL"
set_perm_recursive "$MODPATH" 0 0 0755 0644
for s in boot-completed.sh apply.sh rollback.sh uninstall.sh; do set_perm "$MODPATH/$s" 0 0 0755; done
ui_print 'SCR01 SMS Receive staged; activation runs after SCRoot recovery.'
