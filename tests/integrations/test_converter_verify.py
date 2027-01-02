import contextlib
import io
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from examples.converters import verify


class ConverterVerifyTests(unittest.TestCase):
    def test_real_converters_generate_both_cases(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for program in verify.PROGRAMS:
                with self.subTest(program=program):
                    sample = verify.generate_config(program, "sample", verify.SAMPLE, root)
                    empty = verify.generate_config(program, "empty", (), root)
                    self.assertIn("192.0.2.10", sample.read_text(encoding="utf-8"))
                    self.assertNotIn("192.0.2.10", empty.read_text(encoding="utf-8"))
                    if program == "nginx":
                        self.assertTrue(sample.read_text(encoding="utf-8").startswith("events {}\n"))
                        self.assertIn("stream {", empty.read_text(encoding="utf-8"))
                    self.assertNotEqual(sample, empty)

    def test_commands_pin_images_and_only_mount_read_only_config(self):
        config = Path(__file__).resolve()
        for program, spec in verify.PROGRAMS.items():
            with self.subTest(program=program):
                args = verify.docker_command("docker", program, config, "test-check")
                self.assertEqual(args[:2], ["docker", "run"])
                self.assertIn("--rm", args)
                self.assertEqual(args[args.index("--network") + 1], "none")
                self.assertEqual(args[args.index("--name") + 1], "test-check")
                self.assertEqual(args[args.index("--entrypoint") + 1], spec.entrypoint)
                self.assertEqual(args[args.index("--volume") + 1], f"{config}:{spec.target}:ro")
                self.assertEqual(args[args.index(spec.image) + 1:], list(spec.arguments))
                self.assertRegex(spec.image, r":\d+\.\d+")
                self.assertNotIn("latest", spec.image)
                for option in ("--privileged", "-p", "--publish", "--cap-add"):
                    self.assertNotIn(option, args)

    def test_docker_missing_is_a_skip_not_a_pass(self):
        with patch.object(verify.shutil, "which", return_value=None), \
                patch.object(verify.subprocess, "run") as run, \
                contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(verify.main(), 0)
        run.assert_not_called()
        self.assertEqual(out.getvalue().splitlines(), [
            f"{name}: skipped (Docker not found)" for name in verify.PROGRAMS
        ])

    def test_unavailable_daemon_is_reported(self):
        with patch.object(verify.shutil, "which", return_value="docker"), \
                patch.object(verify.subprocess, "run", return_value=subprocess.CompletedProcess(
                    [], 1, "", "Cannot connect to daemon"
                )), contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(verify.main(), 0)
        self.assertEqual(out.getvalue().count("skipped"), 3)
        self.assertIn("Cannot connect to daemon", out.getvalue())

    def test_a_rejection_sets_exit_status_and_all_six_checks_run(self):
        results = [(True, ""), (False, "bad\nconfig")] + [(True, "")] * 4
        with patch.object(verify.shutil, "which", return_value="docker"), \
                patch.object(verify, "docker_available", return_value=None), \
                patch.object(verify, "run_check", side_effect=results) as check, \
                contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(verify.main(), 1)
        self.assertEqual(check.call_count, 6)
        self.assertEqual(len(out.getvalue().splitlines()), 3)
        self.assertIn("nginx: rejected", out.getvalue())
        self.assertIn("empty: bad config", out.getvalue())
        self.assertIn("squid: accepted (sample, empty)", out.getvalue())

    def test_all_checks_pass(self):
        with patch.object(verify.shutil, "which", return_value="docker"), \
                patch.object(verify, "docker_available", return_value=None), \
                patch.object(verify, "run_check", return_value=(True, "")) as check, \
                contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(verify.main(), 0)
        self.assertEqual(check.call_count, 6)
        self.assertEqual(out.getvalue().count("accepted (sample, empty)"), 3)

    def test_timeout_cleans_up_only_the_named_container(self):
        with patch.object(verify.uuid, "uuid4") as unique, \
                patch.object(verify.subprocess, "run") as run:
            unique.return_value.hex = "fixture"
            run.side_effect = [subprocess.TimeoutExpired(["docker"], 5),
                               subprocess.CompletedProcess([], 0, "", "")]
            accepted, message = verify.run_check("docker", "nginx", Path(__file__))
        self.assertFalse(accepted)
        self.assertIn("timed out", message)
        self.assertEqual(run.call_args_list[-1].args[0],
                         ["docker", "rm", "-f", "proxy-workbench-check-fixture"])

    def test_squid_fatal_diagnostic_is_a_rejection_even_with_zero_exit(self):
        with patch.object(verify.subprocess, "run", return_value=subprocess.CompletedProcess(
            [], 0, "", "FATAL: MIME Config Table not found"
        )):
            accepted, message = verify.run_check("docker", "squid", Path(__file__))
        self.assertFalse(accepted)
        self.assertIn("FATAL:", message)

    def test_docker_run_nonzero_is_a_rejection(self):
        with patch.object(verify.subprocess, "run", return_value=subprocess.CompletedProcess(
            [], 125, "", "Unable to pull the requested image"
        )):
            accepted, message = verify.run_check("docker", "nginx", Path(__file__))
        self.assertFalse(accepted)
        self.assertIn("Unable to pull", message)


if __name__ == "__main__":
    unittest.main()
