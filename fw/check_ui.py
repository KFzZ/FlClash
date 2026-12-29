from pathlib import Path
from patch import check

def main():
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
    print('Checked FW: two Prism destinations, six tools, FW probe, state and local profile')


if __name__ == '__main__':
    main()
