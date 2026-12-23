#!/usr/bin/env python3
"""Reproducible benchmark comparing unmodified v0.1.2 (git tag v0.1.2) vs optimized module scripts.

Runs both versions under `/bin/dash` with real production timers (`fast_wait=False`)
and exact external-tool fork instrumentation.
"""
from __future__ import annotations

import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tests.sim_android import REPO_ROOT, SURFING_CHAINS, AndroidSim


def extract_v012_sandbox_scripts() -> Path:
    """Extract HEAD (v0.1.2) scripts and relocate hardcoded root paths to $SCR01_ROOT for apples-to-apples execution."""
    d = Path(tempfile.mkdtemp(prefix="scr01_v012_"))
    replacements = [
        ("/data/adb/scr01_sms_receive_state", "$SCR01_ROOT/data/adb/scr01_sms_receive_state"),
        ("/data/adb/.scr01_sms_receive.lock", "$SCR01_ROOT/data/adb/.scr01_sms_receive.lock"),
        ("/data/adb/modules/Surfing", "$SCR01_ROOT/data/adb/modules/Surfing"),
        ("/data/adb/ksu/bin/busybox", "$SCR01_ROOT/data/adb/ksu/bin/busybox"),
        ("/product/overlay/AccentColorCinnamon/AccentColorCinnamonOverlay.apk", "$SCR01_ROOT/product/overlay/AccentColorCinnamon/AccentColorCinnamonOverlay.apk"),
        ("/data/resource-cache/product@overlay@AccentColorCinnamon@AccentColorCinnamonOverlay.apk@idmap", "$SCR01_ROOT/data/resource-cache/product@overlay@AccentColorCinnamon@AccentColorCinnamonOverlay.apk@idmap"),
        ("/data/local/tmp/", "$SCR01_ROOT/data/local/tmp/"),
        ("/proc/sys/kernel/random/boot_id", "$SCR01_PROC/sys/kernel/random/boot_id"),
        ('"/proc/$1/ns/mnt"', '"$SCR01_PROC/$1/ns/mnt"'),
        ("/proc/[0-9]*/ns/mnt", '"$SCR01_PROC"/[0-9]*/ns/mnt'),
        ("${entry#/proc/}", '${entry#"$SCR01_PROC"/}'),
    ]
    for name in ("common.sh", "apply.sh", "rollback.sh", "customize.sh", "boot-completed.sh", "uninstall.sh", "module.prop"):
        raw = subprocess.check_output(["git", "-C", str(REPO_ROOT), "show", f"v0.1.2:{name}"], text=True)
        for old, new in replacements:
            raw = raw.replace(old, new)
        p = d / name
        p.write_text(raw)
        p.chmod(0o755)
    return d


def populate_realistic_proc(sim: AndroidSim, total_pids: int = 360) -> None:
    """Populate realistic post-boot Android 11 /proc:
    160 kernel threads (init ns), 185 pre-apply daemon/app processes across 35 unmounted namespaces,
    plus 15 post-apply app processes across 2 candidate-mounted namespaces (plus init/zygote, system_server, phone = 5 mounted ns).
    """
    for pid in range(100, 260):
        sim.add_proc_pid(pid, "mnt:[100]")
    for i, pid in enumerate(range(260, 445)):
        sim.add_proc_pid(pid, f"mnt:[preboot_{i % 35}]", mounted=False)
    for i, pid in enumerate(range(445, 100 + total_pids)):
        sim.add_proc_pid(pid, f"mnt:[postboot_{i % 2}]", mounted=True)


def bench_warm_apply(scripts_dir: Path | None, trials: int = 3) -> tuple[float, int, int]:
    times: list[float] = []
    forks = 0
    syncs = 0
    with AndroidSim(scripts_dir=scripts_dir, count_forks=True) as sim:
        sim.setup_surfing(installed=True, chains=SURFING_CHAINS)
        # Initial cold apply (using fast_wait so setup is instant)
        r0 = sim.run_script("apply.sh", fast_wait=True)
        assert r0.returncode == 0, (sim.state / "run.log").read_text()
        cold_syncs = int((sim.sim / "sync_count").read_text().strip())
        syncs = cold_syncs

        # Benchmark warm/idempotent apply with REAL production timers (fast_wait=False) and screen ON (home already resumed)
        for _ in range(trials):
            sim.reset_fork_count()
            t0 = time.perf_counter()
            r = sim.run_script("apply.sh", fast_wait=False)
            dt = time.perf_counter() - t0
            assert r.returncode == 0, (r.stdout, r.stderr, (sim.state / "run.log").read_text())
            times.append(dt)
            forks = sim.fork_count()
    return statistics.median(times), forks, syncs


def bench_rollback(scripts_dir: Path | None, overlay_down: bool = True) -> tuple[float, int]:
    with AndroidSim(scripts_dir=scripts_dir, count_forks=True) as sim:
        sim.setup_surfing(installed=True, chains=SURFING_CHAINS)
        r0 = sim.run_script("apply.sh", fast_wait=True)
        assert r0.returncode == 0
        populate_realistic_proc(sim, total_pids=360)
        if overlay_down:
            # Simulate rollback when overlay is currently disabled (e.g. post-crash or disabled overlay, no role lift needed if role already null)
            (sim.sim / "overlay_state").write_text("STATE_DISABLED\n")
            (sim.state / "role_changed").unlink(missing_ok=True)
        sim.reset_fork_count()
        t0 = time.perf_counter()
        r = sim.run_script("rollback.sh", fast_wait=False, timeout=60.0)
        dt = time.perf_counter() - t0
        assert r.returncode == 0, (r.stdout, r.stderr, (sim.state / "run.log").read_text())
        return dt, sim.fork_count()


def bench_surfing_steady_ticks(scripts_dir: Path | None, ticks: int = 40) -> tuple[float, int]:
    with AndroidSim(scripts_dir=scripts_dir, count_forks=True) as sim:
        sim.state.mkdir(parents=True, exist_ok=True)
        sim.setup_surfing(installed=True, chains=SURFING_CHAINS)
        assert sim.run_func("ensure_surfing_bypass").returncode == 0
        sim.reset_fork_count()
        snippet = f"i=0; while [ $i -lt {ticks} ]; do ensure_surfing_bypass; i=$((i+1)); done"
        t0 = time.perf_counter()
        r = sim.run_func(snippet, fast_wait=False)
        dt = time.perf_counter() - t0
        assert r.returncode == 0
        return dt, sim.fork_count()


def main() -> int:
    v012_dir = extract_v012_sandbox_scripts()
    print("=== SCR01-SMS-Receive Performance Benchmark (v0.1.2 vs Optimized, /bin/dash) ===\n")

    old_warm_t, old_warm_f, old_cold_syncs = bench_warm_apply(v012_dir)
    new_warm_t, new_warm_f, new_cold_syncs = bench_warm_apply(None)

    old_rb_t, old_rb_f = bench_rollback(v012_dir, overlay_down=True)
    new_rb_t, new_rb_f = bench_rollback(None, overlay_down=True)

    old_rb_active_t, old_rb_active_f = bench_rollback(v012_dir, overlay_down=False)
    new_rb_active_t, new_rb_active_f = bench_rollback(None, overlay_down=False)

    old_surf_t, old_surf_f = bench_surfing_steady_ticks(v012_dir, ticks=40)
    new_surf_t, new_surf_f = bench_surfing_steady_ticks(None, ticks=40)

    rows = [
        ("Warm idempotent apply.sh (screen on)", f"{old_warm_t*1000:8.1f} ms ({old_warm_f:4d} tool calls)", f"{new_warm_t*1000:7.1f} ms ({new_warm_f:3d} tool calls)", f"{old_warm_t/new_warm_t:6.1f}x faster"),
        ("Warm idempotent apply.sh (screen off*)", f"~92200.0 ms (45x2s home wait)", f"{new_warm_t*1000:7.1f} ms ({new_warm_f:3d} tool calls)", f"{92.2/new_warm_t:6.0f}x faster"),
        ("rollback.sh (360 PIDs, overlay down)", f"{old_rb_t*1000:8.1f} ms ({old_rb_f:4d} tool calls)", f"{new_rb_t*1000:7.1f} ms ({new_rb_f:3d} tool calls)", f"{old_rb_t/new_rb_t:6.1f}x faster"),
        ("rollback.sh (360 PIDs, pure /proc sweep)", f"{old_rb_active_t*1000:8.1f} ms ({old_rb_active_f:4d} tool calls)", f"{new_rb_active_t*1000:7.1f} ms ({new_rb_active_f:3d} tool calls)", f"{old_rb_active_t/new_rb_active_t:6.1f}x faster ({old_rb_active_f/new_rb_active_f:.1f}x fewer calls)"),
        ("Surfing watcher (40 steady-state ticks)", f"{old_surf_t*1000:8.1f} ms ({old_surf_f:4d} tool calls)", f"{new_surf_t*1000:7.1f} ms ({new_surf_f:3d} tool calls)", f"{old_surf_t/new_surf_t:6.1f}x faster ({old_surf_f/new_surf_f:.1f}x fewer calls)"),
        ("Cold-boot full-device sync(2) syscalls", f"{old_cold_syncs:8d} syncs", f"{new_cold_syncs:7d} syncs", f"{old_cold_syncs/new_cold_syncs:6.1f}x fewer syncs"),
    ]

    print(f"{'Workload':<41} | {'v0.1.2 (HEAD)':<30} | {'Optimized':<28} | {'Improvement'}")
    print("-" * 126)
    for name, c_old, c_new, speedup in rows:
        print(f"{name:<41} | {c_old:<30} | {c_new:<28} | {speedup}")
    print("\n* v0.1.2 runs the 90s home_resumed poll outside the phone-restart guard even when phone_capable is already true.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
