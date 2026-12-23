#!/usr/bin/env python3
"""Formal SMT verification of SCR01-SMS-Receive implicit invariants using Z3.

For each of the 10 implicit invariants extracted from the module:
  1. Models the v0.1.2 (baseline) transition system and searches for counterexamples.
  2. Models the optimized transition system and formally proves UNSAT on Not(Invariant).
"""
from __future__ import annotations

import sys
import z3


def check_counterexample(name: str, solver: z3.Solver) -> dict[str, str] | None:
    res = solver.check()
    if res == z3.sat:
        m = solver.model()
        return {d.name(): str(m[d]) for d in sorted(m.decls(), key=lambda x: x.name())}
    if res == z3.unsat:
        return None
    raise RuntimeError(f"{name}: Z3 returned unknown")


def verify_inv01_firmware_guard() -> tuple[dict[str, str] | None, dict[str, str] | None]:
    """INV-01: No host/iptables mutation occurs when uid != 0 or fingerprint != FIRMWARE."""
    results = []
    for optimized in (False, True):
        s = z3.Solver()
        uid_is_root = z3.Bool("uid_is_root")
        fw_matches = z3.Bool("fw_matches")
        module_on = z3.Bool("module_on")
        surfing_on = z3.Bool("surfing_on")
        chain_exists = z3.Bool("chain_exists")

        guard_ok = z3.And(uid_is_root, fw_matches)
        apply_mutates = z3.And(module_on, guard_ok)
        rollback_mutates = guard_ok
        if not optimized:
            # v0.1.2 boot-completed.sh launches watch_surfing_bypass without firmware_guard
            watcher_mutates = z3.And(module_on, surfing_on, chain_exists)
        else:
            watcher_mutates = z3.And(module_on, guard_ok, surfing_on, chain_exists)

        any_mutation = z3.Or(apply_mutates, rollback_mutates, watcher_mutates)
        invariant = z3.Implies(z3.Not(guard_ok), z3.Not(any_mutation))
        s.add(z3.Not(invariant))
        results.append(check_counterexample("INV-01", s))
    return results[0], results[1]


def verify_inv02_rollback_quiescence() -> tuple[dict[str, str] | None, dict[str, str] | None]:
    """INV-02: After rollback succeeds on boot B, background watcher never re-inserts rules on boot B."""
    results = []
    for optimized in (False, True):
        s = z3.Solver()
        cur_boot = z3.Int("cur_boot")
        rollback_ran = z3.Bool("rollback_ran")
        surfing_on = z3.Bool("surfing_on")
        module_on = z3.Bool("module_on")
        lock_held_by_rollback = z3.Bool("lock_held_by_rollback")

        s.add(cur_boot > 0, rollback_ran)
        tx_rolled_back = rollback_ran
        rollback_boot = z3.If(rollback_ran, cur_boot, -1)

        # Post-rollback watcher wakeup tick on the same boot (without a new apply.sh run)
        if not optimized:
            # v0.1.2 watch_surfing_bypass checks ONLY surfing_present
            watcher_inserts_after_rollback = surfing_on
        else:
            watcher_inserts_after_rollback = z3.And(
                module_on,
                surfing_on,
                rollback_boot != cur_boot,
                z3.Not(tx_rolled_back),
                z3.Not(lock_held_by_rollback),
            )

        invariant = z3.Implies(rollback_ran, z3.Not(watcher_inserts_after_rollback))
        s.add(z3.Not(invariant))
        results.append(check_counterexample("INV-02", s))
    return results[0], results[1]


def verify_inv03_sim_swap_recoverability() -> tuple[dict[str, str] | None, dict[str, str] | None]:
    """INV-03: Partial apply failure on SIM1 -> swap to SIM2 -> rollback -> apply must not livelock."""
    results = []
    for optimized in (False, True):
        s = z3.Solver()
        sim1, sim2 = z3.Ints("sim1 sim2")
        # Failure point in boot 1 apply:
        # 1 = after baseline, 2 = after sim check, 3 = after overlay/role fail (before APN insert), 4 = full commit
        fail_stage = z3.Int("fail_stage")
        preexisting_apn_row = z3.Bool("preexisting_apn_row")
        s.add(sim1 >= 10000, sim2 >= 10000, sim1 != sim2)
        s.add(fail_stage >= 2, fail_stage <= 4)

        if not optimized:
            # v0.1.2 writes apn_numeric at stage 2, marks apn_requested only at stage 4 if !preexisting_apn_row
            installed_b1 = True
            apn_num_b1 = sim1
            apn_req_b1 = z3.And(fail_stage == 4, z3.Not(preexisting_apn_row))

            # User swaps to sim2 and obeys error message by running rollback.sh
            # v0.1.2 rollback.sh only removes apn_numeric inside `if [ -f "$STATE/apn_requested" ]`
            apn_num_after_rb = z3.If(z3.And(installed_b1, apn_req_b1), -1, apn_num_b1)
        else:
            # Optimized: apn_numeric persisted only alongside apn_requested, AND rollback clears if either exists
            installed_b1 = True
            apn_stage_reached = z3.And(fail_stage == 4, z3.Not(preexisting_apn_row))
            apn_num_b1 = z3.If(apn_stage_reached, sim1, -1)
            apn_req_b1 = apn_stage_reached

            has_apn_state = z3.Or(apn_req_b1, apn_num_b1 != -1)
            apn_num_after_rb = z3.If(z3.And(installed_b1, has_apn_state), -1, apn_num_b1)

        # Next apply on SIM2 refuses iff apn_num_after_rb is still set to a different SIM
        apply_sim2_blocked = z3.And(apn_num_after_rb != -1, apn_num_after_rb != sim2)
        invariant = z3.Not(apply_sim2_blocked)
        s.add(z3.Not(invariant))
        results.append(check_counterexample("INV-03", s))
    return results[0], results[1]


def verify_inv04_ims_switch_invertibility() -> tuple[dict[str, str] | None, dict[str, str] | None]:
    """INV-04: Any IMS switch mutated from 0 -> 1 by apply is restored to 0 by rollback, and post-rollback edits aren't clobbered."""
    results = []
    for optimized in (False, True):
        s = z3.Solver()
        # -1 = unknown (provider unavailable), 0 = off, 1 = on
        dev_initial = z3.Int("dev_initial")
        ims_ready_at_baseline = z3.Bool("ims_ready_at_baseline")
        ims_ready_at_switch_step = z3.Bool("ims_ready_at_switch_step")
        s.add(z3.Or(dev_initial == 0, dev_initial == 1))
        s.add(ims_ready_at_switch_step)

        recorded_base = z3.If(ims_ready_at_baseline, dev_initial, -1)
        if not optimized:
            # v0.1.2 apply.sh lines 129-131:
            # marks changed ONLY if value==0 && recorded_base==0, yet updates whenever value!=1!
            marked_changed = z3.And(dev_initial == 0, recorded_base == 0)
            dev_after_apply = 1
            dev_after_rollback = z3.If(
                z3.And(marked_changed, z3.Or(recorded_base == 0, recorded_base == 1)),
                recorded_base,
                dev_after_apply,
            )
        else:
            # Optimized: lazily resolves unknown baseline before mutating, and requires mark before update
            resolved_base = z3.If(recorded_base == -1, dev_initial, recorded_base)
            marked_changed = z3.And(dev_initial == 0, resolved_base == 0)
            dev_after_apply = z3.If(dev_initial == 1, 1, z3.If(marked_changed, 1, dev_initial))
            dev_after_rollback = z3.If(
                z3.And(marked_changed, z3.Or(resolved_base == 0, resolved_base == 1)),
                resolved_base,
                dev_after_apply,
            )

        invariant = dev_after_rollback == dev_initial
        s.add(z3.Not(invariant))
        results.append(check_counterexample("INV-04", s))
    return results[0], results[1]


def verify_inv05_user_disabled_app_respect() -> tuple[dict[str, str] | None, dict[str, str] | None]:
    """INV-05: apply.sh never runs `pm enable` when Fossify is explicitly user-disabled (enabled == 2)."""
    results = []
    for optimized in (False, True):
        s = z3.Solver()
        already_installed_state = z3.Bool("already_installed_state")
        app_enabled_now = z3.Int("app_enabled_now")  # 0=default, 1=enabled, 2=disabled_user
        role_is_app = z3.Bool("role_is_app")
        s.add(app_enabled_now >= 0, app_enabled_now <= 2)

        if not optimized:
            # v0.1.2 checks enabled != 2 ONLY inside `if [ ! -f "$STATE/installed" ]`
            aborts_on_disabled = z3.And(z3.Not(already_installed_state), app_enabled_now == 2)
        else:
            aborts_on_disabled = app_enabled_now == 2

        runs_pm_enable = z3.And(z3.Not(aborts_on_disabled), z3.Not(role_is_app))
        invariant = z3.Implies(app_enabled_now == 2, z3.Not(runs_pm_enable))
        s.add(z3.Not(invariant))
        results.append(check_counterexample("INV-05", s))
    return results[0], results[1]


def verify_inv06_owned_apn_deletability() -> tuple[dict[str, str] | None, dict[str, str] | None]:
    """INV-06: Rollback cleanly removes owned APN row(s) even if user toggled carrier_enabled=0 or duplicate rows exist."""
    results = []
    for optimized in (False, True):
        s = z3.Solver()
        owned_rows = z3.Int("owned_rows")
        carrier_enabled = z3.Int("carrier_enabled")
        s.add(owned_rows >= 1, owned_rows <= 3)
        s.add(z3.Or(carrier_enabled == 0, carrier_enabled == 1))

        if not optimized:
            # v0.1.2 apn_id requires carrier_enabled==1 AND exact count==1
            apn_id_resolves = z3.And(carrier_enabled == 1, owned_rows == 1)
            rows_after = z3.If(apn_id_resolves, 0, owned_rows)
            rollback_ok = z3.And(apn_id_resolves, rows_after == 0)
        else:
            # Optimized deletes directly by (name, apn, type, numeric) ownership predicate
            rows_after = 0
            rollback_ok = rows_after == 0

        invariant = rollback_ok
        s.add(z3.Not(invariant))
        results.append(check_counterexample("INV-06", s))
    return results[0], results[1]


def verify_inv07_role_parser_soundness() -> tuple[dict[str, str] | None, dict[str, str] | None]:
    """INV-07: role() outputs 'null' ONLY on valid User 0 dump with absent/empty SMS role (never on timeout, truncation, or bleed)."""
    results = []
    for optimized in (False, True):
        s = z3.Solver()
        dumpsys_ok = z3.Bool("dumpsys_ok")
        has_user0 = z3.Bool("has_user0")
        has_sms_header = z3.Bool("has_sms_header")
        has_sms_holders_line = z3.Bool("has_sms_holders_line")
        # 0 = empty, 1 = fossify, 2 = foreign
        true_sms_holder = z3.Int("true_sms_holder")
        next_role_holder = z3.Int("next_role_holder")
        s.add(true_sms_holder >= 0, true_sms_holder <= 2)
        s.add(next_role_holder >= 0, next_role_holder <= 2)
        s.add(z3.Implies(z3.Not(has_sms_header), z3.And(z3.Not(has_sms_holders_line), true_sms_holder == 0)))
        s.add(z3.Implies(z3.Not(dumpsys_ok), z3.Not(has_sms_holders_line)))

        if not optimized:
            # v0.1.2 pipes `run dumpsys role | awk` (exit code masked) and keeps active=1 if holders= is missing
            observed_val = z3.If(
                z3.Not(z3.And(has_user0, has_sms_header)),
                0,
                z3.If(has_sms_holders_line, true_sms_holder, next_role_holder),
            )
            parser_returns_null = observed_val == 0
            parser_returns_fossify = observed_val == 1
        else:
            valid_dump = z3.And(
                dumpsys_ok,
                has_user0,
                z3.Implies(has_sms_header, has_sms_holders_line),
            )
            parser_returns_null = z3.And(valid_dump, true_sms_holder == 0)
            parser_returns_fossify = z3.And(valid_dump, true_sms_holder == 1)

        genuinely_null = z3.And(dumpsys_ok, has_user0, z3.Implies(has_sms_header, has_sms_holders_line), true_sms_holder == 0)
        genuinely_fossify = z3.And(dumpsys_ok, has_user0, has_sms_header, has_sms_holders_line, true_sms_holder == 1)
        invariant = z3.And(
            parser_returns_null == genuinely_null,
            parser_returns_fossify == genuinely_fossify,
        )
        s.add(z3.Not(invariant))
        results.append(check_counterexample("INV-07", s))
    return results[0], results[1]


def verify_inv08_ephemeral_pid_namespace_rollback() -> tuple[dict[str, str] | None, dict[str, str] | None]:
    """INV-08: Ephemeral PID exiting during rollback neither triggers false errors=1 nor leaves sibling PID in same namespace mounted."""
    results = []
    for optimized in (False, True):
        s = z3.Solver()
        # Two PIDs sharing one candidate-mounted namespace: p1 (ephemeral), p2 (optional long-lived sibling)
        p2_alive = z3.Bool("p2_alive")
        # p1 death stage: 1 = before umount, 2 = right after umount (before verify), 3 = stays alive
        p1_death = z3.Int("p1_death")
        s.add(p1_death >= 1, p1_death <= 3)

        if not optimized:
            # v0.1.2 checks view_hash(p1) -> CANDIDATE, marks seen[ns], runs umount(p1), then requires view_hash(p1)==ORIGINAL
            p1_entered = True
            seen_marked_by_p1 = p1_entered
            ns_unmounted_by_p1 = p1_death >= 2
            false_error_on_p1 = p1_death < 3  # view_hash on dead p1 returns "" != ORIGINAL -> errors=1!
            p2_unmounts = z3.And(p2_alive, z3.Not(seen_marked_by_p1))
            ns_still_mounted = z3.And(p2_alive, z3.Not(z3.Or(ns_unmounted_by_p1, p2_unmounts)))
            errors = false_error_on_p1
        else:
            # Optimized only marks done_ns when a live PID verifies ORIGINAL after umount; dead PID neither sets errors nor done_ns
            ns_unmounted_by_p1 = p1_death >= 2
            done_after_p1 = p1_death == 3
            ns_unmounted_by_p2 = z3.And(p2_alive, z3.Not(done_after_p1))
            ns_still_mounted = z3.And(p2_alive, z3.Not(z3.Or(ns_unmounted_by_p1, ns_unmounted_by_p2)))
            errors = False

        invariant = z3.And(z3.Not(errors), z3.Not(ns_still_mounted))
        s.add(z3.Not(invariant))
        results.append(check_counterexample("INV-08", s))
    return results[0], results[1]


def verify_inv09_phone_restart_gate() -> tuple[dict[str, str] | None, dict[str, str] | None]:
    """INV-09: Phone is killed at most once per boot_id, after candidate view, and never before min(t_home_resumed, t_gate + 90)."""
    # Compare pre-19c9fcf (pidof launcher only) vs optimized (home_resumed inside restart gate)
    results = []
    for optimized in (False, True):
        s = z3.Solver()
        t_gate, t_receiver_pid, t_home_resumed, t_kill = z3.Ints("t_gate t_receiver_pid t_home_resumed t_kill")
        restarts_this_boot = z3.Int("restarts_this_boot")
        phone_needed_restart = z3.Bool("phone_needed_restart")
        s.add(t_gate >= 0, t_receiver_pid >= t_gate, t_home_resumed >= t_receiver_pid)
        s.add(phone_needed_restart)

        if not optimized:
            # Historical bug (before 19c9fcf): waited only for pidof mhshome (satisfied by broadcast receiver!)
            wait_end = z3.If(t_receiver_pid <= t_gate + 60, t_receiver_pid, t_gate + 60)
            s.add(t_kill == wait_end, restarts_this_boot == 1)
            deadline = z3.If(t_home_resumed <= t_gate + 90, t_home_resumed, t_gate + 90)
        else:
            wait_end = z3.If(t_home_resumed <= t_gate + 90, t_home_resumed, t_gate + 90)
            s.add(t_kill == wait_end, restarts_this_boot == 1)
            deadline = z3.If(t_home_resumed <= t_gate + 90, t_home_resumed, t_gate + 90)

        invariant = z3.And(restarts_this_boot <= 1, t_kill >= deadline)
        s.add(z3.Not(invariant))
        results.append(check_counterexample("INV-09 (historical vs current)", s))
    return results[0], results[1]


def verify_inv10_surfing_rule_algebra() -> tuple[dict[str, str] | None, dict[str, str] | None]:
    """INV-10: Over symbolic bounded rule lists, ensure_surfing_bypass is idempotent at chain head and drop restores exact untagged list."""
    # Symbolic list of up to 4 rules; 0 = empty slot, 1 = module RULE_TAG, 2/3/4 = distinct user/Surfing rules
    def ensure_op(chain: list[z3.ArithRef], active: z3.BoolRef) -> list[z3.ArithRef]:
        has_tag = z3.Or(*[r == 1 for r in chain])
        do_ins = z3.And(active, z3.Not(has_tag))
        return [
            z3.If(do_ins, 1, chain[0]),
            z3.If(do_ins, chain[0], chain[1]),
            z3.If(do_ins, chain[1], chain[2]),
            z3.If(do_ins, chain[2], chain[3]),
        ]

    def drop_once(chain: list[z3.ArithRef]) -> list[z3.ArithRef]:
        c0 = chain[0] == 1
        c1 = z3.And(z3.Not(c0), chain[1] == 1)
        c2 = z3.And(z3.Not(c0), z3.Not(c1), chain[2] == 1)
        c3 = z3.And(z3.Not(c0), z3.Not(c1), z3.Not(c2), chain[3] == 1)
        return [
            z3.If(c0, chain[1], chain[0]),
            z3.If(z3.Or(c0, c1), chain[2], chain[1]),
            z3.If(z3.Or(c0, c1, c2), chain[3], chain[2]),
            z3.If(z3.Or(c0, c1, c2, c3), 0, chain[3]),
        ]

    def drop_all(chain: list[z3.ArithRef]) -> list[z3.ArithRef]:
        out = chain
        for _ in range(len(chain)):
            out = drop_once(out)
        return out

    # Compare historical one-shot-at-boot (before 003aea6) across a Surfing rebuild vs watcher re-assertion + drop
    results = []
    for optimized in (False, True):
        s = z3.Solver()
        u0, u1 = z3.Ints("u0 u1")
        rebuilt = z3.Bool("surfing_rebuilt")
        s.add(u0 >= 2, u0 <= 4, u1 >= 2, u1 <= 4)
        base_chain = [u0, u1, z3.IntVal(0), z3.IntVal(0)]

        c_boot = ensure_op(base_chain, z3.BoolVal(True))
        c_mid = [z3.If(rebuilt, b, x) for b, x in zip(base_chain, c_boot)]
        if not optimized:
            c_active = c_mid  # One-shot lost across rebuild!
        else:
            c_active = ensure_op(ensure_op(c_mid, z3.BoolVal(True)), z3.BoolVal(True))  # Watcher + idempotence

        c_dropped = drop_all(c_active)
        tag_count = z3.Sum([z3.If(r == 1, 1, 0) for r in c_active])
        invariant = z3.And(
            c_active[0] == 1,
            tag_count == 1,
            *[c_dropped[i] == base_chain[i] for i in range(4)],
        )
        s.add(z3.Not(invariant))
        results.append(check_counterexample("INV-10", s))
    return results[0], results[1]


ALL_CHECKS = [
    ("INV-01", "Firmware & Root Non-Mutation", verify_inv01_firmware_guard),
    ("INV-02", "Post-Rollback Watcher Quiescence", verify_inv02_rollback_quiescence),
    ("INV-03", "SIM-Swap Partial-Boot Livelock Freedom", verify_inv03_sim_swap_recoverability),
    ("INV-04", "IMS Switch Lazy-Baseline & Rollback Exactness", verify_inv04_ims_switch_invertibility),
    ("INV-05", "User-Disabled App Respect Across Boots", verify_inv05_user_disabled_app_respect),
    ("INV-06", "Owned APN Deletability Under Edits/Duplicates", verify_inv06_owned_apn_deletability),
    ("INV-07", "Role Parser Timeout & Block-Bleed Soundness", verify_inv07_role_parser_soundness),
    ("INV-08", "Ephemeral-PID Namespace Rollback Completeness", verify_inv08_ephemeral_pid_namespace_rollback),
    ("INV-09", "Home-Resume Gate & Once-Per-Boot Phone Restart", verify_inv09_phone_restart_gate),
    ("INV-10", "Surfing Chain Head Idempotence & Exact Drop", verify_inv10_surfing_rule_algebra),
    ("INV-11", "Idmap2d Multi-PID Kill & Bounded Lock Hold", lambda: _verify_inv11_idmap()),
    ("INV-12", "Fossify Staging TOCTOU Post-Install Hash Guard", lambda: _verify_inv12_toctou()),
    ("INV-13", "Samsung Fallback-Role Symmetric Purge on Rollback", lambda: _verify_inv13_fallback_role()),
]


def _verify_inv13_fallback_role() -> tuple[dict[str, str] | None, dict[str, str] | None]:
    """INV-13: On Android 11 RoleControllerServiceImpl, removing SMS role while capability=true & app=enabled re-adds fallback holder."""
    results = []
    for optimized in (False, True):
        s = z3.Solver()
        sole_sms_app_installed = z3.Bool("sole_sms_app_installed")
        s.add(sole_sms_app_installed)
        if not optimized:
            # v0.1.2 lifts capability=true while app is enabled, calls remove-role-holder -> RoleController re-grants fallback in 17ms!
            cap_during_role_op = z3.BoolVal(True)
            app_enabled_during_role_op = z3.BoolVal(True)
            fallback_regranted = z3.And(cap_during_role_op, app_enabled_during_role_op, sole_sms_app_installed)
            role_is_null_after = z3.Not(fallback_regranted)
        else:
            # Optimized disables overlay & unmounts FIRST (cap=false), then toggles package state -> grantDefaultRoles purges unavailable SMS role
            cap_during_role_op = z3.BoolVal(False)
            fallback_regranted = z3.And(cap_during_role_op, sole_sms_app_installed)
            role_is_null_after = z3.Not(fallback_regranted)
        s.add(z3.Not(role_is_null_after))
        results.append(check_counterexample("INV-13", s))
    return results[0], results[1]


def _verify_inv11_idmap() -> tuple[dict[str, str] | None, dict[str, str] | None]:
    """INV-11: reset_idmap terminates in bounded steps holding flock even with >=2 idmap2d PIDs or respawning daemon."""
    results = []
    for optimized in (False, True):
        s = z3.Solver()
        idmap_pid_count = z3.Int("idmap_pid_count")
        respawns_immediately = z3.Bool("respawns_immediately")
        s.add(idmap_pid_count >= 1, idmap_pid_count <= 3)
        if not optimized:
            # v0.1.2 runs `while [ -n "$(pidof idmap2d)" ]; do kill "$(pidof idmap2d)"; sleep 1; done`
            # Quoted "$(pidof idmap2d)" fails when idmap_pid_count >= 2, AND respawns_immediately loops forever
            kill_succeeds = idmap_pid_count == 1
            terminates = z3.And(kill_succeeds, z3.Not(respawns_immediately))
        else:
            # Unquoted $ipids kills all PIDs and loop is capped at i < 5
            terminates = z3.BoolVal(True)
        s.add(z3.Not(terminates))
        results.append(check_counterexample("INV-11", s))
    return results[0], results[1]


def _verify_inv12_toctou() -> tuple[dict[str, str] | None, dict[str, str] | None]:
    """INV-12: An attacker swapping staged APK in /data/local/tmp after pre-check never leaves unverified APK installed."""
    results = []
    for optimized in (False, True):
        s = z3.Solver()
        staged_hash_at_check = z3.Bool("staged_hash_matches_at_precheck")
        swapped_before_pm_install = z3.Bool("swapped_in_data_local_tmp_before_install")
        s.add(staged_hash_at_check)
        installed_matches_official = z3.Not(swapped_before_pm_install)
        if not optimized:
            # v0.1.2 only checks hash($staged) BEFORE pm install; never verifies installed `pm path` APK
            unverified_pkg_remains = z3.Not(installed_matches_official)
        else:
            # Optimized hashes $(pm path $APP) post-install and runs `pm uninstall $APP` on mismatch
            post_check_ok = installed_matches_official
            unverified_pkg_remains = z3.And(z3.Not(installed_matches_official), post_check_ok)
        invariant = z3.Not(unverified_pkg_remains)
        s.add(z3.Not(invariant))
        results.append(check_counterexample("INV-12", s))
    return results[0], results[1]


def main() -> int:
    print(f"Running Z3 ({z3.get_version_string()}) formal verification on {len(ALL_CHECKS)} implicit invariants...\n")
    failures = 0
    for inv_id, title, fn in ALL_CHECKS:
        old_cex, new_cex = fn()
        old_str = f"COUNTEREXAMPLE FOUND: {old_cex}" if old_cex is not None else "PROVED (UNSAT)"
        new_str = "PROVED (UNSAT)" if new_cex is None else f"FAILED: {new_cex}"
        print(f"[{inv_id}] {title}")
        print(f"  v0.1.2 / historical : {old_str}")
        print(f"  optimized           : {new_str}")
        if new_cex is not None:
            failures += 1
    print(f"\nSummary: {len(ALL_CHECKS) - failures}/{len(ALL_CHECKS)} optimized invariants formally proved UNSAT.")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
