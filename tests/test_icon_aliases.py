"""Exercise shell icon resolution without touching the desktop session."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


class IconAliases(unittest.TestCase):
    def setUp(self):
        # Delay import so test discovery can finish setting up HOME.
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'engine'))
        self.addCleanup(sys.path.pop, 0)
        import omaicon
        self.engine = omaicon
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.themes = {}
        for name, parents in [('child', ['parent']), ('parent', []), ('hicolor', [])]:
            self.themes[name] = dict(roots=[str(self.root / name)],
                                     dirs=['apps'], inherits=parents)
        self.icon('hicolor', 'application-x-executable')
        self.fallback = self.icon('hicolor', 'folio')

    def icon(self, theme, name):
        path = self.root / theme / 'apps' / (name + '.svg')
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch()
        return str(path)

    def resolve(self):
        order = self.engine.lookup_order(self.themes, 'child')
        with patch('glob.glob', return_value=['/pixmaps/omarchy-terminal.svg']):
            return self.engine.resolve_all(self.themes, order)

    def test_alias_precedence(self):
        parent = self.icon('parent', 'system-file-manager')
        self.assertEqual(self.resolve()['folio'], parent)
        child = self.icon('child', 'system-file-manager')
        self.assertEqual(self.resolve()['folio'], child)
        exact = self.icon('parent', 'folio')
        self.assertEqual(self.resolve()['folio'], exact)
        own = self.icon('child', 'folio')
        self.assertEqual(self.resolve()['folio'], own)

    def test_fallbacks_do_not_supply_aliases(self):
        self.icon('hicolor', 'system-file-manager')
        self.icon('hicolor', 'utilities-terminal')
        icons = self.resolve()
        self.assertEqual(icons['folio'], self.fallback)
        self.assertEqual(icons['omarchy-terminal'], '/pixmaps/omarchy-terminal.svg')
        terminal = self.icon('child', 'utilities-terminal')
        self.assertEqual(self.resolve()['omarchy-terminal'], terminal)

    def test_switch_rebuilds_shell_icons(self):
        alias = self.icon('child', 'system-file-manager')
        shell = self.root / 'shell'
        with patch.multiple(self.engine, SHELL_ICONS=str(shell),
                            installed_themes=lambda: self.themes,
                            launcher_icons=dict, launcher_names=set, shell_svgs=set):
            for theme, expected in [('child', alias), ('parent', self.fallback), ('child', alias)]:
                self.engine.publish(theme)
                folder, = shell.glob('omaicon-shell-*')
                self.assertTrue((folder / 'apps/folio.svg').samefile(expected))
