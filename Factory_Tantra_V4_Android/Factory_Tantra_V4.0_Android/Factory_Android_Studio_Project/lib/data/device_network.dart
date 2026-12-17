import 'dart:io';

/// Does the phone have ANY active network (Wi-Fi without internet counts - the factory server is on the local network)?
/// Uses only dart:io, so no plugin and no extra Android permission is needed.
class DeviceNetwork {
  Future<bool> hasNetwork() async {
    try {
      final ifaces = await NetworkInterface.list(includeLoopback: false, includeLinkLocal: false);
      return ifaces.any((i) => i.addresses.isNotEmpty);
    } catch (_) {
      return true; // cannot tell -> do not claim "device offline"; the server probe decides
    }
  }
}
