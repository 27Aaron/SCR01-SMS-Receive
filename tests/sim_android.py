#!/usr/bin/env python3
"""Fast POSIX-shell Android 11 / SCR01 device simulator for property tests & benchmarks."""
from __future__ import annotations

import functools
import os
import shutil
import signal
import subprocess
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
FIRMWARE = "KDDI/SCR01_jp_kdi/SCR01:11/RP1A.200720.012/SCR01KDU1AVK2:user/release-keys"
ORIGINAL_HASH = "7a206d842ad6baa60a22e10df8b154dc92b76e4ee3f5006adfbca9c89e2d8f19"
CANDIDATE_HASH = "be3101f4bbae894aa86cbe9493e7c110f9d669967a1622e3f5bfc95dd36591cf"
FOSSIFY_HASH = "af81e85e0e5442cf22d9669f43ecc42e39737389cff8fe91fd0ef58dab59703d"
APP = "org.fossify.messages"
APN_NAME = "SCR01 SMS module v1 IMS"
RULE_TAG = "scr01-sms-module-v1"
SURFING_CHAINS = [
    ("iptables", "mangle", "BOX_LOCAL"),
    ("iptables", "nat", "CLASH_DNS_LOCAL"),
    ("ip6tables", "mangle", "BOX_LOCAL"),
    ("ip6tables", "mangle", "CLASH_DNS_LOCAL"),
]

FLOCK_C = r"""
#include <stdlib.h>
#include <string.h>
#include <sys/file.h>
int main(int argc, char **argv) {
    int nb = 0, i = 1;
    while (i < argc && argv[i][0] == '-') {
        if (strcmp(argv[i], "-n") == 0) nb = 1;
        i++;
    }
    if (i >= argc) return 1;
    int fd = atoi(argv[i]);
    return flock(fd, LOCK_EX | (nb ? LOCK_NB : 0)) == 0 ? 0 : 1;
}
"""

SHA256_C = r"""
#include <CommonCrypto/CommonDigest.h>
#include <stdio.h>
#include <string.h>
int main(int argc, char **argv) {
    if (argc < 2) return 1;
    FILE *f = fopen(argv[1], "rb");
    if (!f) return 1;
    unsigned char buf[16384];
    size_t n = fread(buf, 1, sizeof(buf), f);
    if (n >= 13 && memcmp(buf, "FAKE_SHA256:", 12) == 0) {
        char hex[65];
        if (n >= 12 + 64) {
            memcpy(hex, buf + 12, 64);
            hex[64] = '\0';
            fclose(f);
            printf("%s  %s\n", hex, argv[1]);
            return 0;
        }
    }
    CC_SHA256_CTX ctx;
    CC_SHA256_Init(&ctx);
    if (n > 0) CC_SHA256_Update(&ctx, buf, (CC_LONG)n);
    while ((n = fread(buf, 1, sizeof(buf), f)) > 0)
        CC_SHA256_Update(&ctx, buf, (CC_LONG)n);
    if (ferror(f)) { fclose(f); return 1; }
    fclose(f);
    unsigned char dig[CC_SHA256_DIGEST_LENGTH];
    CC_SHA256_Final(dig, &ctx);
    for (int i = 0; i < CC_SHA256_DIGEST_LENGTH; i++) printf("%02x", dig[i]);
    printf("  %s\n", argv[1]);
    return 0;
}
"""


@functools.lru_cache(maxsize=1)
def compiled_helpers_dir() -> Path:
    d = Path(tempfile.mkdtemp(prefix="scr01_native_"))
    for name, src in (("flock", FLOCK_C), ("sha256sum", SHA256_C)):
        c_file = d / f"{name}.c"
        c_file.write_text(src)
        subprocess.run(["/usr/bin/cc", "-O2", str(c_file), "-o", str(d / name)], check=True)
    return d


def _write_exec(path: Path, body: str) -> None:
    path.write_text("#!/bin/dash\n" + body)
    path.chmod(0o755)


class AndroidSim:
    """Sandboxed Android 11 / SCR01 environment executing real module shell scripts via /bin/dash."""

    def __init__(self, scripts_dir: Path | None = None, count_forks: bool = False) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="scr01_sim_"))
        self.root = self.tmp / "root"
        self.sim = self.tmp / "sim"
        self.bin = self.tmp / "bin"
        self.proc = self.root / "proc"
        self.moddir = self.root / "data/adb/modules/scr01_sms_receive"
        self.state = self.root / "data/adb/scr01_sms_receive_state"
        self.target = self.root / "product/overlay/AccentColorCinnamon/AccentColorCinnamonOverlay.apk"
        self.count_forks = count_forks
        self._bg_procs: list[subprocess.Popen[bytes]] = []

        for sub in (
            self.bin,
            self.sim / "prop",
            self.sim / "pids",
            self.sim / "ns",
            self.sim / "iptables",
            self.proc / "sys/kernel/random",
            self.moddir / "payload",
            self.root / "data/adb/ksu/bin",
            self.root / "data/local/tmp",
            self.root / "data/resource-cache",
            self.root / "data/app",
            self.target.parent,
        ):
            sub.mkdir(parents=True, exist_ok=True)

        src_dir = scripts_dir or REPO_ROOT
        for name in ("common.sh", "apply.sh", "rollback.sh", "customize.sh", "boot-completed.sh", "uninstall.sh", "module.prop"):
            if (src_dir / name).exists():
                shutil.copy2(src_dir / name, self.moddir / name)
        shutil.copy2(REPO_ROOT / "payload/AccentColorCinnamonOverlay.apk", self.moddir / "payload/AccentColorCinnamonOverlay.apk")
        self.target.write_text(f"FAKE_SHA256:{ORIGINAL_HASH}\n")

        self._install_tools()
        self.reset_defaults()

    def close(self) -> None:
        for p in self._bg_procs:
            try:
                p.kill()
                p.wait(timeout=1)
            except Exception:
                pass
        # Also kill any phone/idmap2d children tracked in sim/spawned_pids
        sp = self.sim / "spawned_pids"
        if sp.exists():
            for line in sp.read_text().splitlines():
                line = line.strip()
                if line.isdigit():
                    try:
                        os.kill(int(line), signal.SIGKILL)
                    except OSError:
                        pass
        shutil.rmtree(self.tmp, ignore_errors=True)

    def __enter__(self) -> AndroidSim:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def _install_tools(self) -> None:
        nat = compiled_helpers_dir()
        fork_hook = '[ -n "$SIM_FORK_LOG" ] && printf x >> "$SIM_FORK_LOG"\n' if self.count_forks else ""

        # Native flock & sha256sum (wrapped only when counting forks)
        for name in ("flock", "sha256sum"):
            if self.count_forks:
                _write_exec(self.bin / name, f'{fork_hook}exec "{nat / name}" "$@"\n')
            else:
                shutil.copy2(nat / name, self.bin / name)

        # Fake busybox supporting `busybox sh ...` and `busybox wget ...`
        _write_exec(
            self.root / "data/adb/ksu/bin/busybox",
            f'{fork_hook}cmd=$1; shift\ncase "$cmd" in sh) exec /bin/dash "$@";; wget) exec "{self.bin}/wget" "$@";; *) exec "$cmd" "$@";; esac\n',
        )

        _write_exec(self.bin / "id", f'{fork_hook}cat "$SIM_DIR/uid"\n')
        _write_exec(
            self.bin / "timeout",
            f'{fork_hook}while [ $# -gt 0 ]; do case "$1" in -k) shift 2;; -*) shift;; *) shift; break;; esac; done\nexec "$@"\n',
        )
        _write_exec(self.bin / "chcon", f'{fork_hook}[ -e "$2" ]\n')
        _write_exec(
            self.bin / "sleep",
            f'{fork_hook}[ "${{SIM_FAST_SLEEP:-0}}" = 1 ] && exit 0\nexec /bin/sleep "$@"\n',
        )
        _write_exec(
            self.bin / "sync",
            f'{fork_hook}n=$(cat "$SIM_DIR/sync_count" 2>/dev/null || echo 0); printf "%s\\n" "$((n + 1))" > "$SIM_DIR/sync_count"\n',
        )
        _write_exec(
            self.bin / "getprop",
            fork_hook
            + r"""
if [ -f "$SIM_DIR/prop_step_$1" ]; then
    c=$(cat "$SIM_DIR/prop_polls_$1" 2>/dev/null || echo 0); c=$((c + 1)); echo "$c" > "$SIM_DIR/prop_polls_$1"
    need=$(cat "$SIM_DIR/prop_step_$1")
    [ "$c" -lt "$need" ] && { cat "$SIM_DIR/prop_before_$1" 2>/dev/null; exit 0; }
fi
cat "$SIM_DIR/prop/$1" 2>/dev/null || true
""",
        )
        _write_exec(
            self.bin / "_spawn_phone",
            r"""
/bin/sleep 120 </dev/null >/dev/null 2>&1 8>&- 9>&- &
np=$!
echo "$np" >> "$SIM_DIR/spawned_pids"
mkdir -p "$SCR01_PROC/$np/ns"
pns="mnt:[phone_$np]"
ln -sf "$pns" "$SCR01_PROC/$np/ns/mnt"
mkdir -p "$SIM_DIR/ns/$pns"
cp "$SIM_DIR/ns/mnt:[100]/stack" "$SIM_DIR/ns/$pns/stack" 2>/dev/null || : > "$SIM_DIR/ns/$pns/stack"
if [ -s "$SIM_DIR/ns/$pns/stack" ]; then
    printf '30 20 0:25 / %s rw - ext4 /dev/block/dm-0 rw\n' "$SIM_TARGET" > "$SIM_DIR/ns/$pns/mountinfo"
    [ ! -f "$SIM_DIR/phone_stay_incapable" ] && echo true > "$SIM_DIR/phone_capable"
else
    printf '20 1 0:25 / /product ro - ext4 /dev/block/dm-0 ro\n' > "$SIM_DIR/ns/$pns/mountinfo"
fi
ln -sf "$SIM_DIR/ns/$pns/mountinfo" "$SCR01_PROC/$np/mountinfo"
printf '%s\n' "$np" > "$SIM_DIR/pids/com.android.phone"
""",
        )
        _write_exec(
            self.bin / "pidof",
            fork_hook
            + r"""
case "$1" in
    idmap2d)
        live=""
        for p in $(cat "$SIM_DIR/pids/idmap2d" 2>/dev/null || true); do
            kill -0 "$p" 2>/dev/null && live="${live:+$live }$p"
        done
        [ -n "$live" ] && { printf '%s\n' "$live"; exit 0; } || exit 1;;
    com.android.phone)
        cur=$(cat "$SIM_DIR/pids/com.android.phone" 2>/dev/null || true)
        if [ -n "$cur" ] && ! kill -0 "$cur" 2>/dev/null; then
            h_polls=$(cat "$SIM_DIR/home_polls" 2>/dev/null || echo 0)
            printf '%s\n' "$h_polls" >> "$SIM_DIR/phone_kill_home_polls"
            rm -rf "$SCR01_PROC/$cur"
            if [ -f "$SIM_DIR/phone_no_recover" ]; then
                rm -f "$SIM_DIR/pids/com.android.phone"
                exit 1
            fi
            "$SIM_BIN/_spawn_phone"
            cur=$(cat "$SIM_DIR/pids/com.android.phone" 2>/dev/null || true)
        fi
        [ -n "$cur" ] && { printf '%s\n' "$cur"; exit 0; } || exit 1;;
esac
v=$(cat "$SIM_DIR/pids/$1" 2>/dev/null || true)
[ -n "$v" ] && { printf '%s\n' "$v"; exit 0; } || exit 1
""",
        )
        _write_exec(
            self.bin / "nsenter",
            fork_hook
            + r"""
# nsenter -t <pid> -m -- <cmd...>
shift; pid=$1; shift 3
[ -d "$SCR01_PROC/$pid" ] || exit 1
ns=$(readlink "$SCR01_PROC/$pid/ns/mnt") || exit 1
nsdir="$SIM_DIR/ns/$ns"; mkdir -p "$nsdir"
stack="$nsdir/stack"; [ -f "$stack" ] || : > "$stack"
case "$1" in
    sha256sum)
        top=$(tail -n 1 "$stack" 2>/dev/null || true)
        if [ -n "$top" ]; then exec "$SIM_BIN/sha256sum" "$top"; else exec "$SIM_BIN/sha256sum" "$2"; fi;;
    mount)
        # mount -o bind <src> <dst>
        src=$4; dst=$5
        printf '%s\n' "$src" >> "$stack"
        printf '30 20 0:25 / %s rw - ext4 /dev/block/dm-0 rw\n' "$dst" >> "$nsdir/mountinfo";;
    umount)
        [ -s "$stack" ] || exit 1
        sed '$d' "$stack" > "$stack.tmp" && mv "$stack.tmp" "$stack"
        if [ ! -s "$stack" ]; then
            printf '20 1 0:25 / /product ro - ext4 /dev/block/dm-0 ro\n' > "$nsdir/mountinfo"
        fi
        if [ -f "$SIM_DIR/die_after_umount_$pid" ]; then
            rm -rf "$SCR01_PROC/$pid"
        fi;;
    *) exec "$@";;
esac
""",
        )
        _write_exec(
            self.bin / "cmd",
            fork_hook
            + r"""
sub=$1; shift
case "$sub" in
    overlay)
        op=$1; shift
        case "$op" in
            enable)
                [ -f "$SIM_DIR/fail_overlay" ] && exit 1
                echo STATE_ENABLED > "$SIM_DIR/overlay_state"
                idmap="$SCR01_ROOT/data/resource-cache/product@overlay@AccentColorCinnamon@AccentColorCinnamonOverlay.apk@idmap"
                if [ ! -f "$idmap" ]; then
                    # Regenerate idmap from PID 1 view unless live idmap2d poisons it with ORIGINAL
                    if [ -n "$("$SIM_BIN/pidof" idmap2d 2>/dev/null || true)" ]; then
                        echo original > "$idmap"
                    elif [ -s "$SIM_DIR/ns/mnt:[100]/stack" ]; then
                        echo candidate > "$idmap"
                    else
                        echo original > "$idmap"
                    fi
                fi;;
            disable)
                echo STATE_DISABLED > "$SIM_DIR/overlay_state";;
            dump)
                cat "$SIM_DIR/overlay_state" 2>/dev/null || echo STATE_DISABLED;;
            lookup)
                idmap="$SCR01_ROOT/data/resource-cache/product@overlay@AccentColorCinnamon@AccentColorCinnamonOverlay.apk@idmap"
                pkg=$1
                if [ "$(cat "$SIM_DIR/overlay_state" 2>/dev/null)" = STATE_ENABLED ] && [ "$(cat "$idmap" 2>/dev/null)" = candidate ]; then
                    # Target process namespace must also see candidate
                    case "$pkg" in
                        android) pid=$(cat "$SIM_DIR/pids/system_server" 2>/dev/null || echo 1);;
                        com.android.phone) pid=$(cat "$SIM_DIR/pids/com.android.phone" 2>/dev/null || echo 1);;
                        *) pid=1;;
                    esac
                    ns=$(readlink "$SCR01_PROC/$pid/ns/mnt" 2>/dev/null || echo "mnt:[100]")
                    if [ -s "$SIM_DIR/ns/$ns/stack" ]; then echo true; else echo false; fi
                else
                    echo false
                fi;;
        esac;;
    role)
        op=$1; shift
        # --user 0 android.app.role.SMS org.fossify.messages
        pkg=$4
        cap=$("$SIM_BIN/cmd" overlay lookup android android:bool/config_sms_capable)
        [ "$cap" = true ] || exit 1
        case "$op" in
            add-role-holder)
                [ -f "$SIM_DIR/fail_role_bootstrap" ] && exit 1
                echo "$pkg" > "$SIM_DIR/role_holder";;
            remove-role-holder)
                [ -f "$SIM_DIR/fail_role_remove" ] && exit 1
                echo "" > "$SIM_DIR/role_holder";;
        esac;;
esac
""",
        )
        _write_exec(
            self.bin / "pm",
            fork_hook
            + r"""
op=$1; shift
case "$op" in
    path)
        [ -f "$SIM_DIR/fossify_apk_path" ] || exit 1
        printf 'package:%s\n' "$(cat "$SIM_DIR/fossify_apk_path")";;
    install)
        # pm install -r --user 0 <staged>
        for a in "$@"; do staged=$a; done
        if [ -f "$SIM_DIR/toctou_corrupt_on_install" ]; then
            echo "CORRUPTED_BY_ATTACKER" > "$staged"
        fi
        [ -f "$SIM_DIR/fail_pm_install" ] && { echo "Failure [INSTALL_FAILED]"; exit 1; }
        dst="$SCR01_ROOT/data/app/fossify-base.apk"
        cp "$staged" "$dst"
        printf '%s\n' "$dst" > "$SIM_DIR/fossify_apk_path"
        echo "Success";;
    uninstall)
        rm -f "$SIM_DIR/fossify_apk_path" "$SCR01_ROOT/data/app/fossify-base.apk"
        echo "Success";;
    disable-user)
        echo 1 >> "$SIM_DIR/pm_state_mutations"
        echo 3 > "$SIM_DIR/app_enabled"
        [ "$("$SIM_BIN/cmd" overlay lookup android android:bool/config_sms_capable)" != true ] && echo "" > "$SIM_DIR/role_holder";;
    enable)
        echo "enable" >> "$SIM_DIR/pm_state_mutations"
        echo 1 > "$SIM_DIR/app_enabled"
        cap=$("$SIM_BIN/cmd" overlay lookup android android:bool/config_sms_capable)
        cur=$(cat "$SIM_DIR/role_holder" 2>/dev/null || true)
        if [ "$cap" != true ]; then
            echo "" > "$SIM_DIR/role_holder"
        elif [ -z "$cur" ] && [ ! -f "$SIM_DIR/no_auto_role_on_enable" ] && [ ! -f "$SIM_DIR/fail_role_bootstrap" ]; then
            echo "org.fossify.messages" > "$SIM_DIR/role_holder"
        fi;;
    default-state)
        echo 0 > "$SIM_DIR/app_enabled"
        cap=$("$SIM_BIN/cmd" overlay lookup android android:bool/config_sms_capable)
        if [ "$cap" != true ] || [ -f "$SIM_DIR/lose_role_on_default_state" ]; then
            echo "" > "$SIM_DIR/role_holder"
        fi
        exit 0;;
esac
""",
        )
        _write_exec(
            self.bin / "dumpsys",
            fork_hook
            + r"""
sub=$1; shift
case "$sub" in
    role)
        [ -f "$SIM_DIR/dumpsys_role_fail" ] && exit 124
        if [ -f "$SIM_DIR/dumpsys_role_fail_until" ]; then
            c=$(cat "$SIM_DIR/role_polls" 2>/dev/null || echo 0); c=$((c + 1)); echo "$c" > "$SIM_DIR/role_polls"
            [ "$c" -le "$(cat "$SIM_DIR/dumpsys_role_fail_until")" ] && exit 124
        fi
        if [ -f "$SIM_DIR/raw_dumpsys_role" ]; then cat "$SIM_DIR/raw_dumpsys_role"; exit 0; fi
        h=$(cat "$SIM_DIR/role_holder" 2>/dev/null || true)
        if [ -f "$SIM_DIR/role_absent_from_registry" ] && [ -z "$h" ]; then
            printf 'user_id=0\n  name=android.app.role.DIALER\n  holders=[com.samsung.android.dialer]\n'
        else
            printf 'user_id=0\n  name=android.app.role.SMS\n  holders=[%s]\n' "$h"
        fi;;
    package)
        [ -f "$SIM_DIR/dumpsys_pkg_fail" ] && exit 1
        en=$(cat "$SIM_DIR/app_enabled" 2>/dev/null || echo 0)
        printf 'Packages:\n  Package [org.fossify.messages]\n    User 0: ceDataInode=1 installed=true hidden=false suspended=false stopped=false notLaunched=false enabled=%s instant=false virtual=false\n' "$en";;
    phone)
        cap=$(cat "$SIM_DIR/phone_capable" 2>/dev/null || echo false)
        printf 'TelephonyRegistry:\n  isSmsCapable=%s\n' "$cap";;
    activity)
        kind=$1
        case "$kind" in
            services)
                [ -f "$SIM_DIR/dumpsys_scroot_fail" ] && exit 1
                c=$(cat "$SIM_DIR/scroot_polls" 2>/dev/null || echo 0); c=$((c + 1)); echo "$c" > "$SIM_DIR/scroot_polls"
                if [ -f "$SIM_DIR/dumpsys_scroot_fail_until" ] && [ "$c" -le "$(cat "$SIM_DIR/dumpsys_scroot_fail_until")" ]; then exit 124; fi
                need=$(cat "$SIM_DIR/scroot_busy_polls" 2>/dev/null || echo 0)
                if [ "$c" -le "$need" ]; then
                    printf '  * ServiceRecord{123 u0 com.scr01.scroot/.AutoRootService}\n'
                else
                    printf '  (nothing)\n'
                fi;;
            activities)
                c=$(cat "$SIM_DIR/home_polls" 2>/dev/null || echo 0); c=$((c + 1)); echo "$c" > "$SIM_DIR/home_polls"
                if [ -f "$SIM_DIR/home_trace_$c" ]; then cat "$SIM_DIR/home_trace_$c"; exit 0; fi
                need=$(cat "$SIM_DIR/home_resume_at_poll" 2>/dev/null || echo 1)
                if [ "$c" -ge "$need" ]; then
                    printf '  mResumedActivity: ActivityRecord{abc u0 com.samsung.android.mhshome/.MainActivity t1}\n    ResumedActivity: com.samsung.android.mhshome/.MainActivity\n'
                else
                    cat "$SIM_DIR/home_pending_output" 2>/dev/null || printf '  PausedActivity: com.android.settings/.FallbackHome\n'
                fi;;
        esac;;
esac
""",
        )
        _write_exec(
            self.bin / "content",
            fork_hook
            + r"""
op=$1; shift
uri=""; where=""; binds=""
while [ $# -gt 0 ]; do
    case "$1" in
        --uri) uri=$2; shift 2;;
        --where) where=$2; shift 2;;
        --projection) shift 2;;
        --bind) binds="$binds|$2"; shift 2;;
        *) shift;;
    esac
done
case "$uri" in
    *imsswitch*)
        c=$(cat "$SIM_DIR/ims_calls" 2>/dev/null || echo 0); c=$((c + 1)); echo "$c" > "$SIM_DIR/ims_calls"
        fail_until=$(cat "$SIM_DIR/ims_fail_until" 2>/dev/null || echo 0)
        [ "$c" -le "$fail_until" ] && { echo "Error while accessing provider:com.sec.ims.settings"; exit 0; }
        if [ "$op" = query ]; then
            if [ -f "$SIM_DIR/raw_ims_query" ]; then cat "$SIM_DIR/raw_ims_query"; exit 0; fi
            v=$(cat "$SIM_DIR/ims_volte" 2>/dev/null || echo 0)
            s=$(cat "$SIM_DIR/ims_smsip" 2>/dev/null || echo 0)
            printf 'Row: 0 _id=1, name=volte, enabled=%s\nRow: 1 _id=2, name=smsip, enabled=%s\n' "$v" "$s"
        elif [ "$op" = update ]; then
            [ -f "$SIM_DIR/ims_update_fail" ] && { echo "Exception: update denied"; exit 0; }
            case "$binds" in *service:s:volte*) svc=volte;; *service:s:smsip*) svc=smsip;; *) exit 1;; esac
            case "$binds" in *enabled:b:true*) val=1;; *enabled:b:false*) val=0;; *) exit 1;; esac
            echo "$val" > "$SIM_DIR/ims_$svc"
        fi;;
    *preferapn*)
        cat "$SIM_DIR/preferapn" 2>/dev/null || true;;
    *carriers*)
        [ -f "$SIM_DIR/carriers_error" ] && { echo "Error: carriers unavailable"; exit 0; }
        db="$SIM_DIR/carriers_db"; [ -f "$db" ] || : > "$db"
        if [ "$op" = query ]; then
            [ -s "$db" ] || { echo "No result found."; exit 0; }
            awk '{printf "Row: %d %s\n", NR-1, $0}' "$db"
        elif [ "$op" = insert ]; then
            [ -f "$SIM_DIR/apn_insert_fail" ] && { echo "Error: insert failed"; exit 0; }
            printf '%s\n' "$binds" > "$SIM_DIR/last_apn_binds"
            nid=$(($(wc -l < "$db") + 10))
            num=$(printf '%s' "$binds" | tr '|' '\n' | sed -n 's/^numeric:s://p')
            mcc=$(printf '%s' "$binds" | tr '|' '\n' | sed -n 's/^mcc:s://p')
            mnc=$(printf '%s' "$binds" | tr '|' '\n' | sed -n 's/^mnc:s://p')
            printf '_id=%d, name=SCR01 SMS module v1 IMS, apn=ims, type=ims, numeric=%s, protocol=IPV4V6, roaming_protocol=IPV4V6, carrier_enabled=1\n' "$nid" "$num" >> "$db"
        elif [ "$op" = delete ]; then
            # Honor both v0.1.2 (_id=... AND numeric='...') and optimized (name=... AND numeric='...')
            num=$(printf '%s' "$where" | sed -n "s/.*numeric='\([0-9]*\)'.*/\1/p")
            id_filter=$(printf '%s' "$where" | sed -n 's/.*_id=\([0-9]*\).*/\1/p')
            awk -v num="$num" -v idf="$id_filter" '
            {
                match_num = index($0, "numeric=" num ",") > 0
                match_id = (idf == "") || (index($0, "_id=" idf ",") > 0)
                if (!(match_num && match_id)) print $0
            }' "$db" > "$db.tmp" && mv "$db.tmp" "$db"
        fi;;
esac
""",
        )
        for tool in ("iptables", "ip6tables"):
            _write_exec(
                self.bin / tool,
                fork_hook
                + f"TOOL={tool}\n"
                + r"""
# -w 5 -t <table> <-S|-C|-I|-D> <chain> ...
shift 2; shift; table=$1; shift; act=$1; shift; chain=$1; shift
cfile="$SIM_DIR/iptables/${TOOL}_${table}_${chain}"
[ -f "$cfile" ] || exit 1
rule="-m owner --uid-owner 1000 -m comment --comment scr01-sms-module-v1 -j RETURN"
case "$act" in
    -S) cat "$cfile";;
    -C) grep -Fxq -- "$rule" "$cfile";;
    -I)
        [ -f "$SIM_DIR/iptables_insert_fail" ] && exit 1
        shift # position 1
        { printf '%s\n' "$rule"; cat "$cfile"; } > "$cfile.tmp" && mv "$cfile.tmp" "$cfile";;
    -D)
        grep -Fxq -- "$rule" "$cfile" || exit 1
        awk -v r="$rule" '!done && $0 == r { done=1; next } { print }' "$cfile" > "$cfile.tmp" && mv "$cfile.tmp" "$cfile";;
esac
""",
            )
        _write_exec(
            self.bin / "wget",
            fork_hook
            + r"""
# wget -q -O <staged> <url>
[ -f "$SIM_DIR/wget_fail" ] && exit 1
out=$3
cp "$SIM_DIR/remote_fossify.apk" "$out"
""",
        )

    def reset_defaults(self) -> None:
        (self.sim / "uid").write_text("0\n")
        self.set_prop("ro.build.fingerprint", FIRMWARE)
        self.set_prop("sys.boot_completed", "1")
        self.set_prop("gsm.sim.state", "LOADED")
        self.set_prop("gsm.sim.operator.numeric", "44010")
        self.set_boot_id("boot-uuid-0001")

        (self.sim / "remote_fossify.apk").write_text(f"FAKE_SHA256:{FOSSIFY_HASH}\n")
        installed_apk = self.root / "data/app/fossify-base.apk"
        installed_apk.write_text(f"FAKE_SHA256:{FOSSIFY_HASH}\n")
        (self.sim / "fossify_apk_path").write_text(f"{installed_apk}\n")

        (self.sim / "role_holder").write_text("")
        (self.sim / "app_enabled").write_text("0\n")
        (self.sim / "ims_volte").write_text("0\n")
        (self.sim / "ims_smsip").write_text("0\n")
        (self.sim / "preferapn").write_text("Row: 0 _id=1, name=Internet, apn=internet, numeric=44010\n")
        (self.sim / "overlay_state").write_text("STATE_DISABLED\n")
        (self.sim / "phone_capable").write_text("false\n")
        (self.sim / "carriers_db").write_text("")

        # Core namespaces: PID 1, zygote64 (10), zygote (11) share mnt:[100]; system_server (20) has mnt:[101]
        self.add_proc_pid(1, "mnt:[100]")
        self.add_proc_pid(10, "mnt:[100]", proc_name="zygote64")
        self.add_proc_pid(11, "mnt:[100]", proc_name="zygote")
        self.add_proc_pid(20, "mnt:[101]", proc_name="system_server")
        self._spawn_real_phone()

    def _spawn_real_phone(self) -> int:
        env = self.env()
        subprocess.run([str(self.bin / "_spawn_phone")], env=env, check=True)
        return int((self.sim / "pids/com.android.phone").read_text().strip())

    def spawn_idmap2d(self, count: int = 1) -> list[int]:
        out = subprocess.check_output(
            [
                "/bin/dash",
                "-c",
                f'i=0; while [ $i -lt {count} ]; do /bin/sleep 60 </dev/null >/dev/null 2>&1 8>&- 9>&- & echo $!; echo $! >> "$SIM_DIR/spawned_pids"; i=$((i+1)); done',
            ],
            env=self.env(),
            text=True,
        )
        pids = [int(x) for x in out.splitlines() if x.strip().isdigit()]
        (self.sim / "pids/idmap2d").write_text(" ".join(map(str, pids)) + "\n")
        return pids

    def add_proc_pid(self, pid: int, ns_id: str, proc_name: str | None = None, mounted: bool = False) -> None:
        pdir = self.proc / str(pid) / "ns"
        pdir.mkdir(parents=True, exist_ok=True)
        mnt_link = pdir / "mnt"
        if mnt_link.is_symlink() or mnt_link.exists():
            mnt_link.unlink()
        mnt_link.symlink_to(ns_id)
        ns_dir = self.sim / "ns" / ns_id
        ns_dir.mkdir(parents=True, exist_ok=True)
        stack = ns_dir / "stack"
        if not stack.exists():
            stack.write_text("")
        if mounted and not stack.read_text().strip():
            stack.write_text(f"{self.moddir / 'payload/AccentColorCinnamonOverlay.apk'}\n")
        mi_target = ns_dir / "mountinfo"
        if stack.read_text().strip():
            mi_target.write_text(f"30 20 0:25 / {self.target} rw - ext4 /dev/block/dm-0 rw\n")
        elif not mi_target.exists():
            mi_target.write_text("20 1 0:25 / /product ro - ext4 /dev/block/dm-0 ro\n")
        mi = self.proc / str(pid) / "mountinfo"
        if mi.is_symlink() or mi.exists():
            mi.unlink()
        mi.symlink_to(mi_target)
        if proc_name:
            (self.sim / "pids" / proc_name).write_text(f"{pid}\n")

    def set_prop(self, key: str, val: str) -> None:
        (self.sim / "prop" / key).write_text(f"{val}\n")

    def set_boot_id(self, boot_uuid: str) -> None:
        (self.proc / "sys/kernel/random/boot_id").write_text(f"{boot_uuid}\n")

    def setup_surfing(self, installed: bool = True, disabled: bool = False, removed: bool = False, chains: list[tuple[str, str, str]] | None = None, base_rules: dict[tuple[str, str, str], list[str]] | None = None) -> None:
        sdir = self.root / "data/adb/modules/Surfing"
        shutil.rmtree(sdir, ignore_errors=True)
        if installed:
            sdir.mkdir(parents=True, exist_ok=True)
            (sdir / "module.prop").write_text("id=Surfing\n")
            if disabled:
                (sdir / "disable").write_text("")
            if removed:
                (sdir / "remove").write_text("")
        for f in (self.sim / "iptables").glob("*"):
            f.unlink()
        active_chains = SURFING_CHAINS if chains is None else chains
        for tool, table, chain in active_chains:
            rules = (base_rules or {}).get((tool, table, chain), [f"-N {chain}", "-A " + chain + " -j TPROXY"])
            (self.sim / "iptables" / f"{tool}_{table}_{chain}").write_text("\n".join(rules) + ("\n" if rules else ""))

    def get_chain_rules(self, tool: str, table: str, chain: str) -> list[str] | None:
        f = self.sim / "iptables" / f"{tool}_{table}_{chain}"
        if not f.exists():
            return None
        return [line for line in f.read_text().splitlines() if line]

    def env(self, fast_wait: bool = True, extra: dict[str, str] | None = None) -> dict[str, str]:
        e = os.environ.copy()
        e.update(
            {
                "PATH": f"{self.bin}:/usr/bin:/bin:/usr/sbin:/sbin",
                "SCR01_ROOT": str(self.root),
                "SCR01_PROC": str(self.proc),
                "MODDIR": str(self.moddir),
                "MODPATH": str(self.moddir),
                "SIM_DIR": str(self.sim),
                "SIM_BIN": str(self.bin),
                "SIM_TARGET": str(self.target),
                "KSU_BUSYBOX": str(self.root / "data/adb/ksu/bin/busybox"),
            }
        )
        if fast_wait:
            e["WAIT_TICK"] = "0.001"
            e["SIM_FAST_SLEEP"] = "1"
        else:
            e.pop("WAIT_TICK", None)
            e.pop("SIM_FAST_SLEEP", None)
        if self.count_forks:
            e["SIM_FORK_LOG"] = str(self.sim / "fork_log")
        if extra:
            e.update(extra)
        return e

    def reset_fork_count(self) -> None:
        (self.sim / "fork_log").write_text("")

    def fork_count(self) -> int:
        f = self.sim / "fork_log"
        return f.stat().st_size if f.exists() else 0

    def run_script(self, script_name: str, fast_wait: bool = True, extra_env: dict[str, str] | None = None, timeout: float = 15.0) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["/bin/dash", str(self.moddir / script_name)],
            env=self.env(fast_wait=fast_wait, extra=extra_env),
            capture_output=True,
            text=True,
            timeout=timeout,
        )

    def run_func(self, snippet: str, fast_wait: bool = True, extra_env: dict[str, str] | None = None, timeout: float = 10.0) -> subprocess.CompletedProcess[str]:
        cmd = f'. "{self.moddir}/common.sh"\n{snippet}'
        return subprocess.run(
            ["/bin/dash", "-c", cmd],
            env=self.env(fast_wait=fast_wait, extra=extra_env),
            capture_output=True,
            text=True,
            timeout=timeout,
        )
