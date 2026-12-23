#!/system/bin/sh
# SCR01 SMS Receive shared helpers. State is data, never shell code.
MODDIR=${MODDIR:-${0%/*}}; ROOT=${SCR01_ROOT:-}; STATE=$ROOT/data/adb/scr01_sms_receive_state; PROC=${SCR01_PROC:-$ROOT/proc}
TARGET=$ROOT/product/overlay/AccentColorCinnamon/AccentColorCinnamonOverlay.apk; PAYLOAD=$MODDIR/payload/AccentColorCinnamonOverlay.apk
IDMAP=$ROOT/data/resource-cache/product@overlay@AccentColorCinnamon@AccentColorCinnamonOverlay.apk@idmap
OVERLAY=com.android.theme.color.cinnamon; APP=org.fossify.messages; RULE_TAG=scr01-sms-module-v1
ORIGINAL=7a206d842ad6baa60a22e10df8b154dc92b76e4ee3f5006adfbca9c89e2d8f19; CANDIDATE=be3101f4bbae894aa86cbe9493e7c110f9d669967a1622e3f5bfc95dd36591cf
FIRMWARE=KDDI/SCR01_jp_kdi/SCR01:11/RP1A.200720.012/SCR01KDU1AVK2:user/release-keys
APN_NAME='SCR01 SMS module v1 IMS'; IMS=content://com.sec.ims.settings/imsswitch; CARRIERS=content://telephony/carriers
FOSSIFY_URL=https://github.com/FossifyOrg/Messages/releases/download/1.10.1/messages-25-foss-release.apk
FOSSIFY_SHA=af81e85e0e5442cf22d9669f43ecc42e39737389cff8fe91fd0ef58dab59703d
SURFING_SPECS='iptables:mangle:BOX_LOCAL iptables:nat:CLASH_DNS_LOCAL ip6tables:mangle:BOX_LOCAL ip6tables:mangle:CLASH_DNS_LOCAL'
CR=$(printf '\r'); LF=$(printf '\n '); LF=${LF% }; umask 077
log() { mkdir -m 0700 "$STATE" 2>/dev/null; printf '%s %s\n' "$(date '+%Y-%m-%d %H:%M:%S')" "$*" >> "$STATE/run.log"; }
die() { log "$*"; exit 1; }; fail() { printf '%s\n' "$*" >&2; return 1; }
say() { if command -v ui_print >/dev/null 2>&1; then ui_print "$*"; else printf '%s\n' "$*"; fi; }
run() { timeout -k 1s 15s "$@" 7>&- 8>&- 9>&-; }; module_on() { [ ! -e "$MODDIR/disable" ] && [ ! -e "$MODDIR/remove" ]; }
need_tools() { for t in nsenter sha256sum timeout getprop id cmd pm dumpsys content pidof readlink ls awk grep sync mount umount flock chcon chmod rm mkdir; do command -v "$t" >/dev/null 2>&1 || { fail "Missing tool: $t"; return 1; }; done; }
wait_for() { wf_n=$1; wf_s=${WAIT_TICK:-$2}; shift 2; while ! "$@"; do wf_n=$((wf_n - 1)); [ "$wf_n" -gt 0 ] || return 1; sleep "$wf_s" 2>/dev/null || sleep 1; done; }
provider() { p_out=$(run content "$@" 2>&1) || { fail "$p_out"; return 1; }; printf '%s\n' "$p_out" | grep -Eq '(^|[[:space:]])(Error[:[:space:]]|.*Exception[:[:space:]])' && return 1 || printf '%s\n' "$p_out"; }
put() { printf '%s\n' "$2" > "$STATE/$1.new" && mv "$STATE/$1.new" "$STATE/$1"; }
get() { [ -f "$STATE/$1" ] || return 0; v=; IFS= read -r v < "$STATE/$1" || true; printf '%s' "${v%"$CR"}"; }
boot_id() { [ -f "$PROC/sys/kernel/random/boot_id" ] && IFS= read -r v < "$PROC/sys/kernel/random/boot_id" && printf '%s' "${v%"$CR"}"; }
hash() { h=$(sha256sum "$1" 2>/dev/null) && [ -n "$h" ] && printf '%s\n' "${h%%[[:space:]]*}"; }
view_hash() { h=$(run nsenter -t "$1" -m -- sha256sum "$TARGET" 2>/dev/null) && [ -n "$h" ] && printf '%s\n' "${h%%[[:space:]]*}"; }
firmware_guard() { [ "$(id -u)" = 0 ] && [ "$(getprop ro.build.fingerprint)" = "$FIRMWARE" ]; }
lock() { exec 9> "$ROOT/data/adb/.scr01_sms_receive.lock" && flock -n 9 || { fail 'Another module transaction is running'; return 1; }; }
role() {
    out=$(run dumpsys role) || return 1; printf '%s\n' "$out" | awk -v app="$APP" '
    /user_id=|userId=/ { if(a) b=1; u=($0~/(user_id|userId)=0([^0-9]|$)/); u0=u0||u; a=0 }
    u && /name=/ { if(a) b=1; if($0~/name=android\.app\.role\.SMS([^A-Za-z0-9_.]|$)/){a=1; n++} }
    u && a && /holders=/ { sub(/^.*holders=/,""); gsub(/[][{}[:space:]]/,""); v=$0; a=0 }
    u && a && /^[[:space:]]*\}/ { a=0 }
    END { if(!u0||b||a||n>1) exit 1; if(v=="") print "null"; else if(v==app) print v; else exit 2 }'
}
app_enabled() { out=$(run dumpsys package "$APP") && printf '%s\n' "$out" | awk '/User 0:/{for(i=1;i<=NF;i++)if($i~/^enabled=[0-4]$/){print substr($i,9);n++}}END{if(n!=1)exit 1}'; }
switch_value() {
    out=$(provider query --uri "$IMS") && printf '%s\n' "$out" | awk -v k="$1" '
    { sub(/^Row: [0-9]+ /,""); m=split($0,f,", "); nm=""; en=""; for(i=1;i<=m;i++) if(f[i]~/^name=/) nm=substr(f[i],6); else if(f[i]~/^enabled=/) en=substr(f[i],9)
      if(nm==k && en~/^[01]$/){print en; n++} } END{if(n!=1)exit 1}'
}
preferred() { provider query --uri "$CARRIERS/preferapn" --projection _id:name:apn:numeric; }; apn_rows() { provider query --uri "$CARRIERS" --projection _id:name:apn:type:numeric --where "name='$APN_NAME'"; }
resource_true() { v1=$(run cmd overlay lookup android android:bool/config_sms_capable) && [ "${v1%"$CR"}" = true ] && v2=$(run cmd overlay lookup com.android.phone android:bool/config_sms_capable) && [ "${v2%"$CR"}" = true ]; }
phone_capable() { out=$(run dumpsys phone) && printf '%s\n' "$out" | grep -Eq 'isSmsCapable[=:][[:space:]]*true'; }
watched_pids() {
    printf '1\n'; for p in system_server zygote64 zygote com.android.phone com.google.android.permissioncontroller; do
        pids=$(pidof "$p" 2>/dev/null || true); case "$p:$pids" in system_server:|com.android.phone:) return 1;; esac
        for pid in $pids; do case "$pid" in ''|*[!0-9]*) return 1;; *) printf '%s\n' "$pid";; esac; done; done
}
lift_overlay() {
    chmod 0644 "$PAYLOAD" && chcon u:object_r:vendor_overlay_file:s0 "$PAYLOAD" && pids=$(watched_pids) || return 1
    bound_ns=; changed=0
    for pid in $pids; do
        id=$(readlink "$PROC/$pid/ns/mnt" 2>/dev/null || true); [ -n "$id" ] && case " $bound_ns " in *" $id "*) continue;; esac
        case "$(view_hash "$pid")" in "$CANDIDATE") ;;
            "$ORIGINAL") nsenter -t "$pid" -m -- mount -o bind "$PAYLOAD" "$TARGET" && [ "$(view_hash "$pid")" = "$CANDIDATE" ] || return 1; changed=1;;
            *) return 1;; esac
        [ -n "$id" ] && bound_ns="$bound_ns $id"
    done
    [ "$changed" = 0 ] && resource_true && return 0
    k=0; i=0; while ipids=$(pidof idmap2d 2>/dev/null) && [ -n "$ipids" ] && [ "$i" -lt 5 ]; do kill $ipids 2>/dev/null; k=1; sleep "${WAIT_TICK:-1}"; i=$((i + 1)); done
    [ "$k" = 1 ] && sleep "${WAIT_TICK:-1}"; rm -f "$IDMAP"; run cmd overlay disable --user 0 "$OVERLAY" >/dev/null 2>&1
    run cmd overlay enable --user 0 "$OVERLAY" >/dev/null && run cmd overlay dump "$OVERLAY" | grep -q 'STATE_ENABLED' && wait_for 15 0.2 resource_true
}
surfing_installed() { d=$ROOT/data/adb/modules/Surfing; [ -f "$d/module.prop" ] && [ ! -f "$d/remove" ]; }
surfing_present() { surfing_installed && [ ! -f "$ROOT/data/adb/modules/Surfing/disable" ]; }
surfing_rule() { "$1" -w 5 -t "$2" "$4" "$3" ${5:+$5} -m owner --uid-owner 1000 -m comment --comment "$RULE_TAG" -j RETURN >/dev/null 2>&1; }
surfing_op() {
    ( exec 8> "$ROOT/data/adb/.scr01_sms_surf.lock" && flock 8 || exit 1
      for s in $SURFING_SPECS; do t=${s%%:*}; r=${s#*:}; tb=${r%:*}; c=${r#*:}
          if [ "$1" = drop ]; then while surfing_rule "$t" "$tb" "$c" -D; do :; done
          elif surfing_present && ! surfing_rule "$t" "$tb" "$c" -C && "$t" -w 5 -t "$tb" -S "$c" >/dev/null 2>&1; then
              surfing_rule "$t" "$tb" "$c" -I 1 && log "Surfing bypass inserted: $t $tb $c" || log "Surfing bypass insert failed: $t $tb $c"; fi
      done )
}
ensure_surfing_bypass() { if surfing_present; then surfing_op add; elif [ "${1:-}" != quiet ]; then log 'Surfing not installed or disabled; bypass not applied'; fi; }; drop_surfing_bypass() { surfing_op drop; }
watch_surfing_bypass() {
    firmware_guard && need_tools && surfing_installed && exec 7> "$ROOT/data/adb/.scr01_sms_watch.lock" && flock -n 7 && wb=$(boot_id) || return 0
    trap 'exit 0' TERM INT
    while module_on && surfing_installed && [ "$(get rollback_boot)" != "$wb" ]; do
        surfing_present && [ "$(get rollback_boot)" != "$wb" ] && ensure_surfing_bypass quiet || true
        sleep "${SURFING_POLL_SEC:-5}"; done; log 'Surfing bypass watch stopped'
}
pkg_apk() { out=$(run pm path "$APP" 2>/dev/null) && case "$out" in package:*) v=${out#package:}; v=${v%%"$LF"*}; printf '%s\n' "${v%"$CR"}";; *) return 1;; esac; }
ensure_fossify() {
    pkg_apk >/dev/null && return 0
    staged=$ROOT/data/local/tmp/scr01-fossify-messages.apk; say "Fossify Messages absent; fetching $FOSSIFY_URL"; rm -f "$staged"
    ("${KSU_BUSYBOX:-$ROOT/data/adb/ksu/bin/busybox}" wget -q -O "$staged" "$FOSSIFY_URL" 2>/dev/null || wget -q -O "$staged" "$FOSSIFY_URL" 2>/dev/null) &&
        [ -f "$staged" ] && [ ! -L "$staged" ] || { rm -f "$staged"; say 'Download failed; install Fossify Messages manually and reboot'; return 1; }
    [ "$(hash "$staged")" = "$FOSSIFY_SHA" ] || { rm -f "$staged"; say 'Downloaded Fossify APK hash mismatch'; return 1; }
    out=$(timeout -k 5s 180s pm install -r --user 0 "$staged" 7>&- 8>&- 9>&- 2>&1); rc=$?; rm -f "$staged"
    [ "$rc" = 0 ] && apk=$(pkg_apk) && case "$out" in *Success*) true;; *) false;; esac && [ "$(hash "$apk")" = "$FOSSIFY_SHA" ] && { say 'Fossify Messages installed from the official release'; return 0; }
    pkg_apk >/dev/null && run pm uninstall "$APP" >/dev/null 2>&1; say "Fossify install failed: $out"; return 1
}
