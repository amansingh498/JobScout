'use client';

import React, { useCallback, useEffect, useState, use } from 'react';
import Link from 'next/link';
import { getSearchStatus, promptAuthModal } from '@/lib/api';
import { SearchRequest } from '@/types/job';
import { JobCard } from '@/components/job-card';
import { ArrowLeft, Filter, RefreshCw, Briefcase, Globe2, Layers, Database } from 'lucide-react';

export default function ResultsPage({ params }: { params: Promise<{ searchId: string }> }) {
  const resolvedParams = use(params);
  const searchId = resolvedParams.searchId;

  const [searchData, setSearchData] = useState<SearchRequest | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [sortBy, setSortBy] = useState<'match' | 'comp' | 'legitimacy'>('match');
  const [filterRemote, setFilterRemote] = useState(false);
  const [filterSector, setFilterSector] = useState<string>('ALL');
  const [filterPortal, setFilterPortal] = useState<string>('ALL');

  const fetchData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await getSearchStatus(searchId);
      setSearchData(res);
    } catch (err: any) {
      setError(err.message || 'Failed to load research results');
    } finally {
      setLoading(false);
    }
  }, [searchId]);

  useEffect(() => {
    fetchData();
    const onAuth = () => fetchData();
    window.addEventListener('jobscout:auth-changed', onAuth);
    return () => window.removeEventListener('jobscout:auth-changed', onAuth);
  }, [fetchData]);

  if (loading) {
    return (
      <div className="py-20 text-center space-y-3">
        <div className="w-8 h-8 border-2 border-blue-500 border-t-transparent rounded-full animate-spin mx-auto" />
        <p className="text-sm text-slate-400">Loading ranked multi-portal results...</p>
      </div>
    );
  }

  if (error || !searchData) {
    return (
      <div className="max-w-md mx-auto py-12 p-6 rounded-2xl bg-red-500/10 border border-red-500/20 text-center space-y-4">
        <p className="text-red-400 font-medium text-sm">{error || 'Search not found'}</p>
        <div className="flex items-center justify-center gap-2">
          <button
            type="button"
            onClick={() => promptAuthModal()}
            className="px-4 py-2 bg-blue-600 hover:bg-blue-500 text-white rounded-xl text-xs font-semibold cursor-pointer"
          >
            Sign In
          </button>
          <Link href="/search" className="inline-block px-4 py-2 bg-slate-800 hover:bg-slate-700 text-white rounded-xl text-xs font-semibold">
            Start New Search
          </Link>
        </div>
      </div>
    );
  }

  const jobs = searchData.jobs || [];
  const prefs = searchData.preferences;
  const portalsQueried = searchData.portals_queried || [];

  const uniqueSectors = Array.from(new Set(jobs.map((j) => j.sector).filter(Boolean))) as string[];
  const uniquePortals = Array.from(new Set(jobs.map((j) => j.portal_name).filter(Boolean))) as string[];

  let displayedJobs = [...jobs];
  if (filterRemote) {
    displayedJobs = displayedJobs.filter(
      (j) => (j.work_mode || '').toLowerCase().includes('remote') || (j.location || '').toLowerCase().includes('remote')
    );
  }
  if (filterSector !== 'ALL') {
    displayedJobs = displayedJobs.filter((j) => j.sector === filterSector);
  }
  if (filterPortal !== 'ALL') {
    displayedJobs = displayedJobs.filter((j) => j.portal_name === filterPortal);
  }

  displayedJobs.sort((a, b) => {
    if (sortBy === 'comp') {
      const compA = a.stipend_min || a.stipend_max || a.salary_min || 0;
      const compB = b.stipend_min || b.stipend_max || b.salary_min || 0;
      return compB - compA;
    } else if (sortBy === 'legitimacy') {
      const legA = a.ghost_audit?.legitimacy_score || 0;
      const legB = b.ghost_audit?.legitimacy_score || 0;
      return legB - legA;
    }
    return (b.match_score || 0) - (a.match_score || 0);
  });

  return (
    <div className="space-y-6 pb-16">
      {/* Header */}
      <div className="glass-card rounded-3xl p-6 sm:p-8 flex flex-col sm:flex-row sm:items-center justify-between gap-6 shadow-2xl border border-slate-700/80">
        <div className="space-y-2.5">
          <div className="flex items-center gap-3 flex-wrap">
            <Link href="/search" className="text-slate-300 hover:text-white transition-colors p-2 rounded-xl bg-slate-900 border border-slate-700 hover:bg-slate-800 shadow-sm">
              <ArrowLeft className="w-5 h-5" />
            </Link>
            <h1 className="text-xl sm:text-3xl font-black text-white tracking-tight flex items-center gap-3 flex-wrap">
              Ranked Opportunities
              <span className="text-xs sm:text-sm px-3.5 py-1 rounded-full bg-blue-500/20 text-blue-200 border border-blue-400/40 font-bold shadow-sm">
                {displayedJobs.length} Discovered
              </span>
              {(searchData.new_jobs_count || 0) > 0 && (
                <span className="text-xs px-3 py-1 rounded-full bg-emerald-500/20 text-emerald-200 border border-emerald-400/40 font-bold">
                  {searchData.new_jobs_count} New in DB
                </span>
              )}
            </h1>
          </div>

          <div className="text-xs sm:text-sm text-slate-300 flex flex-wrap items-center gap-x-3 gap-y-1.5 font-medium pt-1">
            <span>Sector: <strong className="text-purple-300 font-bold">{searchData.sector || prefs.sector || 'All Sectors'}</strong></span>
            <span className="text-slate-500">•</span>
            <span>Roles: <strong className="text-white font-bold">{prefs.target_roles.join(', ') || 'Any'}</strong></span>
            <span className="text-slate-500">•</span>
            <span>Locations: <strong className="text-white font-bold">{prefs.preferred_locations.join(', ') || 'Any'}</strong></span>
          </div>
        </div>

        <div className="flex items-center gap-2 self-start sm:self-center flex-wrap">
          <Link
            href="/explorer"
            className="px-4 py-2.5 rounded-xl text-xs sm:text-sm font-bold text-emerald-200 bg-emerald-500/15 hover:bg-emerald-500/25 border border-emerald-500/30 transition-all flex items-center gap-2 shadow-md"
          >
            <Database className="w-4 h-4" />
            DB Explorer
          </Link>
          <Link
            href="/search"
            className="px-4 py-2.5 rounded-xl text-xs sm:text-sm font-bold text-slate-100 bg-slate-900 hover:bg-slate-800 hover:text-white border border-slate-700 transition-all flex items-center gap-2 shadow-md"
          >
            <RefreshCw className="w-4 h-4 text-blue-400" />
            New Search
          </Link>
        </div>
      </div>

      {/* Multi-Portal Discovery Summary */}
      {portalsQueried.length > 0 && (
        <div className="p-4 rounded-2xl bg-slate-900/80 border border-slate-700/80 space-y-2.5">
          <div className="text-xs font-bold text-slate-300 uppercase tracking-wider flex items-center gap-2">
            <Globe2 className="w-4 h-4 text-cyan-400" />
            Portal Discovery Telemetry ({portalsQueried.filter((p) => p.jobs_found > 0).length} portals returned live matches)
          </div>
          <div className="flex flex-wrap gap-2">
            {portalsQueried.map((p) => (
              <span
                key={p.portal_id}
                title={p.error || `${p.jobs_found} listings`}
                className={`px-2.5 py-1 rounded-lg text-xs font-semibold border ${
                  p.jobs_found > 0
                    ? 'bg-emerald-500/15 border-emerald-500/30 text-emerald-200'
                    : p.status === 'error'
                    ? 'bg-rose-500/10 border-rose-500/25 text-rose-300'
                    : 'bg-slate-950 border-slate-800 text-slate-400'
                }`}
              >
                {p.portal_name}: <strong>{p.jobs_found}</strong>
              </span>
            ))}
          </div>
        </div>
      )}

      {/* Interactive Controls Bar */}
      <div className="flex items-center justify-between gap-3 flex-wrap bg-slate-900/90 p-3.5 rounded-2xl border border-slate-700 shadow-md text-xs sm:text-sm">
        <div className="flex items-center gap-2 flex-wrap">
          <span className="text-slate-200 font-bold flex items-center gap-1.5 pl-1 mr-1">
            <Filter className="w-4 h-4 text-blue-400" /> Sort:
          </span>
          <button
            onClick={() => setSortBy('match')}
            className={`px-3.5 py-2 rounded-xl font-bold transition-all cursor-pointer shadow-sm ${
              sortBy === 'match'
                ? 'bg-blue-600 text-white border border-blue-400 shadow-md'
                : 'bg-slate-950 text-slate-300 hover:text-white border border-slate-700 hover:bg-slate-800'
            }`}
          >
            🎯 Best Match
          </button>
          <button
            onClick={() => setSortBy('comp')}
            className={`px-3.5 py-2 rounded-xl font-bold transition-all cursor-pointer shadow-sm ${
              sortBy === 'comp'
                ? 'bg-emerald-600 text-white border border-emerald-400 shadow-md'
                : 'bg-slate-950 text-slate-300 hover:text-white border border-slate-700 hover:bg-slate-800'
            }`}
          >
            💰 Highest Pay
          </button>
          <button
            onClick={() => setSortBy('legitimacy')}
            className={`px-3.5 py-2 rounded-xl font-bold transition-all cursor-pointer shadow-sm ${
              sortBy === 'legitimacy'
                ? 'bg-purple-600 text-white border border-purple-400 shadow-md'
                : 'bg-slate-950 text-slate-300 hover:text-white border border-slate-700 hover:bg-slate-800'
            }`}
          >
            🛡️ Legitimacy
          </button>
        </div>

        <div className="flex items-center gap-3 flex-wrap">
          {uniqueSectors.length > 1 && (
            <div className="flex items-center gap-1.5">
              <Layers className="w-3.5 h-3.5 text-purple-400" />
              <select
                value={filterSector}
                onChange={(e) => setFilterSector(e.target.value)}
                className="bg-slate-950 border border-slate-700 rounded-xl px-2.5 py-1.5 text-xs font-semibold text-slate-200"
              >
                <option value="ALL">All Sectors</option>
                {uniqueSectors.map((sec) => (
                  <option key={sec} value={sec}>{sec}</option>
                ))}
              </select>
            </div>
          )}

          {uniquePortals.length > 1 && (
            <div className="flex items-center gap-1.5">
              <Globe2 className="w-3.5 h-3.5 text-cyan-400" />
              <select
                value={filterPortal}
                onChange={(e) => setFilterPortal(e.target.value)}
                className="bg-slate-950 border border-slate-700 rounded-xl px-2.5 py-1.5 text-xs font-semibold text-slate-200"
              >
                <option value="ALL">All Portals</option>
                {uniquePortals.map((pn) => (
                  <option key={pn} value={pn}>{pn}</option>
                ))}
              </select>
            </div>
          )}

          <label className="flex items-center gap-2 cursor-pointer pr-1 select-none text-slate-200 font-bold text-xs sm:text-sm">
            <input
              type="checkbox"
              checked={filterRemote}
              onChange={(e) => setFilterRemote(e.target.checked)}
              className="rounded border-slate-600 bg-slate-950 text-blue-600 focus:ring-blue-500 h-4 w-4 cursor-pointer"
            />
            <span>Remote Only</span>
          </label>
        </div>
      </div>

      {/* Ranked Job Cards */}
      {displayedJobs.length === 0 ? (
        <div className="text-center py-16 space-y-3 glass-card rounded-3xl p-8 border border-slate-700">
          <Briefcase className="w-12 h-12 text-slate-500 mx-auto" />
          <h3 className="text-lg font-bold text-white">No listings match these filters</h3>
          <p className="text-sm text-slate-300 max-w-sm mx-auto">
            Try resetting the sector/portal filters or refining your search parameters.
          </p>
        </div>
      ) : (
        <div className="space-y-5">
          {displayedJobs.map((job, idx) => (
            <JobCard key={job.id || idx} job={job} rank={idx + 1} />
          ))}
        </div>
      )}
    </div>
  );
}
