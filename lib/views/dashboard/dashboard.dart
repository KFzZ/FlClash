import 'dart:math' as math;

import 'package:fl_clash/common/common.dart';
import 'package:fl_clash/enum/enum.dart';
import 'package:fl_clash/providers/providers.dart';
import 'package:fl_clash/ui/icons/icons.dart';
import 'package:fl_clash/widgets/widgets.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter/rendering.dart';
import 'package:flutter/scheduler.dart';
import 'package:flutter/widgets.dart';

import 'layout.dart';
import 'style.dart';
import 'widgets/card.dart';
import 'widgets/outbound_mode.dart' show OutboundModeCard;
import 'widgets/widgets.dart';

class DashboardView extends ConsumerStatefulWidget {
  const DashboardView({super.key, this.platform});

  /// The host's platform when null.
  final SupportPlatform? platform;

  @override
  ConsumerState<DashboardView> createState() => _DashboardViewState();
}

class _DashboardViewState extends ConsumerState<DashboardView> {
  late final ScrollController _controller;

  @override
  void initState() {
    super.initState();
    _controller = sheetScrollController(context);
  }

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final scale = math.max(1.0, MediaQuery.textScalerOf(context).scale(1));
    final gap = cardSpacingOf(context, ref.watch(viewModeProvider));
    final installed = ref.watch(currentProfileProvider)?.label == 'FW';
    final ready = ref.watch(initProvider);
    final running = ref.watch(isStartProvider);
    final error = ref.watch(coreStopReasonProvider);
    final zh = Localizations.localeOf(context).languageCode == 'zh';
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
                if (ready && (!installed || error != null)) ...[
                  DashboardCard(
                    child: Text(
                      error ?? (zh ? 'FW 配置不可用，请检查节点。' : 'FW profile unavailable.'),
                      style: DashboardText.label(context, color: context.colorScheme.error),
                    ),
                  ),
                  SizedBox(height: gap),
                ],
                IgnorePointer(
                  ignoring: !running && (!ready || !installed),
                  child: const _OnScreen(child: StatusCard()),
                ),
                SizedBox(height: gap),
                const _OnScreen(child: VpnCard()),
                SizedBox(height: gap),
                const _OnScreen(child: OutboundModeCard()),
                SizedBox(height: gap),
                const _OnScreen(child: _FwProbeCard()),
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

class _FwProbeCard extends ConsumerWidget {
  const _FwProbeCard();

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    const route = 'FwRoute';
    final l = context.appLocalizations;
    final zh = Localizations.localeOf(context).languageCode == 'zh';
    final title = zh ? '代理探测' : 'Proxy probe';
    final group = ref.watch(groupsProvider).where((g) => g.name == route).firstOrNull;
    final connected = ref.watch(coreStatusProvider) == CoreStatus.connected;
    final available = connected && group != null && group.all.isNotEmpty;
    final pending = available && ref.watch(
      delayTestPhaseProvider(proxyName: route, testUrl: group?.testUrl),
    ) != null;
    final delay = available
        ? ref.watch(delayProvider(proxyName: route, testUrl: group?.testUrl))
        : null;
    final failed = delay != null && delay < 0;
    final label = !available
        ? (zh ? '暂不可用' : 'Unavailable')
        : pending
        ? l.loading
        : failed
        ? l.timeout
        : delay == null
        ? l.delayTest
        : '$delay ms';
    Future<void> check() async {
      try {
        await ref.read(proxiesActionProvider.notifier).delayTestPageGroup(
          route,
          matchSearch: false,
        );
      } catch (_) {
        if (context.mounted) {
          dialogs.showBanner(zh ? '代理探测失败，请重试。' : 'Proxy probe failed.', level: BannerLevel.error);
        }
      }
    }
    return DashboardCard(
      semanticLabel: '$title · $label',
      onTap: available && !pending ? check : null,
      child: DashboardCardHeader(
        glyph: AppGlyphs.radar,
        title: title,
        trailing: [
          DashboardChip(
            label: label,
            tone: pending || delay == null
                ? DashboardChipTone.idle
                : failed ? DashboardChipTone.error : DashboardChipTone.ok,
          ),
        ],
      ),
    );
  }
}

/// Stops a card's tickers, polls and provider updates out of view, where an
/// update still costs Impeller a frame of the whole screen.
class _OnScreen extends StatefulWidget {
  const _OnScreen({required this.child});

  final Widget child;

  @override
  State<_OnScreen> createState() => _OnScreenState();
}

class _OnScreenState extends State<_OnScreen> {
  ScrollPosition? _position;
  var _shown = true;
  var _checkPending = false;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    final position = Scrollable.maybeOf(context)?.position;
    if (position != _position) {
      _position?.removeListener(_checkAfterLayout);
      _position = position?..addListener(_checkAfterLayout);
    }
  }

  @override
  void dispose() {
    _position?.removeListener(_checkAfterLayout);
    super.dispose();
  }

  // Only layout places the card, and a card above can move it unscrolled.
  void _checkAfterLayout() {
    if (_checkPending) {
      return;
    }
    _checkPending = true;
    SchedulerBinding.instance.addPostFrameCallback((_) {
      _checkPending = false;
      _check();
    });
  }

  void _check() {
    final box = mounted ? context.findRenderObject() : null;
    if (box is! RenderBox || !box.hasSize || !box.attached) {
      return;
    }
    final RenderObject? viewport = RenderAbstractViewport.maybeOf(box);
    if (viewport is! RenderBox) {
      return;
    }
    final rect = MatrixUtils.transformRect(
      box.getTransformTo(viewport),
      Offset.zero & box.size,
    );
    final shown = rect.overlaps(Offset.zero & viewport.size);
    if (shown != _shown) {
      setState(() => _shown = shown);
    }
  }

  @override
  Widget build(BuildContext context) {
    _checkAfterLayout();
    return TickerMode(enabled: _shown, child: widget.child);
  }
}
