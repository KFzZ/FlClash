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
      title: appLocalizations.more,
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
          url: 'https://t.me/FlClash',
          label: 't.me/FlClash',
        ),
      ],
    );
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final appLocalizations = context.appLocalizations;
    return Scaffold(
      title: appLocalizations.about,
      body: ListView(
        padding: context.listInsets.page().copyWith(
          top: context.contentTopPadding,
          bottom: 32 + context.bottomInset,
        ),
        children: [
          Center(child: Image.asset('assets/images/icon.png', width: 96, height: 96)),
          const SizedBox(height: 12),
          const Center(child: Text('FW 91')),
          const Center(child: Text('FlClash · Concord · GPL-3.0')),
          _buildMoreSection(context, (glyph) => GlyphIcon(glyph)),
        ],
      ),
    );
  }
}
