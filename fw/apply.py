"""Apply the actual Dart source changes from fw to the checked out release."""
import os
import subprocess
from pathlib import Path

from patch import check, edit, once, section


def prune_scanner():
    # Only the transient release checkout is trimmed. No changes to upstream Git.
    def picker(s):
        s = section(s, '  Future<String?> pickerConfigQRCode()', '\n}\n\nextension PlatformFileExt')
        for dep in ['package:mobile_scanner/mobile_scanner.dart', 'package:image_picker/image_picker.dart',
                    'app_localizations.dart', 'exception.dart', 'link.dart']:
            s = once(s, f"import '{dep}';\n", '')
        return s

    def add(s):
        s = once(s, "import 'package:fl_clash/pages/scan.dart';\n", '')
        s = section(s, '  Future<void> _toScan(', '  Future<void> _toAdd(')
        return section(s, '          PopupMenuItem(\n            glyph: AppGlyphs.qrCode,',
                       '          PopupMenuItem(\n            glyph: AppGlyphs.importFile,')

    edit('lib/views/profiles/add.dart', add)
    edit('lib/common/picker.dart', picker)
    edit('lib/pages/pages.dart', lambda s: once(s, "export 'scan.dart';\n", ''))
    edit('lib/providers/actions/profiles.dart', lambda s: section(s, '  Future<void> addProfileFormQrCode()',
                                                                 '  Future<void> clearEffect('))
    for p in ('lib/pages/scan.dart', 'lib/pages/scan_overlay.dart', 'test/pages/scan_test.dart'):
        path = Path(p)
        check('package:mobile_scanner/' in path.read_text(), f'Review scanner feature ownership: {path}')
        path.unlink()
    for plugin in ('mobile_scanner', 'image_picker'):
        spec = Path('pubspec.yaml')
        rows = [line for line in spec.read_text().splitlines() if line.startswith('  ' + plugin + ': ')]
        check(len(rows) == 1, f'Review {plugin} dependency')
        edit(spec, lambda s: once(s, rows[0] + '\n', ''))


def stats_epoch():
    edit('lib/common/path.dart', lambda s: once(s, "'usage.sqlite'", "'usage-fw91.sqlite'"))
    source = Path('android/app/src/main/kotlin/com/follow/clash/UsageCollector.kt')
    edit(source, lambda s: once(s, '"usage-spool"', '"usage-fw91-spool"'))
    check(source.read_text().replace('"usage-fw91-spool"', '"usage-spool"') ==
          subprocess.check_output(['git', 'show', 'HEAD:' + str(source)], text=True), 'Usage collector logic changed')
    for name in ['data_extraction_rules.xml', 'backup_rules.xml']:
        path = Path('android/app/src/main/res/xml') / name
        lines = path.read_text().splitlines(keepends=True)
        check(any('usage.sqlite' in line for line in lines), 'Check backup exclusions')
        path.write_text(''.join(line + (line.replace('usage.sqlite', 'usage-fw91.sqlite') if 'usage.sqlite' in line else '') for line in lines))


def main():
    diff = Path(os.environ['RUNNER_TEMP']) / 'fw-dart.diff'
    allowed = ['lib/views/navigation.dart', 'lib/pages/home.dart', 'lib/views/tools.dart',
               'lib/views/dashboard/dashboard.dart', 'lib/views/dashboard/widgets/status_card.dart',
               'lib/views/about.dart', 'lib/bootstrap.dart', 'lib/application.dart',
               'lib/manager/core_manager.dart', 'lib/providers/actions/setup_apply.dart']
    flags = ['--include=' + filename for filename in allowed]
    for extra in (['--check'], []):
        subprocess.run(['git', 'apply', *flags, *extra, str(diff)], check=True)
    changed = subprocess.check_output(['git', 'diff', '--name-only', '--', 'lib'], text=True)
    check(set(changed.splitlines()) == set(allowed), 'Missing FW Dart source changes or incomplete comparison')
    nav = Path('lib/views/navigation.dart').read_text()
    home = Path('lib/pages/home.dart').read_text()
    tools = Path('lib/views/tools.dart').read_text()
    dash = Path('lib/views/dashboard/dashboard.dart').read_text()
    check(nav.count('label: PageLabel.') == 2 and 'PageLabel.dashboard' in nav and 'PageLabel.tools' in nav, 'FW navigation changed')
    check(all(v in home for v in ('NavigationBar(', 'NavigationDestination(', 'icon: AnimatedGlyph(')) and 'NavigationDock(' not in home, 'Prism API changed')
    check(tools.count('ListItem.open(') == 6 and all(v in tools for v in ('UsageView()', 'ThemeView()', 'GeneralView()', 'NetworkListView()', 'AccessView()', 'AboutView()')), 'FW tools changed')
    check(all(v in dash for v in ('StatusCard()', 'VpnCard()', '_FwProbeCard()', 'NetworkSpeedCard()', 'LiveStatusButton()', 'delayTestPageGroup(')), 'FW dashboard changed')
    check('@Default(true) bool trafficStatistics' in Path('lib/models/config.dart').read_text(), 'Review statistics defaults')
    check('@Default(Mode.rule) Mode mode' in Path('lib/models/clash_config.dart').read_text(), 'Review routing mode')
    check('await api.takeUsage()' in Path('lib/providers/actions/usage.dart').read_text(), 'Review usage API')
    prune_scanner()
    stats_epoch()
    print('Checked FW: two Prism destinations, six tools, FW probe, state and local profile')


if __name__ == '__main__':
    main()
