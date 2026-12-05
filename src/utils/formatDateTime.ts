// The real server sends exact times like "2026-12-05T08:31:00+00:00". Show them as "5 Dec, 2:01 PM".
// Demo data already has friendly text such as "Just now" or "Today at 5:00 PM", which is returned as it is.
export function formatDateTime(value?: string | null): string {
  if (!value) return '';
  if (!/^\d{4}-\d{2}-\d{2}T/.test(value)) return value;
  const date = new Date(value);
  if (isNaN(date.getTime())) return value;
  return date.toLocaleString('en-IN', { day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit' });
}

// For notifications: exact server times become "Just now", "5 min ago", "2 h ago", or "5 Dec" for older ones.
// Demo data already has friendly text such as "15 mins ago", which is returned as it is.
export function formatTimeAgo(value?: string | null): string {
  if (!value) return '';
  if (!/^\d{4}-\d{2}-\d{2}T/.test(value)) return value;
  const date = new Date(value);
  if (isNaN(date.getTime())) return value;
  const minutes = Math.floor((Date.now() - date.getTime()) / 60000);
  if (minutes < 1) return 'Just now';
  if (minutes < 60) return `${minutes} min ago`;
  if (minutes < 60 * 24) return `${Math.floor(minutes / 60)} h ago`;
  return date.toLocaleDateString('en-IN', { day: 'numeric', month: 'short' });
}
