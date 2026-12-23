"""Static Bash completion for the local launcher and the owned echo sampler."""
from contextlib import redirect_stdout
import io
import shutil
import unittest

from proxy_workbench import __main__ as entry
from tests.cli import test_completion


@unittest.skipUnless(shutil.which('bash'), 'Bash unavailable')
class NewToolCompletion(unittest.TestCase):
    setUp = test_completion.CompletionTests.setUp
    shell = test_completion.CompletionTests.shell

    def test_registered_bash_function_offers_only_public_choices(self):
        script = io.StringIO()
        with redirect_stdout(script):
            self.assertEqual(entry.main(['completion', 'bash']), 0)
        commands = r"""
complete -p proxy-workbench >/dev/null || exit 1
show() {
    COMP_WORDS=(proxy-workbench "$@")
    COMP_CWORD=$#
    _proxy_workbench_complete
    printf '%s\n' "${COMPREPLY[*]}"
}
show launch-l
show launch-local --po
show launch-local --port 8080 --cho
show launch-local --port 8080 --bro
show launch-local --port 8080 --browser ''
show launch-local --port 8080 --browser ch
show launch-local --port 8080 -- --bro
show exit-sa
show exit-sample --port 8080 --ech
show exit-sample --echo-url ''
show exit-sample --echo-url https://echo.invalid/ --con
show exit-sample --confirm-owner ''
show exit-sample --confirm-owner echo.invalid --sam
show proxybroker serve --max-tries ''
show vpn-policy linux-guard --confirm-home-r
"""
        lines = self.shell([shutil.which('bash'), '--noprofile', '--norc'], script.getvalue() + commands)
        self.assertEqual(lines, [
            'launch-local', '--port', '--choose-browser', '--browser', 'chrome chromium edge',
            'chrome chromium', '', 'exit-sample', '--echo-url', '', '--confirm-owner', '', '--samples', '1 2 3', '--confirm-home-resume',
        ])
