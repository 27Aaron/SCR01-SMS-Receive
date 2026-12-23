#!/system/bin/sh
MODDIR=${0%/*}
"${KSU_BUSYBOX:-/data/adb/ksu/bin/busybox}" sh "$MODDIR/rollback.sh"
