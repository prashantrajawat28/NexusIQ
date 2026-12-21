export const ROLE_RANK = {
  viewer: 1,
  member: 2,
  admin: 3,
  super_admin: 4,
};

export const NAV_ITEMS = [
  { id: 'chat', label: 'Agentic Chat', minRole: 'viewer', section: 'Workspace' },
  { id: 'documents', label: 'Document Library', minRole: 'member', section: 'Workspace' },
  { id: 'sources', label: 'Data Sources & Glossary', minRole: 'member', section: 'Workspace' },
  { id: 'widget', label: 'Widget Studio', minRole: 'admin', section: 'Distribution' },
  { id: 'evaluations', label: 'Reconciliation & Evals', minRole: 'admin', section: 'Observability' },
  { id: 'governance', label: 'Governance & Audit', minRole: 'admin', section: 'Administration' },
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
