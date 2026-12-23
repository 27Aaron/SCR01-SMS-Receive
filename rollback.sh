#!/system/bin/sh
# Restore recorded baseline: overlay, binds, SMS role, enabled state, switches, APN, Surfing rules.
MODDIR=${0%/*}; . "$MODDIR/common.sh"; firmware_guard && need_tools && lock || exit 1
[ -f "$STATE/installed" ] || { say 'Nothing installed; nothing to roll back'; exit 0; }
errors=0
run cmd overlay disable --user 0 "$OVERLAY" >/dev/null 2>&1; rm -f "$IDMAP"; done_ns=
for item in $(ls -ld "$PROC"/[0-9]*/ns/mnt 2>/dev/null | awk -v t="$TARGET" -v pr="$PROC" '
    $(NF-1)=="->" && !no[$NF] && hits[$NF]<4 { p=substr($(NF-2),length(pr)+2); sub(/\/.*$/,"",p); if(p!~/^[0-9]+$/) next
        mi=pr"/"p"/mountinfo"; h=0; r=0; while((getline l<mi)>0){r=1; split(l,m," "); if(m[5]==t){h=1; break}}; close(mi)
        if(!r||h){hits[$NF]++; print $NF"/"p} else no[$NF]=1 }'); do
    id=${item%/*}; pid=${item##*/}; [ -d "$PROC/$pid" ] || continue
    case " $done_ns " in *" $id "*) continue;; esac
    h=$(view_hash "$pid" 2>/dev/null || true); n=0
    while [ "$h" = "$CANDIDATE" ] && [ "$n" -lt 4 ]; do
        nsenter -t "$pid" -m -- umount -l "$TARGET" 2>/dev/null || break
        [ -d "$PROC/$pid" ] || continue 2; h=$(view_hash "$pid" 2>/dev/null || true); n=$((n + 1))
    done
    [ "$h" = "$ORIGINAL" ] && done_ns="$done_ns $id"; [ "$h" != "$CANDIDATE" ] || errors=1
done
for pid in $(watched_pids 2>/dev/null); do
    id=$(readlink "$PROC/$pid/ns/mnt" 2>/dev/null || true); [ -n "$id" ] && case " $done_ns " in *" $id "*) continue;; esac
    [ "$(view_hash "$pid" 2>/dev/null)" = "$ORIGINAL" ] && done_ns="$done_ns $id" || errors=1
done
want_en=$(get enabled); [ -n "$want_en" ] || want_en=0
restore_en() { case "$want_en" in 0) run pm default-state --user 0 "$APP";; 1) run pm enable --user 0 "$APP";; esac >/dev/null 2>&1; }
if [ -f "$STATE/role_changed" ]; then
    role_ok() { [ "$(role 2>/dev/null)" = "$(get role)" ]; }; [ "$(role 2>/dev/null):$(get role)" = "$APP:null" ] && { run pm disable-user --user 0 "$APP" >/dev/null 2>&1; wait_for 10 0.3 role_ok || true; restore_en; }
    wait_for 10 0.3 role_ok && rm -f "$STATE/role_changed" || errors=1
fi
cur_en=$(app_enabled 2>/dev/null) || cur_en=unknown
[ "$cur_en" != unknown ] && [ "$cur_en" != "$want_en" ] && { restore_en; [ "$(app_enabled 2>/dev/null)" = "$want_en" ] || errors=1; }
for svc in volte smsip; do
    [ -f "$STATE/${svc}_changed" ] || continue; old=$(get "$svc"); want=false; [ "$old" = 1 ] && want=true
    case "$old" in 0|1) [ "$(switch_value "$svc" 2>/dev/null)" = "$old" ] || provider update --uri "$IMS" --bind "service:s:$svc" --bind "enabled:b:$want" >/dev/null 2>&1 || errors=1
        [ "$(switch_value "$svc" 2>/dev/null)" = "$old" ] && rm -f "$STATE/${svc}_changed" || errors=1;; esac
done
if [ -f "$STATE/apn_requested" ] || [ -f "$STATE/apn_numeric" ]; then
    owned=$(get apn_numeric)
    apn_rows 2>/dev/null | grep -q '^Row:' && { [ -n "$owned" ] && provider delete --uri "$CARRIERS" --where "name='$APN_NAME' AND apn='ims' AND type='ims' AND numeric='$owned'" >/dev/null 2>&1 || errors=1; }
    rows=$(apn_rows 2>/dev/null) && ! printf '%s\n' "$rows" | grep -q '^Row:' && rm -f "$STATE/apn_requested" "$STATE/apn_id" "$STATE/apn_numeric" || errors=1
fi
rb=$(boot_id 2>/dev/null || true); [ -n "$rb" ] && put rollback_boot "$rb"; drop_surfing_bypass
if [ "$errors" = 0 ]; then
    rm -f "$STATE/installed" "$STATE/active_boot" "$STATE/phone_restart_boot" && put transaction rolled_back && sync && log 'Rollback complete. Reboot once to clear the phone capability cache.' || errors=1
else log 'Rollback incomplete; durable state retained for retry'; fi
[ "$errors" = 0 ]
