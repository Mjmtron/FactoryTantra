import 'package:factory_tantra/core/util/connection_state.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  test('device without a network is DEVICE OFFLINE whatever the server probe says', () {
    expect(resolveConnState(deviceHasNetwork: false, lastServerOk: true, failures: 0), ConnState.deviceOffline);
    expect(resolveConnState(deviceHasNetwork: false, lastServerOk: false, failures: 9), ConnState.deviceOffline);
  });
  test('network present + server answers = CONNECTED', () {
    expect(resolveConnState(deviceHasNetwork: true, lastServerOk: true, failures: 0), ConnState.connected);
  });
  test('a few failed probes are RECONNECTING, then SERVER UNAVAILABLE (internet is not the server)', () {
    expect(resolveConnState(deviceHasNetwork: true, lastServerOk: false, failures: 1), ConnState.reconnecting);
    expect(resolveConnState(deviceHasNetwork: true, lastServerOk: false, failures: 2), ConnState.reconnecting);
    expect(resolveConnState(deviceHasNetwork: true, lastServerOk: false, failures: 3), ConnState.serverUnavailable);
  });
  test('labels and last-success text', () {
    expect(connStateLabel(ConnState.serverUnavailable), 'FACTORY SERVER UNAVAILABLE');
    final now = DateTime(2026, 1, 1, 12);
    expect(sinceText(null, now), 'never');
    expect(sinceText(now.subtract(const Duration(seconds: 2)), now), 'just now');
    expect(sinceText(now.subtract(const Duration(seconds: 42)), now), '42 s ago');
    expect(sinceText(now.subtract(const Duration(minutes: 7)), now), '7 min ago');
    expect(sinceText(now.subtract(const Duration(hours: 5)), now), '5 h ago');
    expect(sinceText(now.subtract(const Duration(days: 4)), now), '4 days ago');
  });
}
