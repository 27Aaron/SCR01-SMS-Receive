#!/usr/bin/env python3
"""Hypothesis property-based tests for every historical bug fix and invariant in SCR01-SMS-Receive.

Every test executes the actual POSIX shell scripts (`common.sh`, `apply.sh`, `rollback.sh`,
`customize.sh`, `boot-completed.sh`, `uninstall.sh`) under `/bin/dash` against `AndroidSim`.
"""
from __future__ import annotations

import re
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from hypothesis import HealthCheck, given, settings, strategies as st
from hypothesis.stateful import RuleBasedStateMachine, initialize, invariant, rule

from tests.sim_android import (
    APP,
    CANDIDATE_HASH,
    FIRMWARE,
    FOSSIFY_HASH,
    ORIGINAL_HASH,
    REPO_ROOT,
    RULE_TAG,
    SURFING_CHAINS,
    AndroidSim,
)

SHELL_SETTINGS = dict(
    max_examples=12,
    deadline=None,
    suppress_health_check=[HealthCheck.function_scoped_fixture],
)
PARSER_SETTINGS = dict(
    max_examples=60,
    deadline=None,
)

BYPASS_RULE = f"-m owner --uid-owner 1000 -m comment --comment {RULE_TAG} -j RETURN"


# ---------------------------------------------------------------------------
# 1. Historical git bug 02f891c:
#    "fix(module): wait for the launcher before restarting the phone"
# ---------------------------------------------------------------------------
@settings(**SHELL_SETTINGS)
@given(resume_poll=st.integers(min_value=1, max_value=55))
def test_prop_bug_02f891c_launcher_settle_before_phone_restart(resume_poll: int) -> None:
    """Phone SIGTERM never fires before min(resume_poll, 45), and timeout at 45 warns without wedging boot."""
    with AndroidSim() as sim:
        (sim.sim / "home_resume_at_poll").write_text(f"{resume_poll}\n")
        res = sim.run_script("apply.sh")
        assert res.returncode == 0, (sim.state / "run.log").read_text()
        kills = [int(x) for x in (sim.sim / "phone_kill_home_polls").read_text().splitlines()]
        assert len(kills) == 1
        expected_min = min(resume_poll, 45)
        assert kills[0] >= expected_min
        log_text = (sim.state / "run.log").read_text()
        if resume_poll > 45:
            assert "Launcher activity not resumed before phone restart; continuing anyway" in log_text
        else:
            assert "Launcher activity not resumed" not in log_text


# ---------------------------------------------------------------------------
# 2. Historical git bug 19c9fcf:
#    "fix(module): wait for the home activity to resume before phone restart"
# ---------------------------------------------------------------------------
DECOY_ACTIVITY_LINES = st.sampled_from(
    [
        "Proc # 0: BroadcastRecord{u0 com.samsung.android.mhshome/.BootReceiver}",
        "PausedActivity: ActivityRecord{u0 com.samsung.android.mhshome/.MainActivity}",
        "StoppedActivity: ActivityRecord{u0 com.samsung.android.mhshome/.MainActivity}",
        "Initializing: ActivityRecord{u0 com.samsung.android.mhshome/.MainActivity}",
        "ResumedActivity: ActivityRecord{u0 com.android.settings/.FallbackHome}",
        "ResumedActivity: ActivityRecord{u0 com.samsung.android.mhshome/.OtherActivity}",
    ]
)


@settings(**SHELL_SETTINGS)
@given(decoys=st.lists(DECOY_ACTIVITY_LINES, min_size=1, max_size=12))
def test_prop_bug_19c9fcf_transient_receiver_or_non_resumed_never_triggers_early_kill(decoys: list[str]) -> None:
    """Transient mhshome broadcast receivers or Paused/Stopped MainActivity states never satisfy home_ok early."""
    with AndroidSim() as sim:
        # Even though pidof com.samsung.android.mhshome exists from poll 1 (receiver process),
        # MainActivity only reaches Resumed after all decoy polls.
        sim.add_proc_pid(777, "mnt:[777]", proc_name="com.samsung.android.mhshome")
        for idx, line in enumerate(decoys, start=1):
            (sim.sim / f"home_trace_{idx}").write_text(line + "\n")
        resume_at = len(decoys) + 1
        (sim.sim / "home_resume_at_poll").write_text(f"{resume_at}\n")

        res = sim.run_script("apply.sh")
        assert res.returncode == 0
        kills = [int(x) for x in (sim.sim / "phone_kill_home_polls").read_text().splitlines()]
        assert kills == [resume_at]

        # Warm re-run on the same boot skips home_ok polling and phone kill entirely
        res2 = sim.run_script("apply.sh")
        assert res2.returncode == 0
        assert [int(x) for x in (sim.sim / "phone_kill_home_polls").read_text().splitlines()] == [resume_at]
        assert int((sim.sim / "home_polls").read_text().strip()) == resume_at


@settings(**SHELL_SETTINGS)
@given(
    launcher=st.sampled_from(["bitpit.launcher/.ui.HomeActivity", "com.samsung.android.mhshome/.MainActivity"]),
    ready_signal=st.sampled_from(["state=RESUMED", "state=STOPPED\n          firstWindowDrawn=true"]),
    pre_polls=st.integers(min_value=1, max_value=5),
)
def test_prop_third_party_and_sleeping_home_launcher_detection(launcher: str, ready_signal: str, pre_polls: int) -> None:
    """Any non-FallbackHome `mActivityType=home` activity that reached RESUMED or `firstWindowDrawn=true` satisfies `home_ok`."""
    with AndroidSim() as sim:
        pending_dump = (
            "  * Task{111 #1 type=home}\n"
            "    * Hist #0: ActivityRecord{aaa u0 com.android.settings/.FallbackHome t1}\n"
            "        mActivityType=home\n"
            "        state=RESUMED\n"
            "        firstWindowDrawn=true\n"
            f"  * Task{{222 #2 type=home}}\n"
            f"    * Hist #0: ActivityRecord{{bbb u0 {launcher} t2}}\n"
            "        mActivityType=home\n"
            "        state=INITIALIZING\n"
            "        firstWindowDrawn=false\n"
        )
        ready_dump = (
            f"  * Task{{222 #2 type=home}}\n"
            f"    * Hist #0: ActivityRecord{{bbb u0 {launcher} t2}}\n"
            "        mActivityType=home\n"
            f"        {ready_signal}\n"
        )
        for idx in range(1, pre_polls + 1):
            (sim.sim / f"home_trace_{idx}").write_text(pending_dump)
        (sim.sim / f"home_trace_{pre_polls + 1}").write_text(ready_dump)
        (sim.sim / "home_resume_at_poll").write_text("99\n")

        res = sim.run_script("apply.sh")
        assert res.returncode == 0
        kills = [int(x) for x in (sim.sim / "phone_kill_home_polls").read_text().splitlines()]
        assert kills == [pre_polls + 1]
        assert "Launcher activity not resumed" not in (sim.state / "run.log").read_text()


# ---------------------------------------------------------------------------
# 3. Historical git bug 18a2e54:
#    "feat(module): bypass Surfing for system UID when it is installed"
# ---------------------------------------------------------------------------
UNTAGGED_RULE = st.sampled_from(
    [
        "-A BOX_LOCAL -j TPROXY --on-port 7893",
        "-A CLASH_DNS_LOCAL -p udp --dport 53 -j REDIRECT",
        "-A BOX_LOCAL -m owner --uid-owner 0 -j RETURN",
        "-A BOX_LOCAL -d 127.0.0.0/8 -j RETURN",
    ]
)


@settings(**SHELL_SETTINGS)
@given(
    installed=st.booleans(),
    disabled=st.booleans(),
    removed=st.booleans(),
    present_mask=st.lists(st.booleans(), min_size=4, max_size=4),
    user_rules=st.lists(UNTAGGED_RULE, min_size=0, max_size=4),
    repeat_calls=st.integers(min_value=1, max_value=4),
    pre_duplicates=st.integers(min_value=0, max_value=3),
)
def test_prop_bug_18a2e54_surfing_bypass_presence_idempotence_and_drop(
    installed: bool,
    disabled: bool,
    removed: bool,
    present_mask: list[bool],
    user_rules: list[str],
    repeat_calls: int,
    pre_duplicates: int,
) -> None:
    """Bypass rules insert at head iff Surfing is active & chain exists, stay idempotent, and drop restores exact base chain."""
    with AndroidSim() as sim:
        chains = [c for c, keep in zip(SURFING_CHAINS, present_mask) if keep]
        seeded = {c: ([BYPASS_RULE] * pre_duplicates) + list(user_rules) for c in chains}
        sim.setup_surfing(installed=installed, disabled=disabled, removed=removed, chains=chains, base_rules=seeded)

        active = installed and not disabled and not removed
        for _ in range(repeat_calls):
            r = sim.run_func("ensure_surfing_bypass")
            assert r.returncode == 0

        for c in SURFING_CHAINS:
            rules = sim.get_chain_rules(*c)
            if c not in chains:
                assert rules is None
            elif active:
                if pre_duplicates == 0:
                    assert rules == [BYPASS_RULE] + user_rules
                else:
                    assert rules.count(BYPASS_RULE) == pre_duplicates
            else:
                assert rules == ([BYPASS_RULE] * pre_duplicates) + user_rules

        r_drop = sim.run_func("drop_surfing_bypass")
        assert r_drop.returncode == 0
        for c in chains:
            assert sim.get_chain_rules(*c) == user_rules


# ---------------------------------------------------------------------------
# 4. Historical git bug 003aea6 + INV-01 & INV-02:
#    "fix(module): keep the Surfing bypass across chain rebuilds"
#    + Watcher firmware_guard & post-rollback quiescence
# ---------------------------------------------------------------------------
@settings(max_examples=15, deadline=None)
@given(
    events=st.lists(
        st.sampled_from(["rebuild_all", "rebuild_partial", "toggle_disable_on_off", "noop"]),
        min_size=1,
        max_size=5,
    ),
    stop_mode=st.sampled_from(["rollback", "remove_surfing", "disable_self"]),
)
def test_prop_bug_003aea6_and_inv02_watcher_rebuilds_and_rollback_quiescence(
    events: list[str],
    stop_mode: str,
) -> None:
    """Watcher re-asserts RETURN after every Surfing rebuild without absent-chain log spam, and stops on rollback/disable."""
    with AndroidSim() as sim:
        base = {c: ["-A " + c[2] + " -j TPROXY"] for c in SURFING_CHAINS}
        sim.setup_surfing(installed=True, chains=SURFING_CHAINS, base_rules=base)
        assert sim.run_script("apply.sh").returncode == 0

        def rebuild_chains(active_chains: list[tuple[str, str, str]]) -> None:
            for f in (sim.sim / "iptables").glob("*"):
                f.unlink()
            for tool, table, chain in active_chains:
                (sim.sim / "iptables" / f"{tool}_{table}_{chain}").write_text("\n".join(base[(tool, table, chain)]) + "\n")

        # Must NOT enable SIM_FAST_SLEEP for the real background watcher daemon!
        env = sim.env(fast_wait=False, extra={"SURFING_POLL_SEC": "0.03"})
        watcher = subprocess.Popen(
            ["/bin/dash", "-c", f'. "{sim.moddir}/common.sh"; watch_surfing_bypass'],
            env=env,
        )
        try:
            expected = list(SURFING_CHAINS)
            for ev in events:
                if ev == "rebuild_all":
                    expected = list(SURFING_CHAINS)
                    rebuild_chains(expected)
                elif ev == "rebuild_partial":
                    expected = list(SURFING_CHAINS[:2])
                    rebuild_chains(expected)
                elif ev == "toggle_disable_on_off":
                    # Simulate KernelSU Manager Surfing toggle OFF (disable file created) -> ON (disable deleted + chains rebuilt)
                    dis = sim.root / "data/adb/modules/Surfing/disable"
                    dis.write_text("")
                    rebuild_chains([])
                    time.sleep(0.08)
                    assert watcher.poll() is None  # Watcher stays alive across Surfing toggle OFF!
                    expected = list(SURFING_CHAINS)
                    rebuild_chains(expected)
                    dis.unlink()
                for _ in range(30):
                    if all((sim.get_chain_rules(*c) or [""])[0] == BYPASS_RULE for c in expected):
                        break
                    time.sleep(0.02)
                for c in SURFING_CHAINS:
                    rules = sim.get_chain_rules(*c)
                    if c in expected:
                        assert rules is not None and rules[0] == BYPASS_RULE
                    else:
                        assert rules is None

            # Trigger stop condition
            expected = list(SURFING_CHAINS)
            rebuild_chains(expected)
            for _ in range(30):
                if all((sim.get_chain_rules(*c) or [""])[0] == BYPASS_RULE for c in expected):
                    break
                time.sleep(0.02)
            if stop_mode == "rollback":
                rb = sim.run_script("rollback.sh")
                assert rb.returncode == 0
                watcher.wait(timeout=2.0)
                time.sleep(0.08)
                # INV-02: Rules MUST remain dropped after rollback!
                for c in SURFING_CHAINS:
                    assert sim.get_chain_rules(*c) == base[c]
            elif stop_mode == "remove_surfing":
                (sim.root / "data/adb/modules/Surfing/remove").write_text("")
                watcher.wait(timeout=2.0)
            elif stop_mode == "disable_self":
                (sim.moddir / "disable").write_text("")
                watcher.wait(timeout=2.0)
            assert watcher.returncode == 0
            log_text = (sim.state / "run.log").read_text()
            assert "chain absent" not in log_text
            assert "Surfing bypass watch stopped" in log_text
        finally:
            if watcher.poll() is None:
                watcher.kill()
                watcher.wait()


@settings(**SHELL_SETTINGS)
@given(
    bad_uid=st.sampled_from(["0", "1000", "2000"]),
    bad_fw=st.sampled_from([FIRMWARE, "KDDI/SCR01_jp_kdi/SCR01:11/OTHER:user/release-keys", ""]),
)
def test_prop_inv01_firmware_and_root_guard_blocks_all_entrypoints(bad_uid: str, bad_fw: str) -> None:
    """INV-01: When uid != 0 or fingerprint != FIRMWARE, zero mutations happen in apply, rollback, customize, or watcher."""
    if bad_uid == "0" and bad_fw == FIRMWARE:
        return
    with AndroidSim() as sim:
        (sim.sim / "uid").write_text(f"{bad_uid}\n")
        sim.set_prop("ro.build.fingerprint", bad_fw)
        base = {c: ["-A " + c[2] + " -j TPROXY"] for c in SURFING_CHAINS}
        sim.setup_surfing(installed=True, chains=SURFING_CHAINS, base_rules=base)

        assert sim.run_script("apply.sh").returncode != 0
        assert sim.run_script("rollback.sh").returncode != 0
        assert sim.run_func("watch_surfing_bypass", extra_env={"SURFING_POLL_SEC": "0.01"}).returncode == 0
        assert not sim.state.exists()
        for c in SURFING_CHAINS:
            assert sim.get_chain_rules(*c) == base[c]


# ---------------------------------------------------------------------------
# 5. Historical git bug 735d658:
#    "chore(module): renumber 0.1.2 to 0.1.1 ... fix stale version strings"
# ---------------------------------------------------------------------------
def test_prop_bug_735d658_no_drifting_version_strings_in_scripts() -> None:
    """module.prop is the sole version carrier; shell scripts never hardcode semver module versions."""
    prop = (REPO_ROOT / "module.prop").read_text()
    m = re.search(r"^version=(\d+\.\d+\.\d+)$", prop, re.M)
    assert m is not None
    for sh in ("common.sh", "apply.sh", "rollback.sh", "customize.sh", "boot-completed.sh", "uninstall.sh"):
        txt = (REPO_ROOT / sh).read_text()
        # Allow Fossify release URL 1.10.1, forbid hardcoded SCR01 SMS Receive 0.x.y strings
        cleaned = txt.replace("1.10.1", "")
        assert not re.search(r"\b0\.\d+\.\d+\b", cleaned), f"Hardcoded module semver found in {sh}"


# ---------------------------------------------------------------------------
# 6. INV-03 & INV-06: SIM-swap partial-boot livelock freedom & APN deletability
# ---------------------------------------------------------------------------
SIM_NUMERIC = st.from_regex(r"^[2-7][0-9]{4,5}$", fullmatch=True)


@settings(**SHELL_SETTINGS)
@given(
    sim1=SIM_NUMERIC,
    sim2=SIM_NUMERIC,
    fail_mode=st.sampled_from(["overlay_fail", "role_fail", "apn_insert_fail", "full_with_user_toggle_and_dup"]),
)
def test_prop_inv03_inv06_sim_swap_recoverability_and_apn_cleanup(sim1: str, sim2: str, fail_mode: str) -> None:
    """Partial boot failure or user-edited/duplicated APN on SIM1 never livelocks SIM2 after rollback."""
    if sim1 == sim2:
        sim2 = "44099" if sim1 != "44099" else "44010"
    with AndroidSim() as sim:
        sim.set_prop("gsm.sim.operator.numeric", sim1)
        if fail_mode == "overlay_fail":
            (sim.sim / "fail_overlay").write_text("1")
            assert sim.run_script("apply.sh").returncode == 1
            (sim.sim / "fail_overlay").unlink()
        elif fail_mode == "role_fail":
            (sim.sim / "fail_role_bootstrap").write_text("1")
            assert sim.run_script("apply.sh").returncode == 1
            (sim.sim / "fail_role_bootstrap").unlink()
        elif fail_mode == "apn_insert_fail":
            (sim.sim / "apn_insert_fail").write_text("1")
            assert sim.run_script("apply.sh").returncode == 0  # APN insert is best-effort non-fatal
            (sim.sim / "apn_insert_fail").unlink()
        else:
            assert sim.run_script("apply.sh").returncode == 0
            # Simulate user toggling carrier_enabled=0 AND duplicate APN row in database
            db = (sim.sim / "carriers_db").read_text().replace("carrier_enabled=1", "carrier_enabled=0")
            (sim.sim / "carriers_db").write_text(db + db)

        # Swap SIM to sim2, run rollback.sh, reboot into boot-2, run apply.sh
        sim.set_prop("gsm.sim.operator.numeric", sim2)
        rb = sim.run_script("rollback.sh")
        assert rb.returncode == 0, (sim.state / "run.log").read_text()
        assert (sim.sim / "carriers_db").read_text().strip() == ""
        assert not (sim.state / "apn_numeric").exists()

        sim.set_boot_id("boot-uuid-0002")
        ap2 = sim.run_script("apply.sh")
        assert ap2.returncode == 0, (sim.state / "run.log").read_text()
        expected_mcc, expected_mnc = sim2[:3], sim2[3:]
        db_after = (sim.sim / "carriers_db").read_text()
        assert f"numeric={sim2}," in db_after
        last_binds = (sim.sim / "last_apn_binds").read_text()
        assert f"mcc:s:{expected_mcc}" in last_binds and f"mnc:s:{expected_mnc}" in last_binds


# ---------------------------------------------------------------------------
# 7. INV-07: Fuzzing real POSIX `role()` and `switch_value()` parsers
# ---------------------------------------------------------------------------
@settings(**PARSER_SETTINGS)
@given(
    dumpsys_fails=st.booleans(),
    include_user0=st.booleans(),
    include_user10_foreign=st.booleans(),
    sms_state=st.sampled_from(["absent", "empty", "braced_omitted_holders", "fossify", "braced_fossify", "foreign", "truncated_eof", "missing_holders_bleed"]),
    next_role_holder=st.sampled_from(["", APP, "bitpit.launcher", "com.samsung.android.dialer"]),
)
def test_prop_inv07_role_parser_fuzzing(
    dumpsys_fails: bool,
    include_user0: bool,
    include_user10_foreign: bool,
    sms_state: str,
    next_role_holder: str,
) -> None:
    """Fuzz `role()` against timeouts, missing User 0, Samsung braced empty role blocks, truncated blocks, and adjacent role bleed."""
    with AndroidSim() as sim:
        lines: list[str] = []
        if include_user10_foreign:
            lines += ["user_id=10", "  name=android.app.role.SMS", "  holders=[com.foreign.user10]"]
        if include_user0:
            lines.append("user_id=0")
            if sms_state == "empty":
                lines += ["  name=android.app.role.SMS", "  holders=[]"]
            elif sms_state == "braced_omitted_holders":
                lines += [
                    "  roles=[",
                    "    {",
                    "      name=android.app.role.SMS",
                    "    }",
                    "    {",
                    "      name=android.app.role.HOME",
                    f"      holders={next_role_holder}",
                    "    }",
                    "  ]",
                ]
            elif sms_state == "fossify":
                lines += ["  name=android.app.role.SMS", f"  holders=[{APP}]"]
            elif sms_state == "braced_fossify":
                lines += ["  {", "    name=android.app.role.SMS", f"    holders={APP}", "  }"]
            elif sms_state == "foreign":
                lines += ["  name=android.app.role.SMS", "  holders=[com.google.android.apps.messaging]"]
            elif sms_state == "truncated_eof":
                lines += ["  {", "    name=android.app.role.SMS"]
            elif sms_state == "missing_holders_bleed":
                lines += ["  name=android.app.role.SMS", "  name=android.app.role.DIALER", f"  holders=[{next_role_holder}]"]
            if sms_state not in ("truncated_eof", "missing_holders_bleed", "braced_omitted_holders"):
                lines += ["  name=android.app.role.DIALER", f"  holders=[{next_role_holder}]"]
        (sim.sim / "raw_dumpsys_role").write_text("\n".join(lines) + "\n")
        if dumpsys_fails:
            (sim.sim / "dumpsys_role_fail").write_text("1")

        res = sim.run_func("role")
        if not dumpsys_fails and include_user0 and sms_state in ("absent", "empty", "braced_omitted_holders"):
            assert res.returncode == 0
            assert res.stdout.strip() == "null"
        elif not dumpsys_fails and include_user0 and sms_state in ("fossify", "braced_fossify"):
            assert res.returncode == 0
            assert res.stdout.strip() == APP
        elif not dumpsys_fails and include_user0 and sms_state == "foreign":
            assert res.returncode == 2
        else:
            assert res.returncode == 1


def test_prop_busybox_posix_ere_no_escaped_brackets_in_charclass() -> None:
    """Strict POSIX ERE (BusyBox/musl awk under KernelSU ASH_STANDALONE=1) treats `\\` literally inside `[...]`.

    Forbid `[...\\]...]` / `[...\\[...]` patterns across all module shell scripts so `ASH_STANDALONE=1` never hits
    `awk: bad regex ... repetition-operator operand invalid`.
    """
    for sh in ("common.sh", "apply.sh", "rollback.sh", "customize.sh", "boot-completed.sh", "uninstall.sh"):
        txt = (REPO_ROOT / sh).read_text()
        assert not re.search(r"\[[^\n\]]*\\[\[\]]", txt), f"Non-POSIX escaped bracket inside [...] in {sh}"


@settings(**SHELL_SETTINGS)
@given(
    role_fails=st.integers(min_value=0, max_value=7),
    scroot_fails=st.integers(min_value=0, max_value=4),
    foreign_holder=st.booleans(),
)
def test_prop_transient_boot_dumpsys_timeouts_recover_without_false_foreign_role(
    role_fails: int,
    scroot_fails: int,
    foreign_holder: bool,
) -> None:
    """Transient boot-time `dumpsys` timeouts retry cleanly; persistent failures never misreport a foreign SMS role."""
    with AndroidSim() as sim:
        (sim.sim / "dumpsys_role_fail_until").write_text(f"{role_fails}\n")
        (sim.sim / "dumpsys_scroot_fail_until").write_text(f"{scroot_fails}\n")
        if foreign_holder:
            (sim.sim / "role_holder").write_text("com.google.android.apps.messaging\n")

        res = sim.run_script("apply.sh")
        log_text = (sim.state / "run.log").read_text()
        if role_fails >= 5:
            assert res.returncode == 1
            assert "Cannot read SMS role state" in log_text
            assert "Another package holds the SMS role" not in log_text
            assert (sim.sim / "overlay_state").read_text().strip() == "STATE_DISABLED"
        elif foreign_holder:
            assert res.returncode == 1
            assert "Another package holds the SMS role" in log_text
            assert (sim.sim / "overlay_state").read_text().strip() == "STATE_DISABLED"
            assert int((sim.sim / "role_polls").read_text().strip()) == role_fails + 1
        else:
            assert res.returncode == 0, log_text
            assert "Active: capability true, role=org.fossify.messages" in log_text


@settings(**PARSER_SETTINGS)
@given(
    volte_val=st.sampled_from(["0", "1"]),
    decoy_col=st.sampled_from(["display_name=volte", "service_name=smsip", "spn_name=other"]),
    decoy_after=st.booleans(),
)
def test_prop_inv07_switch_value_ignores_suffix_name_columns(volte_val: str, decoy_col: str, decoy_after: bool) -> None:
    """`switch_value` anchors exact `name=` column so `*_name=` columns never overwrite `name`."""
    with AndroidSim() as sim:
        if decoy_after:
            row = f"Row: 0 _id=1, name=volte, {decoy_col}, enabled={volte_val}\n"
        else:
            row = f"Row: 0 _id=1, {decoy_col}, name=volte, enabled={volte_val}\n"
        (sim.sim / "raw_ims_query").write_text(row)
        res = sim.run_func("switch_value volte")
        assert res.returncode == 0
        assert res.stdout.strip() == volte_val


# ---------------------------------------------------------------------------
# 8. INV-08 + Multi-PID idmap2d + Fossify TOCTOU Defense
# ---------------------------------------------------------------------------
@settings(**SHELL_SETTINGS)
@given(
    ephemeral_has_sibling=st.booleans(),
    stacked_binds=st.integers(min_value=1, max_value=3),
    idmap_pids_count=st.integers(min_value=0, max_value=3),
)
def test_prop_inv08_ephemeral_pid_rollback_and_multipid_idmap2d(
    ephemeral_has_sibling: bool,
    stacked_binds: int,
    idmap_pids_count: int,
) -> None:
    """Rollback handles dying ephemeral PIDs, sibling namespaces, stacked binds, foreign mounts, and multi-PID idmap2d."""
    with AndroidSim() as sim:
        idmap_pids = sim.spawn_idmap2d(idmap_pids_count) if idmap_pids_count else []
        assert sim.run_script("apply.sh").returncode == 0
        for p in idmap_pids:
            # All idmap2d instances were killed despite space-separated pidof output
            rc = subprocess.run(["/bin/kill", "-0", str(p)], capture_output=True).returncode
            assert rc != 0

        # Add an app namespace with stacked candidate mounts + ephemeral PID dying on umount
        eph_ns = "mnt:[ephemeral_900]"
        sim.add_proc_pid(901, eph_ns, mounted=True)
        stack_file = sim.sim / "ns" / eph_ns / "stack"
        stack_file.write_text(f"{sim.moddir / 'payload/AccentColorCinnamonOverlay.apk'}\n" * stacked_binds)
        (sim.sim / "die_after_umount_901").write_text("1")
        if ephemeral_has_sibling:
            sim.add_proc_pid(902, eph_ns, mounted=True)

        # Add a foreign mount namespace (must NOT be touched or cause failure unless watched)
        foreign_apk = sim.tmp / "foreign.apk"
        foreign_apk.write_text("FAKE_SHA256:" + ("f" * 64) + "\n")
        sim.add_proc_pid(950, "mnt:[foreign_950]")
        (sim.sim / "ns/mnt:[foreign_950]/stack").write_text(f"{foreign_apk}\n")
        (sim.sim / "ns/mnt:[foreign_950]/mountinfo").write_text(f"30 20 0:25 / {sim.target} rw - ext4 /dev/block/dm-0 rw\n")

        rb = sim.run_script("rollback.sh")
        assert rb.returncode == 0, (sim.state / "run.log").read_text()
        if ephemeral_has_sibling:
            assert (sim.sim / "ns" / eph_ns / "stack").read_text().strip() == ""
        assert (sim.sim / "ns/mnt:[foreign_950]/stack").read_text().strip() == str(foreign_apk)
        # Zero temporary files left in /data/local/tmp
        assert list((sim.root / "data/local/tmp").iterdir()) == []


def test_prop_fossify_fetch_and_toctou_swap_defense() -> None:
    """Missing Fossify is fetched & hash-verified; a `/data/local/tmp` TOCTOU swap during `pm install` is caught & uninstalled."""
    with AndroidSim() as sim:
        (sim.sim / "fossify_apk_path").unlink()
        (sim.sim / "toctou_corrupt_on_install").write_text("1")
        res_attack = sim.run_script("apply.sh")
        assert res_attack.returncode == 1
        assert not (sim.sim / "fossify_apk_path").exists()

        (sim.sim / "toctou_corrupt_on_install").unlink()
        res_clean = sim.run_script("apply.sh")
        assert res_clean.returncode == 0
        assert (sim.sim / "fossify_apk_path").exists()


@settings(max_examples=8, deadline=None)
@given(fossify_preinstalled=st.booleans(), tamper_payload=st.booleans())
def test_prop_installer_uninstaller_and_v012_state_upgrade(fossify_preinstalled: bool, tamper_payload: bool) -> None:
    """`customize.sh`, `uninstall.sh`, and upgrading from a wedged v0.1.2 `$STATE` directory all preserve contracts."""
    with AndroidSim() as sim:
        if not fossify_preinstalled:
            (sim.sim / "fossify_apk_path").unlink()
        if tamper_payload:
            (sim.moddir / "payload/AccentColorCinnamonOverlay.apk").write_text("TAMPERED")

        cust = sim.run_func(
            'ui_print() { printf "UI:%s\\n" "$*"; }\n'
            'abort() { printf "ABORT:%s\\n" "$*"; exit 1; }\n'
            'set_perm_recursive() { :; }\n'
            'set_perm() { chmod "$5" "$1"; }\n'
            '. "$MODDIR/customize.sh"'
        )
        if tamper_payload:
            assert cust.returncode == 1 and "ABORT:Payload hash mismatch" in cust.stdout
            return
        assert cust.returncode == 0
        assert ("Fossify Messages absent" in cust.stdout) == (not fossify_preinstalled)

        # Simulate upgrading a wedged v0.1.2 state directory (installed=1, apn_numeric=44010, NO apn_requested!)
        sim.state.mkdir(parents=True, exist_ok=True)
        for k, v in [("installed", "1"), ("firmware", FIRMWARE), ("role", "null"), ("enabled", "0"), ("volte", "unknown"), ("smsip", "0"), ("apn_numeric", "44010")]:
            (sim.state / k).write_text(v + "\n")
        uninst = sim.run_script("uninstall.sh")
        assert uninst.returncode == 0
        assert not (sim.state / "apn_numeric").exists()
        assert (sim.state / "transaction").read_text().strip() == "rolled_back"


# ---------------------------------------------------------------------------
# 9. INV-04 & INV-05: Stateful RuleBasedStateMachine over apply / rollback / boots / user edits
# ---------------------------------------------------------------------------
class ModuleLifecycleMachine(RuleBasedStateMachine):
    """Stateful property test exercising arbitrary sequences of boots, apply, rollback, delayed IMS, and user edits."""

    def __init__(self) -> None:
        super().__init__()
        self.sim = AndroidSim()
        self.boot_num = 1
        self.active = False
        self.baseline: dict[str, str] | None = None

    def teardown(self) -> None:
        self.sim.close()

    def _device_snapshot(self) -> dict[str, str]:
        return {
            "role": (self.sim.sim / "role_holder").read_text().strip() or "null",
            "enabled": (self.sim.sim / "app_enabled").read_text().strip(),
            "volte": (self.sim.sim / "ims_volte").read_text().strip(),
            "smsip": (self.sim.sim / "ims_smsip").read_text().strip(),
            "apn_empty": str((self.sim.sim / "carriers_db").read_text().strip() == ""),
        }

    @initialize(
        en=st.sampled_from(["0", "1"]),
        volte=st.sampled_from(["0", "1"]),
        smsip=st.sampled_from(["0", "1"]),
        sim_num=st.sampled_from(["44010", "46000", "310260"]),
    )
    def init_device(self, en: str, volte: str, smsip: str, sim_num: str) -> None:
        (self.sim.sim / "app_enabled").write_text(f"{en}\n")
        (self.sim.sim / "ims_volte").write_text(f"{volte}\n")
        (self.sim.sim / "ims_smsip").write_text(f"{smsip}\n")
        self.sim.set_prop("gsm.sim.operator.numeric", sim_num)

    @rule(delayed_ims=st.booleans())
    def run_apply(self, delayed_ims: bool) -> None:
        cur_en = (self.sim.sim / "app_enabled").read_text().strip()
        if cur_en == "2":
            # INV-05: User-disabled Fossify must always be refused without running pm enable
            (self.sim.sim / "pm_state_mutations").write_text("")
            res = self.sim.run_script("apply.sh")
            assert res.returncode == 1
            assert (self.sim.sim / "pm_state_mutations").read_text() == ""
            assert (self.sim.sim / "app_enabled").read_text().strip() == "2"
            return

        if not self.active and self.baseline is None:
            self.baseline = self._device_snapshot()

        (self.sim.sim / "ims_calls").write_text("0\n")
        # Fail first 2 IMS queries (baseline volte + smsip) to test lazy unknown->0/1 resolution!
        (self.sim.sim / "ims_fail_until").write_text("2\n" if delayed_ims else "0\n")

        res = self.sim.run_script("apply.sh")
        assert res.returncode == 0, (self.sim.state / "run.log").read_text()
        self.active = True

    @rule()
    def run_rollback(self) -> None:
        res = self.sim.run_script("rollback.sh")
        assert res.returncode == 0, (self.sim.state / "run.log").read_text()
        if self.baseline is not None:
            snap = self._device_snapshot()
            assert snap == self.baseline, f"Rollback drift: got {snap}, expected {self.baseline}"
        self.active = False
        self.baseline = None

    @rule()
    def reboot_device(self) -> None:
        self.boot_num += 1
        self.sim.set_boot_id(f"boot-uuid-{self.boot_num:04d}")
        (self.sim.sim / "phone_capable").write_text("false\n")
        (self.sim.sim / "overlay_state").write_text("STATE_DISABLED\n")
        for ns_stack in (self.sim.sim / "ns").glob("*/stack"):
            ns_stack.write_text("")
        for mi in (self.sim.sim / "ns").glob("*/mountinfo"):
            mi.write_text("20 1 0:25 / /product ro - ext4 /dev/block/dm-0 ro\n")

    @rule(
        en=st.sampled_from(["0", "1", "2"]),
        volte=st.sampled_from(["0", "1"]),
        sim_num=st.sampled_from(["44010", "46001"]),
    )
    def user_edits_when_rolled_back(self, en: str, volte: str, sim_num: str) -> None:
        if not self.active and self.baseline is None:
            (self.sim.sim / "app_enabled").write_text(f"{en}\n")
            (self.sim.sim / "ims_volte").write_text(f"{volte}\n")
            self.sim.set_prop("gsm.sim.operator.numeric", sim_num)
        elif self.active and en == "2":
            # User disables Fossify while module is installed, then reboots
            (self.sim.sim / "app_enabled").write_text("2\n")
            (self.sim.sim / "role_holder").write_text("")

    @invariant()
    def check_active_postconditions(self) -> None:
        if self.active and (self.sim.sim / "app_enabled").read_text().strip() != "2":
            assert (self.sim.state / "transaction").read_text().strip() == "committed"


TestModuleLifecycle = ModuleLifecycleMachine.TestCase
TestModuleLifecycle.settings = settings(max_examples=12, stateful_step_count=8, deadline=None)
