/// V4.0 role handling, kept free of Flutter so it can be unit-tested.
///
/// Workspaces come from PERMISSIONS, never from role names (roles are data the owner can edit).

/// Technical permissions of the Developer role (mirrors the server's DEV_PERMISSIONS).
const List<String> devPermissions = [
  'dev.health',
  'dev.errors',
  'dev.api',
  'dev.database',
  'dev.network',
  'dev.maintenance',
  'dev.service',
];

bool hasAnyDev(bool Function(String) can) => devPermissions.any(can);

/// A developer account: has technical permissions and none of the business ones that decide the normal home screens.
/// Such a user gets the Developer Console as Home and no production/XP screens (developers have no tasks, no XP).
bool isDeveloperOnly(bool Function(String) can) =>
    hasAnyDev(can) &&
    !can('dashboard.owner') &&
    !can('tasks.assign') &&
    !can('production.update_own') &&
    !can('orders.read');

/// Which Help guide a bottom-navigation tab opens (contextual help). Guide ids are the shared Help Centre ids.
String contextHelpFor(String tabLabel, {required bool owner, required bool developerOnly}) {
  if (developerOnly && tabLabel == 'Home') return 'developer-console';
  switch (tabLabel) {
    case 'Home':
      return owner ? 'owner-dashboard' : 'employee-my-work';
    case 'Work':
    case 'Available':
    case 'Update':
      return 'employee-my-work';
    case 'Tasks':
      return 'admin-workflow';
    case 'Board':
    case 'Orders':
      return 'admin-orders';
    case 'Stock':
      return 'admin-inventory';
    case 'Team':
      return 'admin-employees';
    case 'Alerts':
      return 'owner-notifications';
    default:
      return '';
  }
}

/// Words the developer must type before a dangerous operation (the server requires the same words).
const String confirmBackupWord = 'BACKUP';
const String confirmRestartWord = 'RESTART';

/// A dangerous operation may only be sent when the typed word matches exactly and the reason is meaningful.
bool canConfirmDangerous({required String typed, required String word, required String reason}) =>
    typed == word && reason.trim().length >= 5;
