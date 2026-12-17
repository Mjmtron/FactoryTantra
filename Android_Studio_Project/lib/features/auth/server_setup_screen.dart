import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../state/app_state.dart';
import '../../ui/widgets.dart';

/// Where is the factory server? Entered by the user (never hard-coded), e.g. http://192.168.1.50:8000
/// or the WireGuard address https://10.8.0.1:8443.
class ServerSetupScreen extends StatefulWidget {
  const ServerSetupScreen({super.key, this.firstRun = false});
  final bool firstRun;
  @override
  State<ServerSetupScreen> createState() => _ServerSetupScreenState();
}

class _ServerSetupScreenState extends State<ServerSetupScreen> {
  late final TextEditingController _url;
  bool _busy = false;
  String? _msg;

  @override
  void initState() {
    super.initState();
    _url = TextEditingController(text: context.read<AppState>().serverUrl ?? '');
  }

  Future<void> _test() async {
    setState(() {
      _busy = true;
      _msg = null;
    });
    final app = context.read<AppState>();
    final ok = await app.setServerUrl(_url.text);
    if (!mounted) return;
    setState(() {
      _busy = false;
      _msg = ok ? null : 'Could not reach a Factory Tantra server at that address.';
    });
    if (ok && !widget.firstRun) Navigator.of(context).pop();
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: widget.firstRun ? null : AppBar(title: const Text('Server')),
    body: SafeArea(
      child: ListView(
        padding: const EdgeInsets.all(24),
        children: [
          const SizedBox(height: 24),
          const Icon(Icons.dns_outlined, size: 56),
          const SizedBox(height: 16),
          Text('Connect to your factory', style: Theme.of(context).textTheme.headlineSmall),
          const SizedBox(height: 8),
          const Text(
            'Enter the address of the factory computer. Ask the owner or administrator if you do not know it.',
          ),
          const SizedBox(height: 20),
          Field('Server address (e.g. 192.168.1.50:8000)', _url, keyboard: TextInputType.url),
          if (_msg != null)
            Padding(
              padding: const EdgeInsets.only(bottom: 10),
              child: Text(_msg!, style: const TextStyle(color: Colors.redAccent)),
            ),
          FilledButton(onPressed: _busy ? null : _test, child: Text(_busy ? 'TESTING...' : 'TEST & SAVE')),
          const SizedBox(height: 14),
          const Text(
            'Tip: on the factory Wi-Fi use the computer\'s local IP. Away from the factory, connect to the factory VPN first '
            'and use the VPN address.',
            style: TextStyle(fontSize: 12, color: Colors.white54),
          ),
        ],
      ),
    ),
  );
}
