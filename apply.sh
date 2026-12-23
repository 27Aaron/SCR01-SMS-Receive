#!/system/bin/sh
# Idempotent per-boot convergence: overlay, SMS role, IMS link, phone cache.
MODDIR=${0%/*}; . "$MODDIR/common.sh"; module_on || exit 0
firmware_guard && need_tools && lock || exit 1
mkdir -m 0700 "$STATE" 2>/dev/null; chmod 0700 "$STATE" 2>/dev/null; rm -f "$STATE/rollback_boot"
[ "$(hash "$PAYLOAD")" = "$CANDIDATE" ] && boot=$(boot_id) || die 'Payload hash mismatch'
if [ "$(get active_boot)" = "$boot" ] && [ "$(get transaction)" = committed ] && [ "$(app_enabled 2>/dev/null)" != 2 ] &&
   resource_true 2>/dev/null && phone_capable 2>/dev/null && [ "$(role 2>/dev/null)" = "$APP" ]; then
    ensure_surfing_bypass; exit 0
fi
boot_ready() {
    module_on || exit 0; [ "$(getprop sys.boot_completed):$(getprop gsm.sim.state)" = 1:LOADED ] || return 1
    s=$(run dumpsys activity services com.scr01.scroot) || return 1; ! printf '%s\n' "$s" | grep -Eq 'ServiceRecord.*(AutoRootService|ManualFlowGuardService)'
}
read_role() { cur_role=$(role 2>/dev/null); rr=$?; [ "$rr" = 0 ] || [ "$rr" = 2 ]; }
check_role() { wait_for 5 1 read_role; [ "$rr" = 0 ] || { [ "$rr" = 2 ] && die 'Another package holds the SMS role' || die 'Cannot read SMS role state'; }; }
wait_for 90 2 boot_ready || die 'Readiness wait failed'; ensure_fossify || die 'Fossify Messages unavailable'
check_role
cur_en=$(app_enabled) && [ "$cur_en" != 2 ] || { [ "${cur_en:-}" = 2 ] && die 'Fossify is disabled by the user; enable it first' || die 'Cannot read Fossify enabled state'; }
if [ ! -f "$STATE/installed" ]; then
    b_volte=$(switch_value volte 2>/dev/null) || b_volte=unknown; b_smsip=$(switch_value smsip 2>/dev/null) || b_smsip=unknown
    put firmware "$FIRMWARE" && put role "$cur_role" && put enabled "$cur_en" && put volte "$b_volte" && put smsip "$b_smsip" && put installed 1 && sync || exit 1
    log "Baseline recorded: role=$cur_role enabled=$cur_en volte=$b_volte smsip=$b_smsip"
fi
[ "$(get firmware)" = "$FIRMWARE" ] || die 'Firmware changed since baseline'
sim=$(getprop gsm.sim.operator.numeric)
case "$sim" in [0-9][0-9][0-9][0-9][0-9]|[0-9][0-9][0-9][0-9][0-9][0-9]) owned=$(get apn_numeric); [ -z "$owned" ] || [ "$owned" = "$sim" ] || die 'SIM changed since the owned APN insert; run rollback.sh first';;
    *) log "No well-formed SIM numeric ('$sim'); IMS APN skipped"; sim=;; esac
lift_overlay || { sleep "${WAIT_TICK:-3}" 2>/dev/null || sleep 3; lift_overlay; } || die 'Overlay enable or resource lookup failed'
check_role
if [ "$cur_role" != "$APP" ]; then
    role_ok() { [ "$(role 2>/dev/null)" = "$APP" ]; }
    run pm disable-user --user 0 "$APP" >/dev/null 2>&1; run pm enable --user 0 "$APP" >/dev/null 2>&1
    wait_for 10 1 role_ok || { run cmd role add-role-holder --user 0 android.app.role.SMS "$APP" >/dev/null 2>&1; wait_for 10 1 role_ok; } || die 'Role bootstrap failed'
    put role_changed 1 || exit 1
    [ "$(get enabled)" = 0 ] && { run pm default-state --user 0 "$APP" >/dev/null && wait_for 5 0.4 role_ok || die 'Role lost while restoring enabled state'; }
    log "SMS role bootstrapped to $APP"
fi
if [ -n "$sim" ] && ! apn_rows 2>/dev/null | grep -q '^Row:'; then
    mnc=${sim#???}; mcc=${sim%"$mnc"}
    put apn_numeric "$sim" && put apn_requested 1 && provider insert --uri "$CARRIERS" --bind "name:s:$APN_NAME" --bind apn:s:ims --bind type:s:ims \
        --bind "numeric:s:$sim" --bind "mcc:s:$mcc" --bind "mnc:s:$mnc" --bind protocol:s:IPV4V6 --bind roaming_protocol:s:IPV4V6 --bind carrier_enabled:b:true >/dev/null 2>&1 &&
        log "Owned IMS APN inserted (numeric=$sim)" || log 'IMS APN insert failed (non-fatal)'
fi
for svc in volte smsip; do
    val=$(switch_value "$svc" 2>/dev/null) || { log "Cannot read $svc switch (non-fatal)"; continue; }
    [ "$(get "$svc")" = unknown ] && [ ! -f "$STATE/${svc}_changed" ] && put "$svc" "$val"
    [ "$val" = 1 ] && continue
    if [ "$val" = 0 ] && [ "$(get "$svc")" = 0 ]; then put "${svc}_changed" 1 || continue; fi
    provider update --uri "$IMS" --bind "service:s:$svc" --bind enabled:b:true >/dev/null 2>&1 || log "$svc enable failed (non-fatal)"
done
if ! phone_capable || [ "$(get phone_restart_boot)" != "$boot" ]; then
    [ "$(get phone_restart_boot)" != "$boot" ] || die 'Phone capability false after an earlier restart'
    home_ok() { out=$(run dumpsys activity activities 2>/dev/null) && printf '%s\n' "$out" | awk '/^  Stack #|\* Task\{/{h=0} /Resumed.*com\.samsung\.android\.mhshome\/\.MainActivity/{ok=1;exit} /\* Hist #[0-9]+: ActivityRecord\{/{h=($0!~/FallbackHome/);t=0;d=0} h&&/mActivityType=home/{t=1} h&&(/state=RESUMED/||/firstWindowDrawn=true/){d=1} h&&t&&d{ok=1;exit} END{exit !ok}'; }
    wait_for 45 2 home_ok || log 'Launcher activity not resumed before phone restart; continuing anyway'
    pid=$(pidof com.android.phone) && [ "$(view_hash "$pid")" = "$CANDIDATE" ] || die 'Phone process missing or view mismatch'
    put phone_restart_boot "$boot" && kill -TERM "$pid" || exit 1
    phone_up() { np=$(pidof com.android.phone 2>/dev/null) && [ -n "$np" ] && [ "$np" != "$pid" ] && [ "$(getprop gsm.sim.state)" = LOADED ] && phone_capable && resource_true; }
    wait_for 45 1 phone_up || die 'Phone restart recovery failed'
fi
resource_true && phone_capable && [ "$(role 2>/dev/null)" = "$APP" ] || die 'Final verification failed'
ensure_surfing_bypass; pref_ok() { [ -n "$(preferred 2>/dev/null)" ]; }; wait_for 15 1 pref_ok || log 'Preferred data APN not visible yet (non-fatal)'
put transaction committed && put active_boot "$boot" && sync && log "Active: capability true, role=$APP, phone pid=$(pidof com.android.phone)" || exit 1
