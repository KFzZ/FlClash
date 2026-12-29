import 'package:fl_clash/common/common.dart';
import 'package:fl_clash/ui/icons/icons.dart';
import 'package:fl_clash/widgets/widgets.dart';
import 'package:flutter/widgets.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

@immutable
class Contributor {
  final String avatar;
  final String name;

  const Contributor({required this.avatar, required this.name});
}

class AboutView extends ConsumerWidget {
  const AboutView({super.key});

  Widget _buildLinkItem({
    required Widget leading,
    required String title,
    required String url,
    required String label,
  }) {
    return ListItem(
      leading: leading,
      title: Text(title),
      subtitle: Text(label, maxLines: 1, overflow: TextOverflow.ellipsis),
      trailing: const GlyphIcon(AppGlyphs.openExternal),
      onTap: () {
        dialogs.openUrl(url);
      },
    );
  }

  Widget _buildMoreSection(
    BuildContext context,
    Widget Function(Glyph) buildLeading,
  ) {
    final appLocalizations = context.appLocalizations;
    return generateSection(
      items: [
        _buildLinkItem(
          leading: buildLeading(AppGlyphs.code),
          title: appLocalizations.project,
          url: 'https://github.com/$repository',
          label: 'github.com/$repository',
        ),
        _buildLinkItem(
          leading: buildLeading(AppGlyphs.cpu),
          title: appLocalizations.core,
          url: 'https://github.com/concord-net/concord',
          label: 'github.com/concord-net/concord',
        ),
        _buildLinkItem(
          leading: buildLeading(AppGlyphs.layers),
          title: appLocalizations.ui,
          url: 'https://github.com/chen08209/prism_ui',
          label: 'github.com/chen08209/prism_ui',
        ),
        _buildLinkItem(
          leading: buildLeading(AppGlyphs.send),
          title: 'Telegram',
          url: 'https://t.me/KFzZ_FKY',
          label: 't.me/KFzZ_FKY',
        ),
      ],
    );
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final appLocalizations = context.appLocalizations;
    Widget buildLeading(Glyph glyph) {
      return Builder(
        builder: (context) {
          final colorScheme = context.colorScheme;
          return DecoratedBox(
            decoration: ShapeDecoration(
              color: context.raisedSurfaceLevel.colorOf(colorScheme),
              shape: AppShape.md,
            ),
            child: SizedBox.square(
              dimension: 40,
              child: Center(
                child: GlyphIcon(
                  glyph,
                  size: 20,
                  color: colorScheme.onSurfaceVariant,
                ),
              ),
            ),
          );
        },
      );
    }

    return Scaffold(
      title: appLocalizations.about,
      body: ListView(
        padding: context.listInsets.page().copyWith(
          top: context.contentTopPadding,
          bottom: 32 + context.bottomInset,
        ),
        children: [
          Center(
            child: DecoratedBox(
              decoration: ShapeDecoration(
                color: context.raisedSurfaceLevel.colorOf(context.colorScheme),
                shape: AppShape.all(AppCorner.fit(96.0)),
              ),
              child: Padding(
                padding: const EdgeInsets.all(14),
                child: Image.asset('assets/images/icon.png', width: 68, height: 68),
              ),
            ),
          ),
          const SizedBox(height: 16),
          Center(
            child: _Pill(
              label: 'GPL-3.0',
              color: context.raisedSurfaceLevel.colorOf(context.colorScheme),
              foregroundColor: context.colorScheme.onSurfaceVariant,
            ),
          ),
          const SizedBox(height: 16),
          Center(
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 260),
              child: Text(
                '基于FlClash内置节点的代理客户端，简单易用。',
                textAlign: TextAlign.center,
                softWrap: true,
                style: AppTextStyle.subheadline.of(context).copyWith(
                  color: context.colorScheme.onSurfaceVariant,
                  height: 1.5,
                ),
              ),
            ),
          ),
          const SizedBox(height: 12),
          _buildMoreSection(context, buildLeading),
        ],
      ),
    );
  }
}

class _Pill extends StatelessWidget {
  final String label;
  final Color color;
  final Color foregroundColor;

  const _Pill({
    required this.label,
    required this.color,
    required this.foregroundColor,
  });

  @override
  Widget build(BuildContext context) {
    return DecoratedBox(
      decoration: ShapeDecoration(color: color, shape: AppShape.full),
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 4),
        child: Text(
          label,
          style: AppTextStyle.caption1
              .of(context, emphasized: true)
              .copyWith(color: foregroundColor),
        ),
      ),
    );
  }
}
