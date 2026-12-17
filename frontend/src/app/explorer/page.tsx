'use client';

import React, { useEffect, useState, useCallback } from 'react';
import Link from 'next/link';
import {
  getPersistedJobs,
  getSectors,
  getPortals,
  togglePortal,
  getSearchHistory,
  deleteSearchHistory,
  getStoredToken,
  promptAuthModal,
} from '@/lib/api';
import { Job, PortalInfo, SectorInfo, SearchHistoryItem } from '@/types/job';
import { JobCard } from '@/components/job-card';
import {
  Database, Globe2, History, Layers, Search, BookmarkCheck,
  Trash2, ExternalLink, RefreshCw, CheckCircle2, AlertCircle
} from 'lucide-react';

export default function ExplorerPage() {
  const [activeTab, setActiveTab] = useState<'jobs' | 'history' | 'portals'>('jobs');

  // Persistent Jobs state
  const [jobs, setJobs] = useState<Job[]>([]);
  const [totalJobs, setTotalJobs] = useState(0);
  const [sectors, setSectors] = useState<SectorInfo[]>([]);
  const [portals, setPortals] = useState<PortalInfo[]>([]);
  const [history, setHistory] = useState<SearchHistoryItem[]>([]);

  // Filters
  const [selectedSector, setSelectedSector] = useState('All Sectors');
  const [selectedPortal, setSelectedPortal] = useState('all');
  const [workMode, setWorkMode] = useState('all');
  const [savedOnly, setSavedOnly] = useState(false);
  const [queryText, setQueryText] = useState('');
  const [loading, setLoading] = useState(true);
  const [isSignedIn, setIsSignedIn] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);

  const loadExplorerData = useCallback(async () => {
    setLoading(true);
    setActionError(null);
    try {
      const hasToken = Boolean(getStoredToken());
      setIsSignedIn(hasToken);
      const effectiveSavedOnly = savedOnly && hasToken;
      if (savedOnly && !hasToken) {
        setSavedOnly(false);
        setActionError('Sign in to filter by your saved and applied jobs.');
      }
      const [jobsRes, sectorsRes, portalsRes, historyRes] = await Promise.all([
        getPersistedJobs({
          sector: selectedSector,
          portal_id: selectedPortal,
          work_mode: workMode,
          saved_only: effectiveSavedOnly,
          q: queryText,
          limit: 60,
        }),
        getSectors(),
        getPortals(),
        hasToken ? getSearchHistory().catch(() => [] as SearchHistoryItem[]) : Promise.resolve([] as SearchHistoryItem[]),
      ]);
      setJobs(jobsRes.jobs);
      setTotalJobs(jobsRes.total);
      setSectors(sectorsRes);
      setPortals(portalsRes);
      setHistory(historyRes);
    } catch (e: any) {
      setActionError(e?.message || 'Failed to load explorer data');
    } finally {
      setLoading(false);
    }
  }, [selectedSector, selectedPortal, workMode, savedOnly, queryText]);

  useEffect(() => {
    loadExplorerData();
    const onAuth = () => loadExplorerData();
    window.addEventListener('jobscout:auth-changed', onAuth);
    return () => window.removeEventListener('jobscout:auth-changed', onAuth);
  }, [loadExplorerData]);

  const handleTogglePortal = async (portal: PortalInfo) => {
    setActionError(null);
    if (!getStoredToken()) {
      setActionError('Sign in to enable or disable job portals.');
      promptAuthModal();
      return;
    }
    try {
      const updated = await togglePortal(portal.portal_id, !portal.enabled);
      setPortals((prev) => prev.map((p) => (p.portal_id === updated.portal_id ? updated : p)));
    } catch (e: any) {
      setActionError(e?.message || 'Failed to update portal');
    }
  };

  const handleDeleteHistory = async (searchId: string) => {
    setActionError(null);
    try {
      await deleteSearchHistory(searchId);
      setHistory((prev) => prev.filter((h) => h.search_id !== searchId));
    } catch (e: any) {
      setActionError(e?.message || 'Failed to delete search history');
    }
  };

  return (
    <div className="space-y-6 pb-16">
      {/* Page Header */}
      <div className="glass-card rounded-3xl p-6 sm:p-8 flex flex-col sm:flex-row sm:items-center justify-between gap-4 border border-slate-700/80">
        <div className="space-y-1.5">
          <h1 className="text-2xl sm:text-3xl font-black text-white tracking-tight flex items-center gap-2.5">
            <Database className="w-7 h-7 text-emerald-400" />
            Persistent Job Database &amp; Portals
          </h1>
          <p className="text-xs sm:text-sm text-slate-300">
            Every discovered job, sector classification, research cache, and search history run is stored persistently across sessions.
          </p>
        </div>

        <div className="flex items-center gap-2.5">
          <button
            onClick={loadExplorerData}
            className="px-3.5 py-2 rounded-xl text-xs font-bold text-slate-200 bg-slate-900 hover:bg-slate-800 border border-slate-700 flex items-center gap-1.5 cursor-pointer"
          >
            <RefreshCw className="w-3.5 h-3.5 text-blue-400" />
            Refresh DB
          </button>
          <Link
            href="/search"
            className="px-4 py-2 rounded-xl text-xs font-bold text-white bg-blue-600 hover:bg-blue-500 shadow-md"
          >
            + New Search
          </Link>
        </div>
      </div>

      {actionError && (
        <div className="p-3.5 rounded-xl bg-amber-500/15 border border-amber-500/30 text-amber-200 text-xs sm:text-sm flex items-center justify-between gap-2">
          <span>{actionError}</span>
          <button onClick={() => setActionError(null)} className="text-xs text-slate-300 hover:text-white cursor-pointer">
            Dismiss
          </button>
        </div>
      )}

      {/* Tabs */}
      <div className="flex items-center gap-2 bg-slate-900/90 p-1.5 rounded-2xl border border-slate-700 w-fit flex-wrap">
        <button
          onClick={() => setActiveTab('jobs')}
          className={`px-4 py-2 rounded-xl text-xs sm:text-sm font-bold flex items-center gap-2 cursor-pointer transition-all ${
            activeTab === 'jobs' ? 'bg-blue-600 text-white shadow' : 'text-slate-300 hover:text-white'
          }`}
        >
          <Layers className="w-4 h-4" />
          Persisted Jobs ({totalJobs})
        </button>
        <button
          onClick={() => setActiveTab('history')}
          className={`px-4 py-2 rounded-xl text-xs sm:text-sm font-bold flex items-center gap-2 cursor-pointer transition-all ${
            activeTab === 'history' ? 'bg-blue-600 text-white shadow' : 'text-slate-300 hover:text-white'
          }`}
        >
          <History className="w-4 h-4" />
          Search History ({history.length})
        </button>
        <button
          onClick={() => setActiveTab('portals')}
          className={`px-4 py-2 rounded-xl text-xs sm:text-sm font-bold flex items-center gap-2 cursor-pointer transition-all ${
            activeTab === 'portals' ? 'bg-blue-600 text-white shadow' : 'text-slate-300 hover:text-white'
          }`}
        >
          <Globe2 className="w-4 h-4" />
          11 Job Portals ({portals.filter((p) => p.enabled).length} Active)
        </button>
      </div>

      {/* TAB 1: Persistent Jobs Catalog */}
      {activeTab === 'jobs' && (
        <div className="space-y-5">
          {/* Sector Pills with DB Counts */}
          {sectors.length > 0 && (
            <div className="flex flex-wrap gap-2">
              {sectors.map((sec) => (
                <button
                  key={sec.name}
                  onClick={() => setSelectedSector(sec.name)}
                  className={`px-3 py-1.5 rounded-xl text-xs font-bold border transition-all cursor-pointer ${
                    selectedSector === sec.name
                      ? 'bg-purple-600 text-white border-purple-400 shadow'
                      : 'bg-slate-900 text-slate-300 border-slate-700 hover:border-slate-500'
                  }`}
                >
                  {sec.name} <span className="opacity-75 ml-1">({sec.job_count})</span>
                </button>
              ))}
            </div>
          )}

          {/* Filter Bar */}
          <div className="grid grid-cols-1 sm:grid-cols-4 gap-3 bg-slate-900/90 p-4 rounded-2xl border border-slate-700">
            <div className="relative">
              <Search className="w-4 h-4 text-slate-400 absolute left-3 top-3" />
              <input
                type="text"
                placeholder="Filter by title, company, city..."
                value={queryText}
                onChange={(e) => setQueryText(e.target.value)}
                className="w-full pl-9 pr-3 py-2 rounded-xl bg-slate-950 border border-slate-700 text-xs sm:text-sm text-white placeholder-slate-400 focus:outline-none focus:border-blue-400"
              />
            </div>

            <select
              value={selectedPortal}
              onChange={(e) => setSelectedPortal(e.target.value)}
              className="bg-slate-950 border border-slate-700 rounded-xl px-3 py-2 text-xs sm:text-sm text-white"
            >
              <option value="all">All Portals</option>
              {portals.map((p) => (
                <option key={p.portal_id} value={p.portal_id}>{p.name}</option>
              ))}
            </select>

            <select
              value={workMode}
              onChange={(e) => setWorkMode(e.target.value)}
              className="bg-slate-950 border border-slate-700 rounded-xl px-3 py-2 text-xs sm:text-sm text-white"
            >
              <option value="all">All Work Modes</option>
              <option value="Remote">Remote</option>
              <option value="Hybrid">Hybrid</option>
              <option value="In-office">In-office</option>
            </select>

            <label className="flex items-center gap-2 px-3 py-2 rounded-xl bg-slate-950 border border-slate-700 cursor-pointer text-xs sm:text-sm font-bold text-emerald-300">
              <input
                type="checkbox"
                checked={savedOnly}
                onChange={(e) => {
                  if (e.target.checked && !getStoredToken()) {
                    setActionError('Sign in to view your saved and applied jobs.');
                    promptAuthModal();
                    return;
                  }
                  setSavedOnly(e.target.checked);
                }}
                className="rounded border-slate-600 bg-slate-900 text-emerald-500 h-4 w-4"
              />
              <BookmarkCheck className="w-4 h-4" />
              <span>Saved / Applied Only</span>
            </label>
          </div>

          {loading ? (
            <div className="py-12 text-center text-sm text-slate-400">Loading persisted jobs...</div>
          ) : jobs.length === 0 ? (
            <div className="glass-card rounded-2xl p-10 text-center space-y-3 border border-slate-700">
              <Database className="w-10 h-10 text-slate-500 mx-auto" />
              <p className="text-base font-bold text-white">No matching jobs in database yet</p>
              <p className="text-xs text-slate-400">Run a multi-portal search to discover and store jobs here persistently.</p>
              <Link href="/search" className="inline-block px-5 py-2.5 rounded-xl bg-blue-600 text-white text-xs font-bold">
                Start a Search
              </Link>
            </div>
          ) : (
            <div className="space-y-4">
              {jobs.map((job, idx) => (
                <JobCard key={job.id} job={job} rank={idx + 1} />
              ))}
            </div>
          )}
        </div>
      )}

      {/* TAB 2: Search History */}
      {activeTab === 'history' && (
        <div className="space-y-3">
          {!isSignedIn ? (
            <div className="glass-card rounded-2xl p-10 text-center space-y-3 border border-slate-700">
              <History className="w-10 h-10 text-slate-500 mx-auto" />
              <p className="text-base font-bold text-white">Sign in to view your personal search history</p>
              <p className="text-xs text-slate-400">Search history is isolated per account.</p>
              <button
                type="button"
                onClick={() => promptAuthModal()}
                className="px-5 py-2 rounded-xl bg-blue-600 hover:bg-blue-500 text-white text-xs font-bold cursor-pointer"
              >
                Sign In / Demo Account
              </button>
            </div>
          ) : history.length === 0 ? (
            <div className="glass-card rounded-2xl p-10 text-center text-sm text-slate-400 border border-slate-700">
              No search history recorded yet.
            </div>
          ) : (
            history.map((item) => (
              <div
                key={item.search_id}
                className="glass-card rounded-2xl p-5 border border-slate-700/80 flex flex-col sm:flex-row sm:items-center justify-between gap-4"
              >
                <div className="space-y-1">
                  <div className="flex items-center gap-2 flex-wrap">
                    <span className="font-bold text-white text-sm sm:text-base">
                      {item.target_roles.join(', ') || 'General Search'}
                    </span>
                    <span className="px-2 py-0.5 rounded-md bg-purple-500/20 border border-purple-500/30 text-purple-200 text-xs font-bold">
                      {item.sector}
                    </span>
                    <span className={`px-2 py-0.5 rounded-md text-xs font-bold ${
                      item.status === 'completed'
                        ? 'bg-emerald-500/20 text-emerald-300'
                        : item.status === 'failed'
                        ? 'bg-rose-500/20 text-rose-300'
                        : 'bg-blue-500/20 text-blue-300'
                    }`}>
                      {item.status}
                    </span>
                  </div>
                  <div className="text-xs text-slate-400 flex flex-wrap gap-3">
                    <span>Locations: {item.preferred_locations.join(', ') || 'Any'}</span>
                    <span>•</span>
                    <span>{item.total_jobs_count} jobs ({item.new_jobs_count} new)</span>
                    <span>•</span>
                    <span>{new Date(item.created_at).toLocaleString()}</span>
                  </div>
                </div>

                <div className="flex items-center gap-2">
                  <Link
                    href={`/results/${item.search_id}`}
                    className="px-3.5 py-2 rounded-xl bg-blue-600 hover:bg-blue-500 text-white text-xs font-bold flex items-center gap-1.5"
                  >
                    Open Results <ExternalLink className="w-3.5 h-3.5" />
                  </Link>
                  <button
                    onClick={() => handleDeleteHistory(item.search_id)}
                    className="p-2 rounded-xl bg-rose-500/15 hover:bg-rose-500/30 text-rose-300 border border-rose-500/30 cursor-pointer"
                    title="Delete search record"
                  >
                    <Trash2 className="w-4 h-4" />
                  </button>
                </div>
              </div>
            ))
          )}
        </div>
      )}

      {/* TAB 3: 10 Portals Manager */}
      {activeTab === 'portals' && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {portals.map((p) => (
            <div key={p.portal_id} className="glass-card rounded-2xl p-5 border border-slate-700/80 space-y-3">
              <div className="flex items-start justify-between gap-3">
                <div>
                  <h3 className="text-base font-bold text-white flex items-center gap-2">
                    <Globe2 className="w-4 h-4 text-blue-400" />
                    {p.name}
                  </h3>
                  <span className="text-[11px] uppercase tracking-wider text-slate-400 font-semibold">
                    {p.category.replace('_', ' ')} • {p.total_jobs_fetched} jobs stored
                  </span>
                </div>

                <button
                  onClick={() => handleTogglePortal(p)}
                  className={`px-3 py-1.5 rounded-xl text-xs font-bold border cursor-pointer transition-all ${
                    p.enabled
                      ? 'bg-emerald-500/20 border-emerald-500/40 text-emerald-300'
                      : 'bg-slate-800 border-slate-700 text-slate-400'
                  }`}
                >
                  {p.enabled ? 'Enabled' : 'Disabled'}
                </button>
              </div>

              <p className="text-xs text-slate-300 leading-relaxed">{p.description}</p>

              <div className="flex flex-wrap gap-1.5">
                {p.sectors_supported.slice(0, 6).map((s) => (
                  <span key={s} className="px-2 py-0.5 rounded bg-slate-900 border border-slate-800 text-[10px] text-slate-300">
                    {s}
                  </span>
                ))}
                {p.sectors_supported.length > 6 && (
                  <span className="px-2 py-0.5 text-[10px] text-slate-400">
                    +{p.sectors_supported.length - 6} more
                  </span>
                )}
              </div>

              <div className="pt-2 border-t border-slate-800 flex items-center justify-between text-[11px] text-slate-400">
                <span className="flex items-center gap-1">
                  {p.last_status === 'error' ? (
                    <AlertCircle className="w-3.5 h-3.5 text-rose-400" />
                  ) : (
                    <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400" />
                  )}
                  Status: {p.last_status}
                </span>
                <span>
                  {p.last_synced_at ? `Synced: ${new Date(p.last_synced_at).toLocaleString()}` : 'Not synced yet'}
                </span>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
