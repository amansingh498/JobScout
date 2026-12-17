'use client';

import React, { useCallback, useEffect, useState } from 'react';
import Link from 'next/link';
import {
  getAlerts,
  markAlertRead,
  markAllAlertsRead,
  deleteAlert,
  getAlertRules,
  createAlertRule,
  updateAlertRule,
  deleteAlertRule,
  triggerPortalSync,
  getSyncStatus,
  getSectors,
  saveJobStatus,
  getStoredToken,
  promptAuthModal,
} from '@/lib/api';
import { AlertRuleInfo, JobAlertInfo, SectorInfo, SyncLogInfo } from '@/types/job';
import {
  Bell, RefreshCw, Plus, Trash2, CheckCircle2, Check,
  ExternalLink, Bookmark, Clock, Play, Sparkles, Layers, Globe2, AlertCircle
} from 'lucide-react';

const RESUME_STORAGE_KEY = 'jobscout_saved_resume_v1';

const FALLBACK_SECTORS = [
  'All Sectors', 'Software & IT', 'AI & Data Science', 'Product & Design',
  'Finance & FinTech', 'Marketing & Growth', 'Sales & Business Dev',
  'Operations & Supply Chain', 'Healthcare & Biotech', 'HR & People',
  'Legal & Compliance', 'Education & EdTech', 'Core Engineering',
];

export default function AlertsPage() {
  const [activeTab, setActiveTab] = useState<'alerts' | 'rules' | 'logs'>('alerts');

  const [alerts, setAlerts] = useState<JobAlertInfo[]>([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [unreadOnly, setUnreadOnly] = useState(false);

  const [rules, setRules] = useState<AlertRuleInfo[]>([]);
  const [logs, setLogs] = useState<SyncLogInfo[]>([]);
  const [isSyncing, setIsSyncing] = useState(false);
  const [sectors, setSectors] = useState<SectorInfo[]>([]);
  const [savedJobIds, setSavedJobIds] = useState<Record<string, boolean>>({});
  const [feedback, setFeedback] = useState<string | null>(null);

  // New Watchlist Rule Form
  const [ruleName, setRuleName] = useState('');
  const [ruleSector, setRuleSector] = useState('Software & IT');
  const [rolesText, setRolesText] = useState('Software Engineer, Backend Developer');
  const [skillsText, setSkillsText] = useState('Python, TypeScript, React');
  const [locationsText, setLocationsText] = useState('Remote');
  const [empType, setEmpType] = useState('Any');
  const [minScore, setMinScore] = useState(65);
  const [intervalMins, setIntervalMins] = useState(60);
  const [creatingRule, setCreatingRule] = useState(false);

  const loadAll = useCallback(async () => {
    if (!getStoredToken()) {
      setFeedback('Please sign in (or click 1-Click Demo Account) to manage your Watchlist Rules and Alerts.');
      promptAuthModal();
      return;
    }
    try {
      const [alertsRes, rulesRes, syncRes, secRes] = await Promise.all([
        getAlerts(unreadOnly, 100),
        getAlertRules(),
        getSyncStatus(),
        getSectors().catch(() => [] as SectorInfo[]),
      ]);
      setAlerts(alertsRes.alerts);
      setUnreadCount(alertsRes.unread_count);
      setRules(rulesRes);
      setLogs(syncRes.logs);
      setIsSyncing(syncRes.is_syncing);
      if (secRes.length > 0) setSectors(secRes);
      setFeedback((prev) => (prev?.includes('Please sign in') ? null : prev));
    } catch (e) {
      console.error('Failed to load alerts data:', e);
    }
  }, [unreadOnly]);

  useEffect(() => {
    loadAll();
    const onAuth = () => loadAll();
    window.addEventListener('jobscout:auth-changed', onAuth);
    return () => window.removeEventListener('jobscout:auth-changed', onAuth);
  }, [loadAll]);

  // Poll every 2.5s while a background sync is actively running
  useEffect(() => {
    if (!isSyncing) return;
    const timer = setInterval(() => {
      loadAll();
    }, 2500);
    return () => clearInterval(timer);
  }, [isSyncing, loadAll]);

  const handleImportResumeSkills = () => {
    try {
      const saved = localStorage.getItem(RESUME_STORAGE_KEY);
      if (!saved) {
        setFeedback('No saved resume found yet. Upload one on the New Search page first.');
        return;
      }
      const data = JSON.parse(saved);
      if (data.skills?.length) {
        setSkillsText(data.skills.join(', '));
      }
      if (data.suggested_roles?.length) {
        setRolesText(data.suggested_roles.join(', '));
      }
      setFeedback(`Imported ${data.skills?.length || 0} skills from ${data.filename || 'saved resume'}.`);
    } catch {
      setFeedback('Could not read saved resume from browser storage.');
    }
  };

  const handleCreateRule = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!ruleName.trim()) return;
    setCreatingRule(true);
    setFeedback(null);
    try {
      const created = await createAlertRule({
        name: ruleName.trim(),
        sector: ruleSector,
        target_roles: rolesText.split(',').map((s) => s.trim()).filter(Boolean),
        skills: skillsText.split(',').map((s) => s.trim()).filter(Boolean),
        preferred_locations: locationsText.split(',').map((s) => s.trim()).filter(Boolean),
        employment_type: empType,
        remote_allowed: true,
        min_match_score: minScore,
        sync_interval_minutes: intervalMins,
        enabled: true,
      });
      setRules((prev) => [created, ...prev]);
      setRuleName('');
      setFeedback(`Created watchlist rule "${created.name}". Triggering portal sync...`);
      await triggerPortalSync(created.id);
      setIsSyncing(true);
      await loadAll();
    } catch (err: any) {
      setFeedback(err.message || 'Failed to create watchlist rule');
    } finally {
      setCreatingRule(false);
    }
  };

  const handleSyncNow = async (ruleId?: string) => {
    setFeedback(null);
    try {
      const res = await triggerPortalSync(ruleId);
      setIsSyncing(true);
      setFeedback(res.message);
      await loadAll();
    } catch (err: any) {
      setFeedback(err.message || 'Failed to start portal sync');
    }
  };

  const handleToggleRule = async (rule: AlertRuleInfo) => {
    try {
      const updated = await updateAlertRule(rule.id, { enabled: !rule.enabled });
      setRules((prev) => prev.map((r) => (r.id === updated.id ? updated : r)));
    } catch (e) {
      console.error(e);
    }
  };

  const handleDeleteRule = async (ruleId: string) => {
    try {
      await deleteAlertRule(ruleId);
      setRules((prev) => prev.filter((r) => r.id !== ruleId));
      setAlerts((prev) => prev.filter((a) => a.rule_id !== ruleId));
      await loadAll();
    } catch (e) {
      console.error(e);
    }
  };

  const handleMarkRead = async (alertId: string) => {
    await markAlertRead(alertId);
    setAlerts((prev) => prev.map((a) => (a.id === alertId ? { ...a, is_read: true } : a)));
    setUnreadCount((c) => Math.max(0, c - 1));
  };

  const handleMarkAllRead = async () => {
    await markAllAlertsRead();
    setAlerts((prev) => prev.map((a) => ({ ...a, is_read: true })));
    setUnreadCount(0);
  };

  const handleDeleteAlert = async (alertId: string) => {
    await deleteAlert(alertId);
    setAlerts((prev) => prev.filter((a) => a.id !== alertId));
    await loadAll();
  };

  const handleSaveJob = async (jobId: string) => {
    try {
      await saveJobStatus(jobId, 'saved');
      setSavedJobIds((prev) => ({ ...prev, [jobId]: true }));
    } catch (e) {
      console.error(e);
    }
  };

  const sectorOptions = sectors.length > 0 ? sectors.map((s) => s.name) : FALLBACK_SECTORS;

  return (
    <div className="space-y-6 pb-16">
      {/* Header */}
      <div className="glass-card rounded-3xl p-6 sm:p-8 flex flex-col sm:flex-row sm:items-center justify-between gap-4 border border-slate-700/80">
        <div className="space-y-1.5">
          <h1 className="text-2xl sm:text-3xl font-black text-white tracking-tight flex items-center gap-2.5">
            <Bell className="w-7 h-7 text-amber-400" />
            Automated Sync &amp; Job Alerts
            {unreadCount > 0 && (
              <span className="text-xs px-3 py-1 rounded-full bg-rose-500/20 text-rose-200 border border-rose-400/40 font-bold">
                {unreadCount} Unread
              </span>
            )}
          </h1>
          <p className="text-xs sm:text-sm text-slate-300">
            Configure sector &amp; skill watchlist rules. The background scheduler periodically syncs all enabled portals and alerts you on new high-match openings.
          </p>
        </div>

        <div className="flex items-center gap-2.5 flex-wrap">
          <button
            onClick={() => handleSyncNow()}
            disabled={isSyncing}
            className="px-4 py-2.5 rounded-xl text-xs sm:text-sm font-bold text-white bg-gradient-to-r from-blue-600 to-indigo-600 hover:from-blue-500 hover:to-indigo-500 shadow-lg flex items-center gap-2 cursor-pointer disabled:opacity-60"
          >
            <RefreshCw className={`w-4 h-4 ${isSyncing ? 'animate-spin' : ''}`} />
            <span>{isSyncing ? 'Syncing Portals...' : 'Sync Portals Now'}</span>
          </button>
          <Link
            href="/explorer"
            className="px-4 py-2.5 rounded-xl text-xs sm:text-sm font-bold text-slate-200 bg-slate-900 hover:bg-slate-800 border border-slate-700"
          >
            DB Explorer
          </Link>
        </div>
      </div>

      {feedback && (
        <div className="p-3.5 rounded-xl bg-blue-500/15 border border-blue-500/30 text-blue-200 text-xs sm:text-sm flex items-center justify-between gap-2">
          <span className="flex items-center gap-2">
            <Sparkles className="w-4 h-4 text-blue-400 flex-shrink-0" />
            {feedback}
          </span>
          <button onClick={() => setFeedback(null)} className="text-xs text-slate-400 hover:text-white cursor-pointer">
            Dismiss
          </button>
        </div>
      )}

      {/* Tabs */}
      <div className="flex items-center gap-2 bg-slate-900/90 p-1.5 rounded-2xl border border-slate-700 w-fit flex-wrap">
        <button
          onClick={() => setActiveTab('alerts')}
          className={`px-4 py-2 rounded-xl text-xs sm:text-sm font-bold flex items-center gap-2 cursor-pointer ${
            activeTab === 'alerts' ? 'bg-blue-600 text-white shadow' : 'text-slate-300 hover:text-white'
          }`}
        >
          <Bell className="w-4 h-4" />
          Alerts Feed ({alerts.length})
        </button>
        <button
          onClick={() => setActiveTab('rules')}
          className={`px-4 py-2 rounded-xl text-xs sm:text-sm font-bold flex items-center gap-2 cursor-pointer ${
            activeTab === 'rules' ? 'bg-blue-600 text-white shadow' : 'text-slate-300 hover:text-white'
          }`}
        >
          <Sparkles className="w-4 h-4" />
          Watchlist Rules ({rules.length})
        </button>
        <button
          onClick={() => setActiveTab('logs')}
          className={`px-4 py-2 rounded-xl text-xs sm:text-sm font-bold flex items-center gap-2 cursor-pointer ${
            activeTab === 'logs' ? 'bg-blue-600 text-white shadow' : 'text-slate-300 hover:text-white'
          }`}
        >
          <Clock className="w-4 h-4" />
          Sync Logs ({logs.length})
        </button>
      </div>

      {/* TAB 1: ALERTS FEED */}
      {activeTab === 'alerts' && (
        <div className="space-y-4">
          <div className="flex items-center justify-between flex-wrap gap-3 bg-slate-900/80 p-3.5 rounded-2xl border border-slate-700">
            <label className="flex items-center gap-2 text-xs sm:text-sm font-bold text-slate-200 cursor-pointer">
              <input
                type="checkbox"
                checked={unreadOnly}
                onChange={(e) => setUnreadOnly(e.target.checked)}
                className="rounded border-slate-600 bg-slate-950 text-blue-600 h-4 w-4"
              />
              <span>Show Unread Only</span>
            </label>

            <div className="flex items-center gap-2">
              {unreadCount > 0 && (
                <button
                  onClick={handleMarkAllRead}
                  className="px-3 py-1.5 rounded-xl bg-emerald-500/20 hover:bg-emerald-500/30 border border-emerald-500/30 text-emerald-200 text-xs font-bold flex items-center gap-1.5 cursor-pointer"
                >
                  <CheckCircle2 className="w-3.5 h-3.5" />
                  Mark All Read
                </button>
              )}
              <button
                onClick={() => setActiveTab('rules')}
                className="px-3 py-1.5 rounded-xl bg-blue-600/20 hover:bg-blue-600/30 border border-blue-500/40 text-blue-200 text-xs font-bold flex items-center gap-1.5 cursor-pointer"
              >
                <Plus className="w-3.5 h-3.5" />
                Add Watchlist Rule
              </button>
            </div>
          </div>

          {alerts.length === 0 ? (
            <div className="glass-card rounded-2xl p-10 text-center space-y-3 border border-slate-700">
              <Bell className="w-10 h-10 text-slate-500 mx-auto" />
              <p className="text-base font-bold text-white">No job alerts yet</p>
              <p className="text-xs text-slate-400 max-w-md mx-auto">
                Create a Watchlist Rule in the next tab (or click &quot;Sync Portals Now&quot;) to automatically detect new openings matching your role, sector, and skills.
              </p>
              <button
                onClick={() => setActiveTab('rules')}
                className="px-4 py-2 rounded-xl bg-blue-600 text-white text-xs font-bold cursor-pointer"
              >
                Create Your First Watchlist Rule
              </button>
            </div>
          ) : (
            <div className="space-y-3">
              {alerts.map((al) => (
                <div
                  key={al.id}
                  className={`glass-card rounded-2xl p-5 border transition-all flex flex-col sm:flex-row sm:items-center justify-between gap-4 ${
                    al.is_read ? 'border-slate-800 opacity-85' : 'border-amber-500/40 shadow-lg shadow-amber-500/5'
                  }`}
                >
                  <div className="space-y-1.5">
                    <div className="flex items-center gap-2 flex-wrap">
                      {!al.is_read && (
                        <span className="px-2 py-0.5 rounded bg-amber-500/20 border border-amber-400/40 text-amber-200 text-[10px] font-bold uppercase">
                          New Alert
                        </span>
                      )}
                      <span className="text-base font-bold text-white">{al.title}</span>
                      <span className="px-2.5 py-0.5 rounded-lg bg-emerald-500/20 border border-emerald-500/30 text-emerald-300 text-xs font-bold">
                        {Math.round(al.match_score)}% Match
                      </span>
                    </div>

                    <div className="flex items-center gap-2 flex-wrap text-xs text-slate-300">
                      <strong className="text-white">{al.company}</strong>
                      <span>•</span>
                      <span className="flex items-center gap-1 text-cyan-300">
                        <Globe2 className="w-3 h-3" /> {al.portal_name}
                      </span>
                      <span>•</span>
                      <span className="flex items-center gap-1 text-purple-300">
                        <Layers className="w-3 h-3" /> {al.sector}
                      </span>
                      {al.location && (
                        <>
                          <span>•</span>
                          <span>{al.location}</span>
                        </>
                      )}
                      <span>•</span>
                      <span className="text-slate-400">Rule: {al.rule_name}</span>
                    </div>
                  </div>

                  <div className="flex items-center gap-2 flex-wrap">
                    <button
                      onClick={() => handleSaveJob(al.job_id)}
                      className={`px-3 py-1.5 rounded-xl text-xs font-bold border flex items-center gap-1 cursor-pointer ${
                        savedJobIds[al.job_id]
                          ? 'bg-emerald-500/20 border-emerald-500/40 text-emerald-200'
                          : 'bg-slate-800 hover:bg-slate-700 border-slate-700 text-slate-200'
                      }`}
                    >
                      <Bookmark className="w-3.5 h-3.5" />
                      {savedJobIds[al.job_id] ? 'Saved' : 'Save'}
                    </button>

                    {!al.is_read && (
                      <button
                        onClick={() => handleMarkRead(al.id)}
                        className="px-3 py-1.5 rounded-xl bg-slate-800 hover:bg-slate-700 border border-slate-700 text-slate-200 text-xs font-bold flex items-center gap-1 cursor-pointer"
                      >
                        <Check className="w-3.5 h-3.5 text-emerald-400" /> Read
                      </button>
                    )}

                    {al.source_url && (
                      <a
                        href={al.source_url}
                        target="_blank"
                        rel="noreferrer"
                        className="px-3 py-1.5 rounded-xl bg-blue-600 hover:bg-blue-500 text-white text-xs font-bold flex items-center gap-1"
                      >
                        Apply <ExternalLink className="w-3.5 h-3.5" />
                      </a>
                    )}

                    <button
                      onClick={() => handleDeleteAlert(al.id)}
                      className="p-1.5 rounded-xl bg-rose-500/15 hover:bg-rose-500/30 text-rose-300 border border-rose-500/30 cursor-pointer"
                      title="Delete alert"
                    >
                      <Trash2 className="w-4 h-4" />
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* TAB 2: WATCHLIST RULES */}
      {activeTab === 'rules' && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <form onSubmit={handleCreateRule} className="glass-card rounded-2xl p-6 space-y-4 border border-slate-700/80 h-fit">
            <div className="flex items-center justify-between flex-wrap gap-2">
              <h2 className="text-lg font-bold text-white flex items-center gap-2">
                <Plus className="w-5 h-5 text-blue-400" /> New Watchlist Rule
              </h2>
              <button
                type="button"
                onClick={handleImportResumeSkills}
                className="px-3 py-1.5 rounded-lg bg-indigo-500/20 hover:bg-indigo-500/30 border border-indigo-400/40 text-indigo-200 text-xs font-bold cursor-pointer"
              >
                Import Resume Skills
              </button>
            </div>

            <div>
              <label className="block text-xs font-bold text-slate-300 mb-1">Rule Name</label>
              <input
                type="text"
                required
                placeholder="e.g. Remote AI / Python Roles"
                value={ruleName}
                onChange={(e) => setRuleName(e.target.value)}
                className="w-full bg-slate-900 border border-slate-700 rounded-xl px-3.5 py-2.5 text-sm text-white placeholder-slate-400"
              />
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-bold text-slate-300 mb-1">Industry Sector</label>
                <select
                  value={ruleSector}
                  onChange={(e) => setRuleSector(e.target.value)}
                  className="w-full bg-slate-900 border border-slate-700 rounded-xl px-3 py-2.5 text-sm text-white"
                >
                  {sectorOptions.map((s) => (
                    <option key={s} value={s}>{s}</option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block text-xs font-bold text-slate-300 mb-1">Employment Type</label>
                <select
                  value={empType}
                  onChange={(e) => setEmpType(e.target.value)}
                  className="w-full bg-slate-900 border border-slate-700 rounded-xl px-3 py-2.5 text-sm text-white"
                >
                  <option value="Any">Any</option>
                  <option value="Full-time">Full-time</option>
                  <option value="Internship">Internship</option>
                  <option value="Contract">Contract</option>
                </select>
              </div>
            </div>

            <div>
              <label className="block text-xs font-bold text-slate-300 mb-1">Target Roles (comma-separated)</label>
              <input
                type="text"
                value={rolesText}
                onChange={(e) => setRolesText(e.target.value)}
                className="w-full bg-slate-900 border border-slate-700 rounded-xl px-3.5 py-2.5 text-sm text-white"
              />
            </div>

            <div>
              <label className="block text-xs font-bold text-slate-300 mb-1">Skills (comma-separated)</label>
              <input
                type="text"
                value={skillsText}
                onChange={(e) => setSkillsText(e.target.value)}
                className="w-full bg-slate-900 border border-slate-700 rounded-xl px-3.5 py-2.5 text-sm text-white"
              />
            </div>

            <div>
              <label className="block text-xs font-bold text-slate-300 mb-1">Preferred Locations (comma-separated)</label>
              <input
                type="text"
                value={locationsText}
                onChange={(e) => setLocationsText(e.target.value)}
                className="w-full bg-slate-900 border border-slate-700 rounded-xl px-3.5 py-2.5 text-sm text-white"
              />
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-bold text-slate-300 mb-1">Min Match Score ({minScore}%)</label>
                <input
                  type="range"
                  min={40}
                  max={95}
                  step={5}
                  value={minScore}
                  onChange={(e) => setMinScore(Number(e.target.value))}
                  className="w-full accent-blue-500 mt-2"
                />
              </div>
              <div>
                <label className="block text-xs font-bold text-slate-300 mb-1">Auto-Sync Frequency</label>
                <select
                  value={intervalMins}
                  onChange={(e) => setIntervalMins(Number(e.target.value))}
                  className="w-full bg-slate-900 border border-slate-700 rounded-xl px-3 py-2.5 text-sm text-white"
                >
                  <option value={15}>Every 15 minutes</option>
                  <option value={30}>Every 30 minutes</option>
                  <option value={60}>Every 1 hour</option>
                  <option value={360}>Every 6 hours</option>
                  <option value={1440}>Every 24 hours</option>
                </select>
              </div>
            </div>

            <button
              type="submit"
              disabled={creatingRule}
              className="w-full py-3 rounded-xl bg-blue-600 hover:bg-blue-500 text-white text-sm font-bold cursor-pointer disabled:opacity-50"
            >
              {creatingRule ? 'Creating & Syncing...' : 'Create Watchlist Rule & Sync Now'}
            </button>
          </form>

          <div className="space-y-3">
            {rules.length === 0 ? (
              <div className="glass-card rounded-2xl p-8 text-center text-sm text-slate-400 border border-slate-700">
                No watchlist rules configured yet. Add one on the left to automate background portal checks.
              </div>
            ) : (
              rules.map((r) => (
                <div key={r.id} className="glass-card rounded-2xl p-5 border border-slate-700/80 space-y-3">
                  <div className="flex items-start justify-between gap-3">
                    <div>
                      <h3 className="text-base font-bold text-white">{r.name}</h3>
                      <p className="text-xs text-purple-300 font-semibold">
                        {r.sector} • Min {Math.round(r.min_match_score)}% Match • Every {r.sync_interval_minutes}m
                      </p>
                    </div>
                    <button
                      onClick={() => handleToggleRule(r)}
                      className={`px-3 py-1 rounded-xl text-xs font-bold border cursor-pointer ${
                        r.enabled
                          ? 'bg-emerald-500/20 border-emerald-500/40 text-emerald-300'
                          : 'bg-slate-800 border-slate-700 text-slate-400'
                      }`}
                    >
                      {r.enabled ? 'Active' : 'Paused'}
                    </button>
                  </div>

                  <div className="text-xs text-slate-300 space-y-1">
                    <div>Roles: <span className="text-white">{r.target_roles.join(', ') || 'Any'}</span></div>
                    <div>Skills: <span className="text-white">{r.skills.join(', ') || 'Any'}</span></div>
                    <div>Locations: <span className="text-white">{r.preferred_locations.join(', ') || 'Any'}</span></div>
                  </div>

                  <div className="pt-2 border-t border-slate-800 flex items-center justify-between text-xs text-slate-400">
                    <span>{r.last_run_at ? `Last run: ${new Date(r.last_run_at).toLocaleString()}` : 'Not run yet'}</span>
                    <div className="flex items-center gap-2">
                      <button
                        onClick={() => handleSyncNow(r.id)}
                        disabled={isSyncing}
                        className="px-2.5 py-1 rounded-lg bg-blue-600/20 hover:bg-blue-600/30 border border-blue-500/40 text-blue-200 font-bold flex items-center gap-1 cursor-pointer disabled:opacity-50"
                      >
                        <Play className="w-3 h-3" /> Run Now
                      </button>
                      <button
                        onClick={() => handleDeleteRule(r.id)}
                        className="p-1.5 rounded-lg bg-rose-500/15 hover:bg-rose-500/30 text-rose-300 border border-rose-500/30 cursor-pointer"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  </div>
                </div>
              ))
            )}
          </div>
        </div>
      )}

      {/* TAB 3: SYNC LOGS */}
      {activeTab === 'logs' && (
        <div className="space-y-3">
          {logs.length === 0 ? (
            <div className="glass-card rounded-2xl p-8 text-center text-sm text-slate-400 border border-slate-700">
              No background syncs executed yet. Click &quot;Sync Portals Now&quot; to run one.
            </div>
          ) : (
            logs.map((log) => (
              <div key={log.id} className="glass-card rounded-2xl p-4 border border-slate-700/80 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                <div className="space-y-1">
                  <div className="flex items-center gap-2 flex-wrap">
                    <span className={`px-2 py-0.5 rounded text-xs font-bold ${
                      log.status === 'completed'
                        ? 'bg-emerald-500/20 text-emerald-300'
                        : log.status === 'failed'
                        ? 'bg-rose-500/20 text-rose-300'
                        : 'bg-blue-500/20 text-blue-300'
                    }`}>
                      {log.status}
                    </span>
                    <span className="text-xs font-bold uppercase text-slate-300">{log.trigger_type} sync</span>
                    <span className="text-xs text-slate-400">{new Date(log.started_at).toLocaleString()}</span>
                  </div>
                  {log.error && (
                    <p className="text-xs text-rose-300 flex items-center gap-1">
                      <AlertCircle className="w-3.5 h-3.5" /> {log.error}
                    </p>
                  )}
                </div>

                <div className="flex items-center gap-4 text-xs text-slate-300 font-semibold flex-wrap">
                  <span>Portals: <strong className="text-white">{log.portals_synced}</strong></span>
                  <span>Fetched: <strong className="text-white">{log.jobs_fetched}</strong></span>
                  <span>New in DB: <strong className="text-emerald-300">{log.new_jobs_persisted}</strong></span>
                  <span>Alerts: <strong className="text-amber-300">{log.alerts_generated}</strong></span>
                </div>
              </div>
            ))
          )}
        </div>
      )}
    </div>
  );
}
