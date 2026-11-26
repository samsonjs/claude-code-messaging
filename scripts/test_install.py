"""Check local installation without modifying the person's real configuration."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import tomllib
import unittest

SCRIPT = Path(__file__).with_name('install.py')


class InstallTests(unittest.TestCase):
    def test_desktop_wraps_bridge_without_forwarding_back_into_desktop(self):
        from unittest.mock import patch
        import install
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            codex = base / 'codex'
            codex.mkdir()
            data = base / 'data'
            data.mkdir()
            bridge = [sys.executable, str(SCRIPT.with_name('claude_peer.py')), 'notify']
            desktop = ['/app/SkyComputerUseClient', 'turn-ended']
            wrapped = [*desktop, '--previous-notify', json.dumps(bridge)]
            config = codex / 'config.toml'
            config.write_text('notify = ' + json.dumps(wrapped))
            forward = data / 'notify-forward.json'
            forward.write_text(json.dumps(desktop))
            with patch.object(install.peer, 'OUTPUT', data), patch.object(install.subprocess, 'run'):
                for _ in range(2):
                    install.install(codex, base / 'claude')
                    self.assertEqual(tomllib.loads(config.read_text())['notify'], wrapped)
                    self.assertEqual(json.loads(forward.read_text()), [])

    def test_repair_preserves_terminal_notifier_and_refreshes_nested_python(self):
        import install
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as directory:
            data = Path(directory)
            config = data / 'config.toml'
            bridge = ['/previous/python', str(SCRIPT.with_name('claude_peer.py')), 'notify']
            desktop = ['/app/SkyComputerUseClient', 'turn-ended']
            forwarded = data / 'notify-forward.json'
            foreign = ['/bin/other-notifier', 'with space']
            with patch.object(install.peer, 'OUTPUT', data):
                for old, saved, expected in [
                    (desktop + ['--previous-notify', json.dumps(bridge)], foreign, foreign),
                    (bridge, desktop + ['--previous-notify', json.dumps(bridge)], []),
                    (desktop + ['--previous-notify', json.dumps(foreign)], [], foreign),
                ]:
                    source = 'notify = ' + json.dumps(old)
                    config.write_text(source)
                    forwarded.write_text(json.dumps(saved))
                    install.install_notifier(config, source, old)
                    wrapper = tomllib.loads(config.read_text())['notify']
                    self.assertEqual(wrapper[:3], desktop + ['--previous-notify'])
                    self.assertEqual(json.loads(wrapper[3]), [sys.executable, *bridge[1:]])
                    self.assertEqual(json.loads(forwarded.read_text()), expected)

    def test_install_preserves_notifier_and_existing_hooks_and_is_repeatable(self):
        with tempfile.TemporaryDirectory(dir=Path.home() / '.claude-scratchpad') as directory:
            base = Path(directory)
            codex = base / 'codex-home'
            codex.mkdir()
            original = '["/opt/powder-notifier", "turn-ended"]'
            (codex / 'config.toml').write_text(f'notify = {original}\nmodel = "existing-model"\n')
            hook = {'type': 'command', 'command': '/opt/existing-hook'}
            (codex / 'hooks.json').write_text(json.dumps({'hooks': {'Stop': [{'hooks': [hook]}]}}))
            executable = base / 'codex'
            executable.write_text(f'#!{sys.executable}\nimport sys\nassert sys.argv[1:3] == ["mcp", "add"]\n')
            executable.chmod(0o700)
            env = {**os.environ, 'PATH': str(base) + os.pathsep + os.environ['PATH'],
                   'CLAUDE_PEER_DATA_DIR': str(base / 'data')}
            command = [sys.executable, str(SCRIPT), '--codex-home', str(codex),
                       '--claude-home', str(base / 'claude')]
            for _ in range(2):
                result = subprocess.run(command, env=env, capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                if _ == 0:
                    source = (codex / 'config.toml').read_text()
                    command_line = source.splitlines()[0]
                    previous = tomllib.loads(source)['notify']
                    previous[0] = '/opt/previous-python'
                    (codex / 'config.toml').write_text(source.replace(
                        command_line, 'notify = ' + json.dumps(previous), 1))
                    hooks_path = codex / 'hooks.json'
                    installed_hooks = json.loads(hooks_path.read_text())
                    for event, groups in installed_hooks['hooks'].items():
                        if event != 'Stop':
                            for group in groups:
                                for handler in group['hooks']:
                                    parts = handler['command'].split(' ', 1)
                                    handler['command'] = '/opt/previous-python ' + parts[1]
                    hooks_path.write_text(json.dumps(installed_hooks))
            config = tomllib.loads((codex / 'config.toml').read_text())
            self.assertEqual(config['model'], 'existing-model')
            self.assertIn('notify', config['notify'])
            self.assertEqual(json.loads((base / 'data' / 'notify-forward.json').read_text()),
                             json.loads(original))
            hooks = json.loads((codex / 'hooks.json').read_text())['hooks']
            self.assertEqual(hooks['Stop'], [{'hooks': [hook]}])
            self.assertEqual(len(hooks['UserPromptSubmit']), 1)
            self.assertTrue((base / 'claude' / 'skills' / 'codex-chat-messaging' / 'SKILL.md').is_file())


if __name__ == '__main__':
    unittest.main()
