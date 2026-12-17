import 'package:factory_tantra/app.dart';
import 'package:factory_tantra/core/network/token_store.dart';
import 'package:factory_tantra/core/sync/local_store.dart';
import 'package:factory_tantra/data/settings_store.dart';
import 'package:factory_tantra/state/app_state.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:provider/provider.dart';
import 'package:shared_preferences/shared_preferences.dart';

void main() {
  testWidgets('FactoryTantraApp smoke test', (WidgetTester tester) async {
    SharedPreferences.setMockInitialValues({});
    final settings = await SettingsStore.open();
    final store = MemoryLocalStore();
    final tokens = MemoryTokenStore();
    final state = AppState(settings: settings, store: store, tokens: tokens);

    await tester.pumpWidget(
      ChangeNotifierProvider<AppState>.value(
        value: state,
        child: const FactoryTantraApp(),
      ),
    );

    // Initial state: state.ready is false, displays splash screen 'FACTORY TANTRA'
    expect(find.text('FACTORY TANTRA'), findsOneWidget);

    await state.init();
    await tester.pumpAndSettle();

    // After init with no serverUrl, navigates to ServerSetupScreen ('Connect to your factory')
    expect(find.text('Connect to your factory'), findsOneWidget);
  });
}
