export const ROLE_RANK = {
  viewer: 1,
  member: 2,
  admin: 3,
  super_admin: 4,
};

export const ROLE_LABELS = {
  viewer: 'Viewer',
  member: 'Team Member',
  admin: 'Admin',
  super_admin: 'Workspace Owner',
};

export const NAV_ITEMS = [
  { id: 'chat', label: 'Ask AI', minRole: 'viewer', section: 'Main' },
  { id: 'documents', label: 'Documents', minRole: 'member', section: 'Main' },
  { id: 'sources', label: 'Spreadsheets & Data', minRole: 'member', section: 'Main' },
  { id: 'widget', label: 'Website Chat Widget', minRole: 'admin', section: 'Share' },
  { id: 'evaluations', label: 'Accuracy Checks', minRole: 'admin', section: 'Admin' },
  { id: 'governance', label: 'Team & Security', minRole: 'admin', section: 'Admin' },
];

export function hasRole(user, minRole) {
  if (!user || !user.role) return false;
  return (ROLE_RANK[user.role] || 0) >= (ROLE_RANK[minRole] || 99);
}

export function getVisibleNavItems(user) {
  return NAV_ITEMS.filter((item) => hasRole(user, item.minRole));
}

export function canAccessScreen(user, screenId) {
  const item = NAV_ITEMS.find((n) => n.id === screenId);
  if (!item) return false;
  return hasRole(user, item.minRole);
}
