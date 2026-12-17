import 'package:factory_tantra/app.dart';
import 'package:factory_tantra/core/network/token_store.dart';
import 'package:factory_tantra/core/sync/local_store.dart';
import 'package:factory_tantra/data/settings_store.dart';
import 'package:factory_tantra/state/app_state.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:provider/provider.dart';
import 'package:shared_preferences/shared_preferences.dart';

void main() {
  testWidgets('first launch asks for the factory server address', (tester) async {
    SharedPreferences.setMockInitialValues({});
    final settings = await SettingsStore.open();
    final state = AppState(settings: settings, store: MemoryLocalStore(), tokens: MemoryTokenStore());
    await state.init();
    await tester.pumpWidget(ChangeNotifierProvider<AppState>.value(value: state, child: const FactoryTantraApp()));
    await tester.pump();
    expect(find.text('Connect to your factory'), findsOneWidget);
    expect(find.text('TEST & SAVE'), findsOneWidget);
  });
}
