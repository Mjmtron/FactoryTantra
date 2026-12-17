import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import 'app.dart';
import 'data/secure_token_store.dart';
import 'data/settings_store.dart';
import 'data/sqlite_store.dart';
import 'state/app_state.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  final settings = await SettingsStore.open();
  final store = await SqliteLocalStore.open();
  final state = AppState(settings: settings, store: store, tokens: SecureTokenStore());
  runApp(ChangeNotifierProvider<AppState>.value(value: state, child: const FactoryTantraApp()));
  state.init();
}
