import { AISearchResult, Listing, User } from '../types';

const API_BASE_URL = import.meta.env.PROD ? '' : (import.meta.env.VITE_API_BASE_URL || '').replace(/\/$/, '');
const DEMO_MODE = import.meta.env.DEV && import.meta.env.VITE_DEMO_MODE === 'true';

function apiUrl(path: string): string {
  return `${API_BASE_URL}${path}`;
}

function authHeaders(): HeadersInit {
  const token = localStorage.getItem('campus_mart_token');
  return token ? { Authorization: "Bearer " + token } : {};
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  let response: Response;
  try {
    response = await fetch(apiUrl(path), {
    signal: AbortSignal.timeout(45000),
    ...init,
    headers: {
      'Content-Type': 'application/json',
      ...authHeaders(),
      ...(init.headers || {})
    }
    });
  } catch (error) {
    throw new Error(error instanceof DOMException && error.name === 'TimeoutError'
      ? 'Server response timed out. Check the backend and database.'
      : 'Cannot reach UniOLX API. Check that the backend is running.');
  }
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    const detail = body?.detail;
    const message = typeof detail === 'string' ? detail : detail?.message || `Backend request failed (${response.status})`;
    const error = new Error(message) as Error & { status?: number; code?: string };
    error.status = response.status;
    error.code = detail && typeof detail === 'object' ? detail.code : undefined;
    throw error;
  }
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}

export function isBackendConfigured(): boolean {
  return !DEMO_MODE;
}

function normalizeUser(user: Partial<User> & { id: string; email: string }): User {
  return {
    id: user.id,
    name: user.name || user.email.split('@')[0],
    email: user.email,
    collegeId: user.collegeId || '',
    collegeName: user.collegeName || user.collegeId || '',
    collegeShortName: user.collegeShortName || user.collegeId || '',
    branch: user.branch || 'Undergraduate',
    year: user.year || 1,
    semester: user.semester || 1,
    avatar: user.avatar || `https://api.dicebear.com/7.x/bottts/svg?seed=${user.id}`,
    isVerified: user.isVerified ?? true,
    rating: user.rating || 5,
    totalReviews: user.totalReviews || 0,
    completedTrades: user.completedTrades || 0,
    joinedDate: user.joinedDate || new Date().toISOString()
  };
}

export async function searchWithBackend(query: string, collegeId?: string): Promise<AISearchResult> {
  return request<AISearchResult>('/api/rag/search', {
    method: 'POST',
    body: JSON.stringify({ query, college_id: collegeId })
  });
}

export async function getBackendListings(collegeId?: string): Promise<Listing[]> {
  const suffix = collegeId ? `?college_id=${encodeURIComponent(collegeId)}` : '';
  return request<Listing[]>(`/api/listings${suffix}`);
}

export async function getBackendUser(): Promise<User> {
  return normalizeUser(await request<Partial<User> & { id: string; email: string }>('/api/me'));
}

export async function backendLogin(email: string, password: string): Promise<{ token: string; user: User }> {
  const result = await request<{ token: string; user: User }>('/api/auth/login', {
    method: 'POST',
    body: JSON.stringify({ email, password })
  });
  return { ...result, user: normalizeUser(result.user) };
}

export interface GoogleAuthInput {
  id_token: string;
  college_id?: string;
  password?: string;
  code?: string;
  resend?: boolean;
}

export type GoogleAuthResult =
  | { status: 'authenticated'; token: string; user: User }
  | { status: 'password_required'; email: string }
  | { status: 'college_required'; email: string; colleges: { id: string; name: string }[] }
  | { status: 'otp_required'; email: string; college_id: string };

export async function backendGoogleAuth(payload: GoogleAuthInput): Promise<GoogleAuthResult> {
  const result = await request<GoogleAuthResult>('/api/auth/google', {
    method: 'POST', body: JSON.stringify(payload)
  });
  return result.status === 'authenticated' ? { ...result, user: normalizeUser(result.user) } : result;
}

export async function backendRegister(payload: {
  name: string;
  email: string;
  password: string;
  collegeId: string;
  branch?: string;
}): Promise<{ message: string }> {
  const result = await backendRequest<{ message: string }>('/api/auth/register', {
    method: 'POST',
    body: JSON.stringify({
      name: payload.name,
      email: payload.email,
      password: payload.password,
      college_id: payload.collegeId,
      branch: payload.branch
    })
  });
  return result;
}

export async function backendVerifyOtp(email: string, code: string): Promise<{ token: string; user: User }> {
  const result = await backendRequest<{ token: string; user: User }>('/api/auth/verify-otp', {
    method: 'POST',
    body: JSON.stringify({ email, code })
  });
  return result;
}

export async function backendResendOtp(email: string): Promise<{ message: string }> {
  const result = await backendRequest<{ message: string }>('/api/auth/resend-otp', {
    method: 'POST',
    body: JSON.stringify({ email })
  });
  return result;
}

export async function backendRequest<T>(path: string, init: RequestInit = {}): Promise<T> {
  return request<T>(path, init);
}

export const backendGetColleges = () => request<any[]>('/api/colleges');
export const backendGetCollege = (id: string) => request<any>(`/api/colleges/${encodeURIComponent(id)}`);
export const backendUpdateMe = (patch: object) => request<User>('/api/me', { method: 'PATCH', body: JSON.stringify(patch) });
export const backendGetListings = getBackendListings;
export const backendGetWishlist = () => request<Listing[]>('/api/wishlist');
export const backendToggleWishlist = (id: string) => request<{ wishlisted: boolean }>(`/api/listings/${id}/wishlist`, { method: 'POST' });
export const backendGetTrades = () => request<any[]>('/api/trades');
export const backendGetTrade = (id: string) => request<any>(`/api/trades/${id}`);
export const backendCreateTrade = (p: object) => request<any>('/api/trades', { method: 'POST', body: JSON.stringify(p) });
export const backendConfirmTrade = (id: string, pin: string) => request<any>(`/api/trades/${id}/confirm`, { method: 'POST', body: JSON.stringify({ pin }) });
export const backendCancelTrade = (id: string) => request<any>(`/api/trades/${id}/cancel`, { method: 'POST' });
export const backendRegenerateTrade = (id: string) => request<any>(`/api/trades/${id}/regenerate`, { method: 'POST' });
export const backendGetConversations = () => request<any[]>('/api/conversations');
export const backendGetMessages = (id: string) => request<any[]>(`/api/conversations/${id}/messages`);
export const backendSendMessage = (id: string, text: string) => request<any>(`/api/conversations/${id}/messages`, { method: 'POST', body: JSON.stringify({ text }) });
export const backendMarkConversationRead = (id: string) => request<any>(`/api/conversations/${id}/read`, { method: 'POST' });
export const backendCreateConversation = (listingId: string) => request<any>(`/api/conversations?listing_id=${encodeURIComponent(listingId)}`, { method: 'POST' });
export const backendGetNotifications = () => request<any[]>('/api/notifications');
export const backendReadNotification = (id: string) => request<any>(`/api/notifications/${id}/read`, { method: 'POST' });

export function requestPasswordReset(email: string): Promise<{message: string}> {
  return request('/api/auth/forgot-password', {method: 'POST', body: JSON.stringify({email})});
}
export function completePasswordReset(email: string, code: string, password: string): Promise<{message: string}> {
  return request('/api/auth/reset-password', {method: 'POST', body: JSON.stringify({email, code, password})});
}
