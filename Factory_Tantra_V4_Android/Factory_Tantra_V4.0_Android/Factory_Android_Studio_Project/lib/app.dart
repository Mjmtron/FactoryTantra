import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import 'features/auth/login_screen.dart';
import 'features/auth/server_setup_screen.dart';
import 'features/home/home_shell.dart';
import 'features/settings/sync_status_screen.dart';
import 'state/app_state.dart';
import 'ui/theme.dart';

class FactoryTantraApp extends StatelessWidget {
  const FactoryTantraApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'Factory Tantra',
      debugShowCheckedModeBanner: false,
      theme: buildTheme(),
      routes: {'/sync': (_) => const SyncStatusScreen()},
      home: const _Gate(),
    );
  }
}

/// Decides which top-level screen to show: setup -> login -> app.
class _Gate extends StatelessWidget {
  const _Gate();

  @override
  Widget build(BuildContext context) {
    final s = context.watch<AppState>();
    if (!s.ready) return const _Splash();
    if (s.serverUrl == null) return const ServerSetupScreen(firstRun: true);
    if (s.user == null) return const LoginScreen();
    return const HomeShell();
  }
}

class _Splash extends StatelessWidget {
  const _Splash();
  @override
  Widget build(BuildContext context) => const Scaffold(
    body: Center(
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(Icons.precision_manufacturing, size: 64, color: Palette.amber),
          SizedBox(height: 14),
          Text('FACTORY TANTRA', style: TextStyle(fontSize: 22, fontWeight: FontWeight.w900, letterSpacing: 3)),
          SizedBox(height: 24),
          CircularProgressIndicator(),
        ],
      ),
    ),
  );
}
