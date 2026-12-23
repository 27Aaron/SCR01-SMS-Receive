#!/system/bin/sh
MODDIR=${0%/*}
[ ! -e "$MODDIR/disable" ] && [ ! -e "$MODDIR/remove" ] || exit 0
"${KSU_BUSYBOX:-/data/adb/ksu/bin/busybox}" sh "$MODDIR/apply.sh" >/dev/null 2>&1 &
"${KSU_BUSYBOX:-/data/adb/ksu/bin/busybox}" sh -c '. "$1/common.sh"; watch_surfing_bypass' _ "$MODDIR" >/dev/null 2>&1 &
