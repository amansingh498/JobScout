'use client';

import React, { useEffect, useState } from 'react';
import { Job } from '@/types/job';
import { saveJobStatus, unsaveJob } from '@/lib/api';
import { ScoreBreakdown } from './score-breakdown';
import { ResearchEvidenceList } from './research-evidence-list';
import { GhostJobBadge, GhostJobAuditPanel } from './ghost-job-audit';
import { ActionCenter } from './action-center';
import {
  Building2, MapPin, DollarSign, Briefcase, ChevronDown, ChevronUp,
  ExternalLink, AlertTriangle, CheckCircle2, Sparkles, Award,
  Globe2, Layers, Bookmark, BookmarkCheck
} from 'lucide-react';

interface JobCardProps {
  job: Job;
  rank: number;
  onStatusChanged?: (jobId: string, status: string | null) => void;
}

const CURRENCY_SYMBOLS: Record<string, string> = {
  INR: '₹',
  USD: '$',
  EUR: '€',
  GBP: '£',
};

export function JobCard({ job, rank, onStatusChanged }: JobCardProps) {
  const [expanded, setExpanded] = useState(false);
  const [savedStatus, setSavedStatus] = useState<string | null>(job.saved_status || null);
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);

  useEffect(() => {
    setSavedStatus(job.saved_status || null);
  }, [job.saved_status]);

  const sym = CURRENCY_SYMBOLS[(job.currency || 'INR').toUpperCase()] || `${job.currency} `;

  const formatCompensation = () => {
    if (job.stipend_min || job.stipend_max) {
      const val = job.stipend_min || job.stipend_max;
      return `${sym}${val?.toLocaleString()} / mo`;
    }
    if (job.salary_min || job.salary_max) {
      const min = job.salary_min?.toLocaleString();
      const max = job.salary_max?.toLocaleString();
      return max && max !== min ? `${sym}${min} - ${sym}${max} / yr` : `${sym}${min} / yr`;
    }
    return 'Undisclosed';
  };

  const getScoreColor = (score?: number | null) => {
    if (!score) return 'text-slate-300 border-slate-600 bg-slate-800/80';
    if (score >= 80) return 'text-emerald-300 border-emerald-500/50 bg-emerald-500/15 shadow-sm shadow-emerald-500/10';
    if (score >= 60) return 'text-blue-300 border-blue-500/50 bg-blue-500/15 shadow-sm shadow-blue-500/10';
    if (score >= 40) return 'text-amber-300 border-amber-500/50 bg-amber-500/15 shadow-sm shadow-amber-500/10';
    return 'text-rose-300 border-rose-500/50 bg-rose-500/15 shadow-sm shadow-rose-500/10';
  };

  const handleToggleSave = async () => {
    setSaving(true);
    setSaveError(null);
    try {
      if (savedStatus) {
        await unsaveJob(job.id);
        setSavedStatus(null);
        onStatusChanged?.(job.id, null);
      } else {
        await saveJobStatus(job.id, 'saved');
        setSavedStatus('saved');
        onStatusChanged?.(job.id, 'saved');
      }
    } catch (e: any) {
      setSaveError(e?.message || 'Sign in required to save jobs');
    } finally {
      setSaving(false);
    }
  };

  const handleStatusSelect = async (newStatus: string) => {
    setSaving(true);
    setSaveError(null);
    try {
      await saveJobStatus(job.id, newStatus);
      setSavedStatus(newStatus);
      onStatusChanged?.(job.id, newStatus);
    } catch (e: any) {
      setSaveError(e?.message || 'Sign in required to update job status');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="glass-card glass-card-hover rounded-2xl p-5 sm:p-6 space-y-4 relative overflow-hidden border border-slate-700/60 shadow-xl">
      {/* Top Banner */}
      <div className="flex items-start justify-between gap-4 flex-wrap">
        <div className="flex items-start gap-3">
          <div className="w-9 h-9 rounded-xl bg-blue-600/30 border border-blue-400/40 flex items-center justify-center text-blue-200 font-bold text-sm shadow-inner flex-shrink-0 mt-0.5">
            #{rank}
          </div>
          <div className="space-y-1 min-w-0">
            <h3 className="text-lg sm:text-xl font-bold text-white tracking-tight break-words">
              {job.title}
            </h3>
            <div className="flex items-center gap-2 flex-wrap text-xs sm:text-sm font-semibold text-slate-300">
              <span className="flex items-center gap-1.5">
                <Building2 className="w-4 h-4 text-blue-400" />
                {job.company}
              </span>
              {job.portal_name && (
                <span className="px-2 py-0.5 rounded-md bg-slate-800 border border-slate-700 text-[11px] text-cyan-300 flex items-center gap-1">
                  <Globe2 className="w-3 h-3" /> {job.portal_name}
                </span>
              )}
              {job.sector && (
                <span className="px-2 py-0.5 rounded-md bg-purple-500/15 border border-purple-500/30 text-[11px] text-purple-200 flex items-center gap-1">
                  <Layers className="w-3 h-3" /> {job.sector}
                </span>
              )}
              {job.is_new !== false && (job.seen_count || 1) <= 1 ? (
                <span className="px-2 py-0.5 rounded-md bg-emerald-500/20 border border-emerald-500/40 text-[10px] font-bold uppercase text-emerald-300">
                  New in DB
                </span>
              ) : (
                <span className="px-2 py-0.5 rounded-md bg-slate-800 border border-slate-700 text-[10px] text-slate-300">
                  Seen {job.seen_count}x
                </span>
              )}
            </div>
          </div>
        </div>

        {/* Action badges */}
        <div className="flex items-center gap-2 flex-wrap">
          <GhostJobBadge audit={job.ghost_audit} />

          {job.resume_match_score !== undefined && job.resume_match_score !== null && (
            <div className="flex items-center gap-1.5 px-3 py-1.5 rounded-xl border border-indigo-500/40 bg-indigo-500/15 text-indigo-300 font-bold text-xs shadow-sm">
              <Sparkles className="w-3.5 h-3.5 text-indigo-400" />
              <span>{Math.round(job.resume_match_score)}% Resume Fit</span>
            </div>
          )}

          {job.match_score !== undefined && job.match_score !== null && (
            <div className={`flex items-center gap-2 px-3.5 py-1.5 rounded-xl border font-bold text-sm ${getScoreColor(job.match_score)}`}>
              <Award className="w-4 h-4" />
              <span>{job.match_score}% Match</span>
            </div>
          )}
        </div>
      </div>

      {/* Highlights Grid */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 pt-1">
        <div className="p-3 rounded-xl bg-slate-900/90 border border-slate-700/70 shadow-sm">
          <span className="text-[11px] font-bold text-slate-400 uppercase tracking-wider block mb-1 flex items-center gap-1.5">
            <DollarSign className="w-3.5 h-3.5 text-emerald-400" /> Compensation
          </span>
          <span className="text-sm font-bold text-slate-100">{formatCompensation()}</span>
        </div>

        <div className="p-3 rounded-xl bg-slate-900/90 border border-slate-700/70 shadow-sm">
          <span className="text-[11px] font-bold text-slate-400 uppercase tracking-wider block mb-1 flex items-center gap-1.5">
            <MapPin className="w-3.5 h-3.5 text-rose-400" /> Location
          </span>
          <span className="text-sm font-bold text-slate-100 truncate block">{job.location || 'Undisclosed'}</span>
        </div>

        <div className="p-3 rounded-xl bg-slate-900/90 border border-slate-700/70 shadow-sm">
          <span className="text-[11px] font-bold text-slate-400 uppercase tracking-wider block mb-1 flex items-center gap-1.5">
            <Briefcase className="w-3.5 h-3.5 text-blue-400" /> Work Mode
          </span>
          <span className="text-sm font-bold text-slate-100">{job.work_mode || 'Not specified'}</span>
        </div>

        <div className="p-3 rounded-xl bg-slate-900/90 border border-slate-700/70 shadow-sm">
          <span className="text-[11px] font-bold text-slate-400 uppercase tracking-wider block mb-1 flex items-center gap-1.5">
            <Sparkles className="w-3.5 h-3.5 text-amber-400" /> Verification
          </span>
          <span className="text-sm font-bold text-slate-100">
            {job.confidence_score ? `${Math.round(job.confidence_score * 100)}% Verified` : 'Direct Portal'}
          </span>
        </div>
      </div>

      {/* Skills & Gaps */}
      {(() => {
        const cleanSkill = (s: string) => s.trim().replace(/\.$/, '');
        const isValid = (s: string) => s.length > 0 && s.length <= 32;

        const validMatched = (job.matched_skills || []).map(cleanSkill).filter(isValid);
        const validGaps = (job.missing_skills_gap || []).map(cleanSkill).filter(isValid);
        const validSkills = (job.skills || []).map(cleanSkill).filter(isValid);

        if (validMatched.length > 0 || validGaps.length > 0) {
          return (
            <div className="space-y-2 pt-1">
              {validMatched.length > 0 && (
                <div className="flex flex-wrap items-center gap-1.5">
                  <span className="text-xs font-bold text-emerald-400 uppercase tracking-wider flex items-center gap-1 mr-1">
                    <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400" /> Matched:
                  </span>
                  {validMatched.map((skill, i) => (
                    <span key={i} className="text-xs font-semibold px-2.5 py-0.5 rounded-lg bg-emerald-500/15 text-emerald-200 border border-emerald-500/30">
                      ✓ {skill}
                    </span>
                  ))}
                </div>
              )}

              {validGaps.length > 0 && (
                <div className="flex flex-wrap items-center gap-1.5">
                  <span className="text-xs font-bold text-amber-400 uppercase tracking-wider flex items-center gap-1 mr-1">
                    <AlertTriangle className="w-3.5 h-3.5 text-amber-400" /> To Prep:
                  </span>
                  {validGaps.map((skill, i) => (
                    <span key={i} className="text-xs font-semibold px-2.5 py-0.5 rounded-lg bg-amber-500/15 text-amber-200 border border-amber-500/30">
                      {skill}
                    </span>
                  ))}
                </div>
              )}
            </div>
          );
        }

        if (validSkills.length > 0) {
          return (
            <div className="flex flex-wrap items-center gap-2 pt-1">
              <span className="text-xs font-bold text-slate-400 uppercase tracking-wider mr-1">Skills:</span>
              {validSkills.map((skill, i) => (
                <span key={i} className="text-xs font-semibold px-3 py-1 rounded-lg bg-slate-800 text-slate-200 border border-slate-700">
                  {skill}
                </span>
              ))}
            </div>
          );
        }

        return null;
      })()}

      {/* Missing Fields Flag */}
      {job.missing_fields && job.missing_fields.length > 0 && (
        <div className="flex items-center gap-2.5 p-3 rounded-xl bg-amber-500/15 border border-amber-500/30 text-amber-200 text-xs font-medium">
          <AlertTriangle className="w-4 h-4 flex-shrink-0 text-amber-400" />
          <span>
            Researched undisclosed fields: <strong className="text-amber-100 capitalize">{job.missing_fields.join(', ')}</strong>
          </span>
        </div>
      )}

      {/* Actions Footer */}
      <div className="pt-3 border-t border-slate-700/80 flex items-center justify-between flex-wrap gap-2">
        <button
          onClick={() => setExpanded(!expanded)}
          className="px-3.5 py-1.5 rounded-xl bg-blue-600/20 hover:bg-blue-600/30 border border-blue-500/40 text-xs font-bold text-blue-300 hover:text-blue-200 flex items-center gap-2 transition-all cursor-pointer shadow-sm"
        >
          {expanded ? (
            <>
              Hide Action Center &amp; Evidence <ChevronUp className="w-4 h-4" />
            </>
          ) : (
            <>
              <Sparkles className="w-3.5 h-3.5 text-blue-400" />
              Action Center &amp; Evidence ({job.research_results?.length || 0} Sources) <ChevronDown className="w-4 h-4" />
            </>
          )}
        </button>

        <div className="flex items-center gap-2 flex-wrap">
          <button
            type="button"
            disabled={saving}
            onClick={handleToggleSave}
            className={`text-xs font-semibold flex items-center gap-1.5 px-3 py-1.5 rounded-xl border transition-colors cursor-pointer ${
              savedStatus
                ? 'bg-emerald-500/20 border-emerald-500/40 text-emerald-200'
                : 'bg-slate-800/80 hover:bg-slate-700 border-slate-700 text-slate-300'
            }`}
          >
            {savedStatus ? <BookmarkCheck className="w-3.5 h-3.5 text-emerald-400" /> : <Bookmark className="w-3.5 h-3.5" />}
            <span>{savedStatus ? 'Saved' : 'Save Job'}</span>
          </button>

          {savedStatus && (
            <select
              value={savedStatus}
              disabled={saving}
              onChange={(e) => handleStatusSelect(e.target.value)}
              className="text-xs font-semibold bg-slate-900 border border-slate-700 rounded-xl px-2.5 py-1.5 text-slate-200 focus:outline-none focus:border-blue-400"
            >
              <option value="saved">Status: Saved</option>
              <option value="applied">Status: Applied</option>
              <option value="interviewing">Status: Interviewing</option>
              <option value="offer">Status: Offer</option>
              <option value="rejected">Status: Rejected</option>
            </select>
          )}

          {job.source_url && (
            <a
              href={job.source_url}
              target="_blank"
              rel="noreferrer"
              className="text-xs font-semibold text-slate-300 hover:text-white flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-slate-800/80 hover:bg-slate-700 border border-slate-700 transition-colors"
            >
              Apply / Source <ExternalLink className="w-3.5 h-3.5 text-slate-400" />
            </a>
          )}
        </div>
      </div>

      {saveError && (
        <div className="text-xs text-amber-200 bg-amber-500/15 border border-amber-500/30 rounded-xl px-3 py-2">
          {saveError}
        </div>
      )}

      {/* Expanded Details */}
      {expanded && (
        <div className="space-y-4 pt-3 border-t border-slate-700/80 animate-fade-in">
          {(job.interview_blueprint || job.application_pitch) && (
            <ActionCenter
              blueprint={job.interview_blueprint}
              pitch={job.application_pitch}
              company={job.company}
              role={job.title}
            />
          )}
          {job.ghost_audit && <GhostJobAuditPanel audit={job.ghost_audit} />}
          {job.score_breakdown && (
            <ScoreBreakdown breakdown={job.score_breakdown} totalScore={job.match_score || 0} />
          )}
          <ResearchEvidenceList evidences={job.research_results || []} />
        </div>
      )}
    </div>
  );
}
