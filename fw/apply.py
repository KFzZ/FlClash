from pathlib import Path

from patch import check, edit, once, section


def navigation(s):
    for view in ['DashboardView', 'ToolsView', 'UsageView']:
        check(f'const {view}()' in s, 'Check upstream navigation builder: ' + view)
    return section(s, '    final requests = NavigationItem(', '  @override\n  Future<void> editProfile', '''    return [
      NavigationItem(
        glyph: AppGlyphs.dashboard,
        label: PageLabel.dashboard,
        builder: (_) => const DashboardView(),
        modes: [NavigationItemMode.desktop, NavigationItemMode.mobile],
      ),
      NavigationItem(
        glyph: AppGlyphs.tools,
        label: PageLabel.tools,
        builder: (_) => const ToolsView(),
        modes: [NavigationItemMode.desktop, NavigationItemMode.mobile],
      ),
      NavigationItem(
        glyph: AppGlyphs.dataUsage,
        label: PageLabel.usage,
        builder: (_) => const UsageView(),
        modes: [NavigationItemMode.more],
      ),
    ];
  }

''')


def home(s):
    for token in ['child: NavigationBar(', 'NavigationDestination(', 'icon: AnimatedGlyph(']:
        check(token in s, 'Check upstream home navigation: ' + token)
    return section(s, '    final floating = ref.watch(', '    return Surface(', '    const floating = false;\n')


def tools(s):
    s = section(s, '  Widget _getOtherList(', '    return Scaffold(', '''  @override
  Widget build(BuildContext context) {
    final usage = ref.watch(moreToolsSelectorStateProvider).navigationItems;
    final items = [
      generateSection(items: usage.map(_buildNavigationMenuItem)),
      generateSection(
        title: context.appLocalizations.settings,
        items: [const _ThemeItem(), const _GeneralItem()],
      ),
      generateSection(
        title: context.appLocalizations.coreGroup,
        items: [const _NetworkItem(), const _AccessItem()],
      ),
      generateSection(items: [const _InfoItem()]),
    ];
''')
    s = once(s, '      isLoading: ref.watch(loadingProvider(LoadingTag.mitm)),\n', '')
    for start, end in [('Locale', 'Theme'), ('Backup', 'Access'), ('Dns', 'Info')]:
        s = section(s, f'class _{start}Item ', f'class _{end}Item ')
    check('class _DeveloperItem ' in s, 'Tools API changed')
    s = s[:s.index('class _DeveloperItem ')].rstrip() + '\n'
    for path in ['package:fl_clash/l10n/l10n', 'package:fl_clash/views/backup_and_restore',
                 'package:fl_clash/views/hotkey', 'config/dns', 'config/mitm', 'config/tailscale',
                 'developer', 'disclaimer']:
        s = once(s, f"import '{path}.dart';\n", '')
    return s


def dashboard(s):
    for token in ['class DashboardView ', 'class _OnScreen ', 'DashboardDensityScope(', 'LiveStatusButton()']:
        check(token in s, 'Check upstream dashboard: ' + token)
    s = section(s, "import 'edit.dart';", "import 'widgets/widgets.dart';", "import 'layout.dart';\nimport 'style.dart';\n")
    s = section(s, 'const _maxColumnWidth', 'class DashboardView ')
    s = section(s, '  /// The layout being edited:', '  late final ScrollController _controller;')
    s = section(s, '  void _edit(_Layout?', '/// Stops a card', '''  @override
  Widget build(BuildContext context) {
    final scale = math.max(1.0, MediaQuery.textScalerOf(context).scale(1));
    final gap = cardSpacingOf(context, ref.watch(viewModeProvider));
    final installed = ref.watch(currentProfileProvider)?.label == 'FW';
    final ready = ref.watch(initProvider);
    return Scaffold(
      backgroundColor: DashboardColors.of(context).page,
      title: 'FW',
      statusActions: [const LiveStatusButton()],
      body: DashboardDensityScope(
        density: DashboardDensity.mobile,
        scale: scale,
        child: LayoutBuilder(
          builder: (context, constraints) {
            final side = dashboardMobileSideOf(constraints.maxWidth);
            return ListView(
              controller: _controller,
              padding: EdgeInsets.fromLTRB(
                side, context.contentTopPadding, side, 16 + context.bottomInset,
              ),
              children: [
                if (ready && !installed) const Text('FW 配置不可用，请检查节点后重新启动。'),
                IgnorePointer(
                  ignoring: !ready || !installed,
                  child: const _OnScreen(child: StatusCard()),
                ),
                SizedBox(height: gap),
                const _OnScreen(child: VpnCard()),
                SizedBox(height: gap),
                const _OnScreen(child: ServiceStatusCard()),
                SizedBox(height: gap),
                const _OnScreen(child: NetworkSpeedCard()),
              ],
            );
          },
        ),
      ),
    );
  }
}

''')
    return once(s, "import 'package:fl_clash/ui/icons/icons.dart';\n", '')


def about(s):
    s = section(s, '  static const _contributors = [', '  Widget _buildLinkItem(')
    s = section(s, '    final isLoading = ref.watch(', '    return Scaffold(')
    s = once(s, '      isLoading: isLoading,\n', '')
    s = section(s, '          _AboutHero(', 'class _AboutHero ', '''          Center(child: Image.asset('assets/images/icon.png', width: 96, height: 96)),
          const SizedBox(height: 12),
          const Center(child: Text('FW 91')),
          const Center(child: Text('FlClash · Concord · GPL-3.0')),
          _buildMoreSection(context, (glyph) => GlyphIcon(glyph)),
        ],
      ),
    );
  }
}

''')
    s = s[:s.index('class _AboutHero ')]
    for path in ['dart:async', 'package:fl_clash/enum/enum.dart', 'package:fl_clash/providers/providers.dart',
                 'package:fl_clash/state.dart', 'package:fl_clash/views/dashboard/widgets/live_status.dart',
                 'package:fl_clash/views/dashboard/widgets/live_status_builtin.dart']:
        s = once(s, f"import '{path}';\n", '')
    return s.rstrip() + '\n'


def bootstrap(s):
    s = once(s, "import 'package:fl_clash/views/disclaimer.dart';", "import 'package:fl_clash/ui/ui.dart' show BannerLevel;")
    s = section(s, '    unawaited(_container.read(updateActionProvider.notifier).settle());', '    unawaited(\n      autoLaunch?')
    s = section(s, '    if (!await _handlerDisclaimer())', '    await _showCrashRecoveryTip();')
    s = section(s, '    if (!_bootDecision.isDegraded) {\n      unawaited(_container.read(resourcesActionProvider', '    await bootGuard.markRunning();')
    s = once(s, '        await _container.read(setupActionProvider.notifier).initStatus();', '''        try {
          await _prepareFw();
          await _container.read(setupActionProvider.notifier).initStatus();
        } catch (_) {
          dialogs.showBanner('FW 配置或核心初始化失败，请检查节点。', level: BannerLevel.error);
        }''')
    return section(s, '  /// Unattended desktop installs', '\n}\n\nfinal bootstrap', '''  Future<void> _prepareFw() async {
    final profiles = await database.profilesDao.query().get();
    final existing = profiles.where((item) => item.label == 'FW');
    final Profile selected;
    if (existing.isNotEmpty) {
      selected = existing.first;
      if (selected.type != ProfileType.file || selected.url.isNotEmpty) {
        throw StateError('FW profile name already in use');
      }
    } else {
      final asset = await rootBundle.load('assets/data/fw.yaml');
      final profile = Profile.normal(label: 'FW').copyWith(autoUpdate: false);
      selected = await profile.saveFile(
        asset.buffer.asUint8List(asset.offsetInBytes, asset.lengthInBytes),
        validate: (path, _) => _container.read(coreHandlerProvider).validateConfig(path),
      );
      await database.into(database.profiles).insert(selected.toCompanion());
      _container.read(profilesProvider.notifier).reorder(
        await database.profilesDao.query().get(),
      );
    }
    if (!await (await selected.file).exists()) {
      throw StateError('FW profile file missing');
    }
    _container.read(currentProfileIdProvider.notifier).value = selected.id;
  }''')


def application(s):
    s = section(s, '  void _initLink() {', '  Future<void> _handleConnectivityChanged(')
    for line in ['  Timer? _autoUpdateProfilesTaskTimer;', '      _autoUpdateProfilesTask();',
                 '      _initLink();', '    linkManager.destroy();', '    _autoUpdateProfilesTaskTimer?.cancel();']:
        s = once(s, line + '\n', '')
    return s


def main():
    for path, callback in [('views/navigation', navigation), ('pages/home', home), ('views/tools', tools),
                           ('views/dashboard/dashboard', dashboard), ('views/about', about),
                           ('bootstrap', bootstrap), ('application', application)]:
        edit('lib/' + path + '.dart', callback)
    edit('lib/manager/core_manager.dart', lambda s: once(s,
         'ref.listenManual(currentProfileIdProvider, (prev, next) {\n      if (prev == next) return;',
         'ref.listenManual(currentProfileIdProvider, (prev, next) {\n      if (prev == next || !ref.read(initProvider)) return;'))
    edit('lib/providers/actions/setup_apply.dart', lambda s: once(s,
         '    final profile = await _refreshCurrentProfile();', '''    final profile = await _refreshCurrentProfile();
    if (profile == null || profile.label != 'FW' || profile.type != ProfileType.file) {
      throw StateError('FW 配置不可用');
    }'''))
    check('@Default(true) bool trafficStatistics' in Path('lib/models/config.dart').read_text(),
          'Review changed statistics defaults')
    check('@Default(Mode.rule) Mode mode' in Path('lib/models/clash_config.dart').read_text(),
          'Initial routing mode changed')
    check('await api.takeUsage()' in Path('lib/providers/actions/usage.dart').read_text(), 'Review usage API')
    print('FW: applied checked UI and local profile changes; original usage collector retained')


if __name__ == '__main__':
    main()
