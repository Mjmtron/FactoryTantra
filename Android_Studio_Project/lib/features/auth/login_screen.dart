import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../state/app_state.dart';
import '../../ui/theme.dart';
import '../../ui/widgets.dart';
import 'server_setup_screen.dart';

class LoginScreen extends StatefulWidget {
  const LoginScreen({super.key});
  @override
  State<LoginScreen> createState() => _LoginScreenState();
}

class _LoginScreenState extends State<LoginScreen> {
  late final TextEditingController _user;
  final _pass = TextEditingController();
  bool _busy = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    _user = TextEditingController(text: context.read<AppState>().settings.lastUsername ?? '');
  }

  Future<void> _login() async {
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      await context.read<AppState>().login(_user.text, _pass.text);
    } catch (e) {
      if (mounted) setState(() => _error = errText(e));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final app = context.watch<AppState>();
    return Scaffold(
      body: SafeArea(
        child: Center(
          child: SingleChildScrollView(
            padding: const EdgeInsets.all(28),
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 420),
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  const Icon(Icons.precision_manufacturing, size: 72, color: Palette.amber),
                  const SizedBox(height: 10),
                  const Text(
                    'FACTORY TANTRA',
                    style: TextStyle(fontSize: 26, fontWeight: FontWeight.w900, letterSpacing: 3),
                  ),
                  const SizedBox(height: 4),
                  Text(app.serverUrl ?? '', style: const TextStyle(color: Palette.muted, fontSize: 12)),
                  const SizedBox(height: 28),
                  Field('Username', _user),
                  Field('Password', _pass, obscure: true),
                  if (_error != null)
                    Padding(
                      padding: const EdgeInsets.only(bottom: 10),
                      child: Text(_error!, style: const TextStyle(color: Palette.red)),
                    ),
                  SizedBox(
                    width: double.infinity,
                    child: FilledButton(
                      onPressed: _busy ? null : _login,
                      child: Text(_busy ? 'SIGNING IN...' : 'SIGN IN'),
                    ),
                  ),
                  TextButton(
                    onPressed: () =>
                        Navigator.of(context).push(MaterialPageRoute(builder: (_) => const ServerSetupScreen())),
                    child: const Text('Change server'),
                  ),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }
}
