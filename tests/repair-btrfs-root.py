#!/usr/bin/env python3
"""Exercise supported and ambiguous root configurations without host commands."""

from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
from io import StringIO
import json
import os
from pathlib import Path
from types import SimpleNamespace
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


repo = Path(__file__).resolve().parents[1]
helper = repo / "files/shared/usr/libexec/ptinopedila/repair-btrfs-root"
loader = SourceFileLoader("repair_btrfs_root", str(helper))
spec = spec_from_loader(loader.name, loader)
repair = module_from_spec(spec)
sys.modules[loader.name] = repair
loader.exec_module(repair)

ROOT_SOURCE = "UUID=03e12aa7-194d-44d3-a089-6c33488a7bbc"
ENTRY = (ROOT_SOURCE + " / btrfs subvol=root,compress=zstd:3,x-systemd.device-timeout=0,ro 0 0\n").encode()
HOME_ENTRY = (ROOT_SOURCE + " /var/home btrfs subvol=home,compress=zstd:3 0 0\n").encode()
DEPLOYMENT = "default-" + "a" * 64 + ".0"
PREVIOUS = "default-" + "b" * 64 + ".0"
PINNED = "default-" + "c" * 64 + ".0"
ANOTHER_PREVIOUS = "default-" + "d" * 64 + ".0"


def rollback_snapshot():
    s = legacy_snapshot()
    for key, version, pinned in ((PREVIOUS, "classic-older", False), (PINNED, "home-nvidia", True)):
        s["deployments"].append({"id": key, "version": version, "pinned": pinned})
        s["args"][key] = list(s["args"][DEPLOYMENT])
    return s


def legacy_snapshot():
    return {
        "deployments": [{"id": DEPLOYMENT, "booted": True, "staged": False}],
        "booted": DEPLOYMENT,
        "root_mount": {"source": "composefs", "fstype": "overlay", "fsroot": "/",
                       "options": "ro,lowerdir+=/run/ostree/.private/cfsroot-lower,"
                                  "datadir+=/sysroot/ostree/repo/objects,metacopy=on,redirect_dir=on"},
        "args": {DEPLOYMENT: ["root=" + ROOT_SOURCE, "rootflags=subvol=root", "rw"]},
        "fstab": ENTRY + HOME_ENTRY,
        "root_line": 0,
        "compression": "compress=zstd:3",
        "boot_compression": None,
        "live_compression": None,
        "boot_flags": "subvol=root",
        "boot_id": "initial-boot",
    }


class RootRepairTests(unittest.TestCase):
    def setUp(self):
        self.run_command = repair.run
        self.grubenv = Path(self.enterContext(tempfile.TemporaryDirectory())) / "grubenv"
        self.grubenv.write_bytes(b"boot_success=1\n")
        self.enterContext(patch.object(repair, "GRUBENV", self.grubenv))

        def service_result(*args):
            if args == ("/usr/bin/grub2-editenv", str(self.grubenv), "list"):
                return self.grubenv.read_text().strip()
            self.assertEqual(args[:3], ("/usr/bin/systemctl", "show", "systemd-remount-fs.service"))
            return "Result=success\nExecMainStatus=0"

        self.enterContext(patch.object(repair, "run", side_effect=service_result))

    def test_classic_bootc_status_requests_read_permission(self):
        args = ["/usr/bin/bootc", "status", "--json"]
        failed = subprocess.CompletedProcess(
            args, 1, "", "Status: Preparing for write: Querying root privilege: "
                         "This command must be executed as the root user")
        with (patch.object(os, "geteuid", return_value=1000),
              patch.object(subprocess, "run", return_value=failed),
              self.assertRaises(repair.NeedsRoot)):
            self.run_command(*args)

    def test_recognizes_laptop_layout_and_preserves_explicit_level(self):
        fstab = b"# Anaconda\n" + HOME_ENTRY + ENTRY
        self.assertEqual(repair.parse_fstab(fstab), (2, ROOT_SOURCE, "compress=zstd:3"))

    def test_ambiguous_and_unhandled_options_stop(self):
        for fstab in (
            ENTRY + HOME_ENTRY + ENTRY,
            ENTRY.replace(b",ro", b",noexec,ro"),
            ENTRY.replace(b",ro", b",compress-force=zstd:1,ro"),
            ENTRY.replace(b"subvol=root", b"subvol=@"),
            ENTRY.replace(b"btrfs", b"xfs"),
        ):
            with self.subTest(fstab=fstab), self.assertRaises(repair.Unsafe):
                repair.parse_fstab(fstab)

    def test_preserves_force_compression_and_skips_disabled_entries(self):
        forced = ENTRY.replace(b"compress=", b"compress-force=")
        self.assertEqual(repair.parse_fstab(forced)[2], "compress-force=zstd:3")
        self.assertEqual(repair.parse_fstab(b"# " + forced + HOME_ENTRY), (None, None, None))

    def test_multiple_rootflags_are_ambiguous(self):
        with self.assertRaises(repair.Unsafe):
            repair.rootflags(["rootflags=subvol=root", "rootflags=compress=zstd:1"])

    def test_requires_both_boot_and_live_compression_to_match(self):
        s = legacy_snapshot()
        s.update(boot_compression="compress=zstd:3", live_compression="compress=zstd:1")
        self.assertFalse(repair.live_matches(s, "compress=zstd:3"))
        s["live_compression"] = "compress=zstd:3"
        self.assertTrue(repair.live_matches(s, "compress=zstd:3"))

    def test_unrelated_staged_deployment_blocks_legacy_write(self):
        s = legacy_snapshot()
        s["deployments"].insert(0, {"id": "default-" + "b" * 64 + ".0", "staged": True})
        with redirect_stdout(StringIO()), self.assertRaises(repair.Unsafe):
            repair.report(s, None)

    def test_check_names_expiring_rollback_and_protected_deployments(self):
        s = rollback_snapshot()
        with (patch.object(repair, "snapshot", return_value=s),
              patch.object(repair, "load_transaction", return_value=None),
              patch("builtins.input") as prompt,
              patch.object(repair, "apply") as apply):
            for args in ([], ["check"]):
                with self.subTest(args=args), redirect_stdout(StringIO()) as out:
                    self.assertEqual(repair.main(args), 0)
                    for value in (PREVIOUS, PINNED, DEPLOYMENT, "classic-older", "compress=zstd:3"):
                        self.assertIn(value, out.getvalue())
                    prompt.assert_not_called()
                    apply.assert_not_called()

    def test_apply_without_consent_writes_nothing(self):
        s = rollback_snapshot()
        lock = self.grubenv.parent / "repair.lock"
        with (patch.object(repair, "snapshot", return_value=s),
              patch.object(repair, "load_transaction", return_value=None),
              patch.object(repair, "LOCK", lock),
              patch.object(os, "geteuid", return_value=0),
              patch.object(repair, "apply") as apply):
            for tty, response in ((True, "no"), (True, ""), (True, EOFError()), (False, "yes")):
                with (self.subTest(tty=tty, response=response),
                      patch.object(sys.stdin, "isatty", return_value=tty),
                      patch("builtins.input", side_effect=[response]) as prompt,
                      redirect_stdout(StringIO()), redirect_stderr(StringIO())):
                    self.assertEqual(repair.main(["apply"]), 0 if tty else 1)
                    self.assertEqual(prompt.call_count, int(tty))
                    self.assertFalse(lock.exists())
                    apply.assert_not_called()

    def emulate_root_lock(self):
        lock = self.grubenv.parent / "lock"
        real_fstat = os.fstat

        def file_info(fd):
            info = real_fstat(fd)
            if lock.exists() and os.path.samestat(info, lock.stat()):
                # Emulate a root-owned lock in an unprivileged test directory.
                return SimpleNamespace(st_uid=0, st_mode=info.st_mode)
            return info

        self.enterContext(patch.object(os, "geteuid", return_value=0))
        self.enterContext(patch.object(os, "umask"))
        self.enterContext(patch.object(os, "fstat", side_effect=file_info))
        self.enterContext(patch.object(repair, "LOCK", lock))

    def test_apply_prompts_once_for_risk_and_rechecks_before_stage(self):
        s = rollback_snapshot()
        pinned = deepcopy(s)
        pinned["deployments"][1]["pinned"] = True
        self.emulate_root_lock()
        for first, second, response, prompts, expected in (
            (s, s, "Y", 1, 0), (s, s, "YES", 1, 0),
            (pinned, pinned, None, 0, 0), (s, pinned, "yes", 1, 1),
        ):
            with (self.subTest(response=response, expected=expected),
                  patch.object(repair, "load_transaction", return_value=None),
                  patch.object(repair, "snapshot", side_effect=[first, second]),
                  patch.object(repair, "apply") as apply,
                  patch.object(sys.stdin, "isatty", return_value=True),
                  patch("builtins.input", return_value=response) as prompt,
                  redirect_stdout(StringIO()), redirect_stderr(StringIO())):
                self.assertEqual(repair.main(["apply"]), expected)
                self.assertEqual(prompt.call_count, prompts)
                self.assertEqual(apply.call_count, int(expected == 0))

    def test_cleanup_only_allows_confirmed_rollbacks_to_expire_after_reboot(self):
        s = rollback_snapshot()
        s["deployments"].append({"id": ANOTHER_PREVIOUS, "pinned": False})
        s["args"][ANOTHER_PREVIOUS] = list(s["args"][DEPLOYMENT])
        base = self.grubenv.parent
        self.enterContext(patch.object(repair, "STATE", base / "state"))
        self.enterContext(patch.object(repair, "SYSROOT", base / "sysroot"))
        self.enterContext(patch.object(repair, "metadata", return_value={}))
        tx = repair.create_transaction(s)
        saved = json.loads((repair.STATE / "transaction.json").read_text())
        self.assertEqual(saved["version"], 2)
        self.assertEqual(saved["may_expire"], [PREVIOUS, ANOTHER_PREVIOUS])
        self.assertEqual(saved["pinned"], [PINNED])
        original_fstab = repair.deploy_etc(s["deployments"][0]) / "fstab"
        original_fstab.parent.mkdir(parents=True)
        original_fstab.write_bytes(s["fstab"])
        # With consent recorded, retrying an interrupted preparation requires no new prompt.
        self.emulate_root_lock()
        with (patch.object(repair, "load_transaction", return_value=tx),
              patch.object(repair, "snapshot", return_value=s),
              patch.object(repair, "apply") as apply, patch("builtins.input") as prompt,
              redirect_stdout(StringIO()), redirect_stderr(StringIO())):
            self.assertEqual(repair.main(["apply"]), 0)
            prompt.assert_not_called()
            apply.assert_called_once_with(s, tx, "stage")

        target = DEPLOYMENT[:-1] + "1"
        tx.update(phase="pending", target=target)
        s["deployments"][0]["booted"] = False
        s["deployments"].insert(0, {"id": target, "checksum": "a" * 64, "booted": True})
        s["args"][target] = tx["expected_args"]
        s.update(booted=target, boot_id="next-boot", boot_compression=s["compression"],
                 live_compression=s["compression"])

        def without(*ids):
            view = deepcopy(s)
            view["deployments"] = [d for d in view["deployments"] if d["id"] not in ids]
            for key in ids:
                del view["args"][key]
            return view

        for missing in ((), (PREVIOUS,), (PREVIOUS, ANOTHER_PREVIOUS)):
            with self.subTest(missing=missing), redirect_stdout(StringIO()):
                self.assertEqual(repair.report(without(*missing), tx), "cleanup")

        removed = without(PREVIOUS)
        legacy = {k: v for k, v in tx.items() if k not in ("may_expire", "pinned")}
        legacy["version"] = 1
        before_reboot = deepcopy(removed)
        before_reboot.update(booted=DEPLOYMENT, boot_id=tx["original_boot_id"])
        before_reboot["deployments"][0].update(booted=False, staged=True)
        before_reboot["deployments"][1]["booted"] = True
        unpinned = deepcopy(removed)
        next(d for d in unpinned["deployments"] if d["id"] == PINNED)["pinned"] = False
        changed_args = deepcopy(removed)
        changed_args["args"][ANOTHER_PREVIOUS].append("unrelated-option")
        for name, view, record in (
            ("old record", removed, legacy), ("before reboot", before_reboot, tx),
            ("missing protected pin", without(PINNED), tx),
            ("missing original", without(DEPLOYMENT), tx),
            ("lost pin flag", unpinned, tx), ("surviving rollback changed", changed_args, tx),
        ):
            with self.subTest(name=name), redirect_stdout(StringIO()), self.assertRaises(repair.Unsafe):
                repair.report(view, record)

    def test_no_repair_on_writable_overlay(self):
        s = legacy_snapshot()
        s["root_mount"]["options"] += ",upperdir=/other"
        with redirect_stdout(StringIO()), self.assertRaises(repair.Unsafe):
            repair.report(s, None)

    def test_grub_one_time_selection_is_preserved(self):
        for selection in ("recovery", "", " "):
            with self.subTest(selection=selection):
                data = f"boot_success=1\nsaved_entry=normal\nnext_entry={selection}\n".encode()
                self.grubenv.write_bytes(data)
                if selection:
                    with self.assertRaises(repair.Unsafe):
                        repair.guard_grub_next_entry()
                else:
                    repair.guard_grub_next_entry()
                self.assertEqual(self.grubenv.read_bytes(), data)

    def test_resume_requires_exact_staged_arguments(self):
        s = legacy_snapshot()
        target = DEPLOYMENT[:-1] + "1"
        expected = ["root=" + ROOT_SOURCE, "rw", "rootflags=subvol=root,compress=zstd:3"]
        tx = {"original": DEPLOYMENT, "inventory": [DEPLOYMENT],
              "expected_args": expected, "target": None}
        s["deployments"].insert(0, {"id": target, "staged": True, "checksum": "a" * 64})
        s["args"][target] = ["ostree=/new/boot/locator", *expected]
        self.assertEqual(repair.intended(s, tx), target)
        s["args"][target].append("unexpected")
        with self.assertRaises(repair.Unsafe):
            repair.intended(s, tx)

    def test_legacy_preparation_requires_every_old_pin_and_deployment(self):
        s = legacy_snapshot()
        s["deployments"].append({"id": PREVIOUS, "pinned": True})
        tx = {"version": 1, "phase": "prepared", "original": DEPLOYMENT,
              "inventory": [DEPLOYMENT, PREVIOUS], "target": None}
        self.assertIsNone(repair.intended(s, tx))
        s["deployments"][1]["pinned"] = False
        with self.assertRaises(repair.Unsafe):
            repair.intended(s, tx)
        s["deployments"].pop()
        with self.assertRaises(repair.Unsafe):
            repair.intended(s, tx)

    def test_resume_finds_pending_repair_after_interrupted_record_write(self):
        s = legacy_snapshot()
        target = DEPLOYMENT[:-1] + "1"
        expected = ["root=" + ROOT_SOURCE, "rw", "rootflags=subvol=root,compress=zstd:3"]
        tx = {"original": DEPLOYMENT, "inventory": [DEPLOYMENT],
              "original_args": dict(s["args"]), "fstab_sha256": repair.sha(s["fstab"]),
              "phase": "staging", "target": None, "expected_args": expected}
        s["deployments"].insert(0, {"id": target, "checksum": "a" * 64, "staged": True})
        s["args"][target] = expected
        with tempfile.TemporaryDirectory() as temporary:
            with patch.object(repair, "SYSROOT", Path(temporary)), redirect_stdout(StringIO()):
                original = repair.deploy_etc(s["deployments"][1]) / "fstab"
                original.parent.mkdir(parents=True)
                original.write_bytes(s["fstab"])
                self.assertEqual(repair.report(s, tx), "pending")
                original.write_bytes(ENTRY + HOME_ENTRY + b"# unrelated edit\n")
                with self.assertRaises(repair.Unsafe):
                    repair.report(s, tx)

    def test_replacement_refuses_external_edit(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "fstab"
            edited = ENTRY + b"# keep my manual edit\n"
            path.write_bytes(edited)
            with self.assertRaises(repair.Unsafe):
                repair.atomic_write(path, b"# " + ENTRY, expected=ENTRY)
            self.assertEqual(path.read_bytes(), edited)
            self.assertEqual(list(path.parent.iterdir()), [path])

    def test_healthy_apply_does_not_start_repair(self):
        s = legacy_snapshot()
        s.update(fstab=HOME_ENTRY, root_line=None, compression=None,
                 boot_flags="subvol=root,compress=zstd:3",
                 boot_compression="compress=zstd:3", live_compression="compress=zstd:3")
        with redirect_stdout(StringIO()), patch.object(repair, "create_transaction") as create:
            action = repair.report(s, None)
            self.assertEqual(action, "healthy")
            repair.apply(s, None, action)
            create.assert_not_called()
        # A completed repair from an earlier deployment cannot make a healthy
        # later update depend on its obsolete rollback deployment.
        with redirect_stdout(StringIO()):
            self.assertEqual(repair.report(s, {"phase": "complete"}), "healthy")

    def test_recipe_retries_only_read_permission_failures_with_sudo(self):
        justfile = repo / "files/shared/usr/share/ublue-os/just/60-custom.just"
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            # Run the real recipe with harmless stand-ins at temporary paths.
            capture = root / "helper"
            capture.write_text('#!/bin/sh\necho "helper $1"\nexit "${TEST_STATUS:-0}"\n')
            sudo = root / "sudo"
            sudo.write_text('#!/bin/sh\necho sudo\nTEST_STATUS=0 exec "$@"\n')
            for command in (capture, sudo):
                command.chmod(0o755)
            test_recipe = root / "justfile"
            test_recipe.write_text(justfile.read_text().replace(
                "/usr/libexec/ptinopedila/repair-btrfs-root", str(capture)))
            for arguments, status, expected, code in (
                ([], 0, ["helper check"], 0),
                ([], 3, ["helper check", "sudo", "helper check"], 0),
                (["check"], 1, ["helper check"], 1),
                (["apply"], 0, ["sudo", "helper apply"], 0),
                (["invalid"], 2, ["helper invalid"], 2),
            ):
                with self.subTest(arguments=arguments, status=status):
                    result = subprocess.run(
                        ["just", "--justfile", str(test_recipe), "repair-btrfs-root", *arguments],
                        env={**os.environ, "TEST_STATUS": str(status),
                             "XDG_RUNTIME_DIR": temporary, "PATH": f"{root}:{os.environ['PATH']}"},
                        text=True, capture_output=True)
                    self.assertEqual(result.stdout.splitlines(), expected, result.stderr)
                    self.assertEqual(result.returncode, code, result.stderr)


if __name__ == "__main__":
    unittest.main()
