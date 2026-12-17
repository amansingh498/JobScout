import {
  AuthResponse,
  AuthUser,
  UserPreferences,
  SearchRequest,
  ResumeParseResult,
  PortalInfo,
  SectorInfo,
  SearchHistoryItem,
  PersistedJobsResponse,
  AlertRuleCreate,
  AlertRuleInfo,
  AlertsListResponse,
  SyncStatusResponse,
} from '@/types/job';

const AUTH_TOKEN_KEY = 'jobscout_auth_token_v1';
const AUTH_USER_KEY = 'jobscout_auth_user_v1';

export function getStoredToken(): string | null {
  if (typeof window === 'undefined') return null;
  try {
    return localStorage.getItem(AUTH_TOKEN_KEY);
  } catch {
    return null;
  }
}

export function getStoredUser(): AuthUser | null {
  if (typeof window === 'undefined') return null;
  try {
    const raw = localStorage.getItem(AUTH_USER_KEY);
    return raw ? (JSON.parse(raw) as AuthUser) : null;
  } catch {
    return null;
  }
}

export function setAuthSession(token: string, user: AuthUser): void {
  if (typeof window === 'undefined') return;
  try {
    localStorage.setItem(AUTH_TOKEN_KEY, token);
    localStorage.setItem(AUTH_USER_KEY, JSON.stringify(user));
    window.dispatchEvent(new CustomEvent('jobscout:auth-changed', { detail: user }));
  } catch {}
}

export function clearAuthSession(): void {
  if (typeof window === 'undefined') return;
  try {
    localStorage.removeItem(AUTH_TOKEN_KEY);
    localStorage.removeItem(AUTH_USER_KEY);
    window.dispatchEvent(new CustomEvent('jobscout:auth-changed', { detail: null }));
  } catch {}
}

export function promptAuthModal(): void {
  if (typeof window !== 'undefined') {
    window.dispatchEvent(new CustomEvent('jobscout:auth-required'));
  }
}

export function getApiBase(): string {
  const envUrl = process.env.NEXT_PUBLIC_API_URL;
  if (typeof window !== 'undefined') {
    if (envUrl && envUrl.trim()) {
      let url = envUrl.trim().replace(/\/+$/, '');
      url = url.replace(/\/search$/, '').replace(/\/resume\/parse$/, '').replace(/\/+$/, '');
      if (!url.endsWith('/api')) url = `${url}/api`;
      return url;
    }
    if (window.location.hostname !== 'localhost' && window.location.hostname !== '127.0.0.1') {
      return '/backend-api/api';
    }
  }

  if (envUrl && envUrl.trim()) {
    let url = envUrl.trim().replace(/\/+$/, '');
    url = url.replace(/\/search$/, '').replace(/\/resume\/parse$/, '').replace(/\/+$/, '');
    if (!url.endsWith('/api')) url = `${url}/api`;
    return url;
  }

  return 'http://localhost:8000/api';
}

async function fetchWithFallback(endpoint: string, options: RequestInit = {}): Promise<Response> {
  const primaryBase = getApiBase();
  const primaryUrl = `${primaryBase}${endpoint}`;

  const token = getStoredToken();
  const mergedHeaders = new Headers(options.headers || {});
  if (token && !mergedHeaders.has('Authorization')) {
    mergedHeaders.set('Authorization', `Bearer ${token}`);
  }
  const reqOpts: RequestInit = { ...options, headers: mergedHeaders };

  const handleAuthStatus = (res: Response) => {
    if (res.status === 401 && !endpoint.startsWith('/auth/')) {
      clearAuthSession();
      promptAuthModal();
    }
    return res;
  };

  try {
    const res = await fetch(primaryUrl, reqOpts);
    if (res.ok) return res;

    if (res.status !== 401 && typeof window !== 'undefined' && !primaryUrl.startsWith('/backend-api')) {
      const fallbackUrl = `/backend-api/api${endpoint}`;
      try {
        const fallbackRes = await fetch(fallbackUrl, reqOpts);
        if (fallbackRes.ok) return fallbackRes;
      } catch (fallbackErr) {
        console.warn('Fallback proxy failed:', fallbackErr);
      }
    }

    return handleAuthStatus(res);
  } catch (primaryErr: any) {
    console.warn(`Primary fetch to ${primaryUrl} failed:`, primaryErr);

    if (typeof window !== 'undefined' && !primaryUrl.startsWith('/backend-api')) {
      const fallbackUrl = `/backend-api/api${endpoint}`;
      try {
        const fallbackRes = await fetch(fallbackUrl, reqOpts);
        return handleAuthStatus(fallbackRes);
      } catch (fallbackErr) {
        console.warn('Fallback proxy also failed:', fallbackErr);
      }
    }

    throw primaryErr;
  }
}

export async function registerUser(email: string, name: string, password: string): Promise<AuthResponse> {
  const res = await fetchWithFallback('/auth/register', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email, name, password }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Registration failed' }));
    throw new Error(err.detail || 'Registration failed');
  }
  const data: AuthResponse = await res.json();
  setAuthSession(data.access_token, data.user);
  return data;
}

export async function loginUser(email: string, password: string): Promise<AuthResponse> {
  const res = await fetchWithFallback('/auth/login', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email, password }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Invalid email or password' }));
    throw new Error(err.detail || 'Login failed');
  }
  const data: AuthResponse = await res.json();
  setAuthSession(data.access_token, data.user);
  return data;
}

export async function demoLogin(): Promise<AuthResponse> {
  const res = await fetchWithFallback('/auth/demo', { method: 'POST' });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Demo login unavailable' }));
    throw new Error(err.detail || 'Demo login unavailable');
  }
  const data: AuthResponse = await res.json();
  setAuthSession(data.access_token, data.user);
  return data;
}

export async function uploadAndParseResume(file: File): Promise<ResumeParseResult> {
  const formData = new FormData();
  formData.append('file', file);
  const targetUrl = `${getApiBase()}/resume/parse`;

  try {
    const res = await fetchWithFallback('/resume/parse', {
      method: 'POST',
      body: formData,
    });

    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: `HTTP ${res.status}: Failed to reach ${targetUrl}` }));
      throw new Error(err.detail || `Server returned error ${res.status}`);
    }
    return await res.json();
  } catch (error: any) {
    if (error.message?.includes('Failed to fetch') || error.name === 'TypeError') {
      throw new Error(`Cannot connect to backend (${getApiBase()}). Ensure the FastAPI server is running.`);
    }
    throw error;
  }
}

export async function createSearch(preferences: UserPreferences): Promise<{ search_id: string; status: string; message: string }> {
  const targetUrl = `${getApiBase()}/search`;
  try {
    const res = await fetchWithFallback('/search', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(preferences),
    });

    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: `HTTP ${res.status}: Failed to reach ${targetUrl}` }));
      throw new Error(err.detail || `Server returned error ${res.status}`);
    }
    return await res.json();
  } catch (error: any) {
    if (error.message?.includes('Failed to fetch') || error.name === 'TypeError') {
      throw new Error(`Cannot connect to backend (${getApiBase()}). Ensure the FastAPI server is running.`);
    }
    throw error;
  }
}

export async function getSearchStatus(searchId: string): Promise<SearchRequest> {
  const res = await fetchWithFallback(`/search/${searchId}`, { cache: 'no-store' });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Search request not found' }));
    throw new Error(err.detail || 'Search request not found');
  }
  return res.json();
}

export async function getSearchHistory(): Promise<SearchHistoryItem[]> {
  const res = await fetchWithFallback('/search', { cache: 'no-store' });
  if (!res.ok) throw new Error('Sign in required to load your search history');
  return res.json();
}

export async function deleteSearchHistory(searchId: string): Promise<void> {
  const res = await fetchWithFallback(`/search/${searchId}`, { method: 'DELETE' });
  if (!res.ok) throw new Error('Failed to delete search');
}

export async function getPortals(): Promise<PortalInfo[]> {
  const res = await fetchWithFallback('/jobs/portals', { cache: 'no-store' });
  if (!res.ok) throw new Error('Failed to load portals');
  return res.json();
}

export async function togglePortal(portalId: string, enabled: boolean): Promise<PortalInfo> {
  const res = await fetchWithFallback(`/jobs/portals/${portalId}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ enabled }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Failed to update portal' }));
    throw new Error(err.detail || 'Failed to update portal');
  }
  return res.json();
}

export async function getSectors(): Promise<SectorInfo[]> {
  const res = await fetchWithFallback('/jobs/sectors', { cache: 'no-store' });
  if (!res.ok) throw new Error('Failed to load sectors');
  return res.json();
}

export async function getPersistedJobs(params?: {
  sector?: string;
  portal_id?: string;
  work_mode?: string;
  employment_type?: string;
  saved_only?: boolean;
  q?: string;
  limit?: number;
  offset?: number;
}): Promise<PersistedJobsResponse> {
  const sp = new URLSearchParams();
  if (params?.sector) sp.set('sector', params.sector);
  if (params?.portal_id) sp.set('portal_id', params.portal_id);
  if (params?.work_mode) sp.set('work_mode', params.work_mode);
  if (params?.employment_type) sp.set('employment_type', params.employment_type);
  if (params?.saved_only) sp.set('saved_only', 'true');
  if (params?.q) sp.set('q', params.q);
  if (params?.limit) sp.set('limit', String(params.limit));
  if (params?.offset) sp.set('offset', String(params.offset));

  const qs = sp.toString();
  const res = await fetchWithFallback(`/jobs${qs ? `?${qs}` : ''}`, { cache: 'no-store' });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Failed to load persisted jobs' }));
    throw new Error(err.detail || 'Failed to load persisted jobs');
  }
  return res.json();
}

export async function saveJobStatus(jobId: string, status: string, notes = ''): Promise<{ saved: boolean; status: string }> {
  const res = await fetchWithFallback(`/jobs/${jobId}/save`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ job_id: jobId, status, notes }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Failed to save job status' }));
    throw new Error(err.detail || 'Failed to save job status');
  }
  return res.json();
}

export async function unsaveJob(jobId: string): Promise<void> {
  const res = await fetchWithFallback(`/jobs/${jobId}/save`, { method: 'DELETE' });
  if (!res.ok) throw new Error('Failed to remove saved job');
}

export async function checkBackendHealth(): Promise<{ status: string; is_syncing?: boolean }> {
  const res = await fetchWithFallback('/health', { cache: 'no-store' });
  if (!res.ok) throw new Error('Backend offline');
  return res.json();
}

export async function getAlerts(unreadOnly = false, limit = 50): Promise<AlertsListResponse> {
  const res = await fetchWithFallback(`/alerts?unread_only=${unreadOnly}&limit=${limit}`, { cache: 'no-store' });
  if (!res.ok) throw new Error('Sign in required to load alerts');
  return res.json();
}

export async function markAlertRead(alertId: string): Promise<void> {
  const res = await fetchWithFallback(`/alerts/${alertId}/read`, { method: 'POST' });
  if (!res.ok) throw new Error('Failed to mark alert read');
}

export async function markAllAlertsRead(): Promise<void> {
  const res = await fetchWithFallback('/alerts/read-all', { method: 'POST' });
  if (!res.ok) throw new Error('Failed to mark all alerts read');
}

export async function deleteAlert(alertId: string): Promise<void> {
  const res = await fetchWithFallback(`/alerts/${alertId}`, { method: 'DELETE' });
  if (!res.ok) throw new Error('Failed to delete alert');
}

export async function getAlertRules(): Promise<AlertRuleInfo[]> {
  const res = await fetchWithFallback('/alerts/rules', { cache: 'no-store' });
  if (!res.ok) throw new Error('Sign in required to load watchlist rules');
  return res.json();
}

export async function createAlertRule(payload: AlertRuleCreate): Promise<AlertRuleInfo> {
  const res = await fetchWithFallback('/alerts/rules', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Failed to create alert rule' }));
    throw new Error(err.detail || 'Failed to create alert rule');
  }
  return res.json();
}

export async function updateAlertRule(
  ruleId: string,
  payload: Partial<AlertRuleCreate>
): Promise<AlertRuleInfo> {
  const res = await fetchWithFallback(`/alerts/rules/${ruleId}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new Error('Failed to update alert rule');
  return res.json();
}

export async function deleteAlertRule(ruleId: string): Promise<void> {
  const res = await fetchWithFallback(`/alerts/rules/${ruleId}`, { method: 'DELETE' });
  if (!res.ok) throw new Error('Failed to delete alert rule');
}

export async function triggerPortalSync(ruleId?: string): Promise<{ status: string; sync_id?: string; message: string }> {
  const qs = ruleId ? `?rule_id=${encodeURIComponent(ruleId)}` : '';
  const res = await fetchWithFallback(`/alerts/sync${qs}`, { method: 'POST' });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Failed to trigger sync' }));
    throw new Error(err.detail || 'Failed to trigger sync');
  }
  return res.json();
}

export async function getSyncStatus(): Promise<SyncStatusResponse> {
  const res = await fetchWithFallback('/alerts/sync-status', { cache: 'no-store' });
  if (!res.ok) throw new Error('Failed to load sync status');
  return res.json();
}
