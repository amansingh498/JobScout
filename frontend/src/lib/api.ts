import {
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

async function fetchWithFallback(endpoint: string, options: RequestInit): Promise<Response> {
  const primaryBase = getApiBase();
  const primaryUrl = `${primaryBase}${endpoint}`;

  try {
    const res = await fetch(primaryUrl, options);
    if (res.ok) {
      return res;
    }

    if (typeof window !== 'undefined' && !primaryUrl.startsWith('/backend-api')) {
      const fallbackUrl = `/backend-api/api${endpoint}`;
      try {
        const fallbackRes = await fetch(fallbackUrl, options);
        if (fallbackRes.ok) {
          return fallbackRes;
        }
      } catch (fallbackErr) {
        console.warn('Fallback proxy failed:', fallbackErr);
      }
    }

    return res;
  } catch (primaryErr: any) {
    console.warn(`Primary fetch to ${primaryUrl} failed:`, primaryErr);

    if (typeof window !== 'undefined' && !primaryUrl.startsWith('/backend-api')) {
      const fallbackUrl = `/backend-api/api${endpoint}`;
      try {
        const fallbackRes = await fetch(fallbackUrl, options);
        return fallbackRes;
      } catch (fallbackErr) {
        console.warn('Fallback proxy also failed:', fallbackErr);
      }
    }

    throw primaryErr;
  }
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
      throw new Error(err.detail || `Server returned error ${res.status} for ${targetUrl}`);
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
      throw new Error(err.detail || `Server returned error ${res.status} for ${targetUrl}`);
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
  const res = await fetchWithFallback(`/search/${searchId}`, {
    cache: 'no-store',
  });
  if (!res.ok) {
    throw new Error('Search request not found');
  }
  return res.json();
}

export async function getSearchHistory(): Promise<SearchHistoryItem[]> {
  const res = await fetchWithFallback('/search', { cache: 'no-store' });
  if (!res.ok) throw new Error('Failed to load search history');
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
  if (!res.ok) throw new Error('Failed to update portal');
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
  if (!res.ok) throw new Error('Failed to load persisted jobs');
  return res.json();
}

export async function saveJobStatus(jobId: string, status: string, notes = ''): Promise<{ saved: boolean; status: string }> {
  const res = await fetchWithFallback(`/jobs/${jobId}/save`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ job_id: jobId, status, notes }),
  });
  if (!res.ok) throw new Error('Failed to save job status');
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
  if (!res.ok) throw new Error('Failed to load alerts');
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
  if (!res.ok) throw new Error('Failed to load alert rules');
  return res.json();
}

export async function createAlertRule(payload: AlertRuleCreate): Promise<AlertRuleInfo> {
  const res = await fetchWithFallback('/alerts/rules', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new Error('Failed to create alert rule');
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
  if (!res.ok) throw new Error('Failed to trigger sync');
  return res.json();
}

export async function getSyncStatus(): Promise<SyncStatusResponse> {
  const res = await fetchWithFallback('/alerts/sync-status', { cache: 'no-store' });
  if (!res.ok) throw new Error('Failed to load sync status');
  return res.json();
}
