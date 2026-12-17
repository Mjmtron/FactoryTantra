/// The four situations the app must tell apart. "The phone has internet" is NOT "the factory server is reachable":
/// the server lives on the factory Wi-Fi / VPN, so these are decided separately.
enum ConnState { connected, reconnecting, deviceOffline, serverUnavailable }

/// Pure decision logic (no Flutter, no I/O) so it can be unit tested.
///  * [deviceHasNetwork] - the phone has at least one active network interface (Wi-Fi / mobile / VPN).
///  * [lastServerOk]     - the most recent health probe of the FACTORY server succeeded.
///  * [failures]         - consecutive failed probes of the factory server.
///  A first failures are treated as RECONNECTING (a Wi-Fi hiccup, a server restart); after [giveUpAfter] it is reported
///  as the server being unavailable.
ConnState resolveConnState({
  required bool deviceHasNetwork,
  required bool lastServerOk,
  required int failures,
  int giveUpAfter = 3,
}) {
  if (!deviceHasNetwork) return ConnState.deviceOffline;
  if (lastServerOk) return ConnState.connected;
  return failures >= giveUpAfter ? ConnState.serverUnavailable : ConnState.reconnecting;
}

String connStateLabel(ConnState s) => switch (s) {
  ConnState.connected => 'CONNECTED',
  ConnState.reconnecting => 'RECONNECTING',
  ConnState.deviceOffline => 'DEVICE OFFLINE',
  ConnState.serverUnavailable => 'FACTORY SERVER UNAVAILABLE',
};

String connStateExplain(ConnState s) => switch (s) {
  ConnState.connected => 'Connected to the factory server.',
  ConnState.reconnecting => 'Trying to reach the factory server again...',
  ConnState.deviceOffline => 'This phone has no network. Turn on Wi-Fi (factory network) or the VPN.',
  ConnState.serverUnavailable =>
    'The phone is online but the factory server does not answer. Check that the factory computer and the server are running.',
};

/// "5 s ago", "3 min ago", "2 h ago", "never".
String sinceText(DateTime? t, DateTime now) {
  if (t == null) return 'never';
  final d = now.difference(t);
  if (d.inSeconds < 5) return 'just now';
  if (d.inSeconds < 60) return '${d.inSeconds} s ago';
  if (d.inMinutes < 60) return '${d.inMinutes} min ago';
  if (d.inHours < 48) return '${d.inHours} h ago';
  return '${d.inDays} days ago';
}
