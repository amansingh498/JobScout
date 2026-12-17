'use client';

import React, { useState, useRef, useEffect } from 'react';
import { useRouter } from 'next/navigation';
import { UserPreferences, ResumeParseResult, PortalInfo, SectorInfo } from '@/types/job';
import {
  createSearch,
  uploadAndParseResume,
  getPortals,
  getSectors,
  getStoredToken,
  promptAuthModal,
} from '@/lib/api';
import {
  Sparkles, X, DollarSign, MapPin, Briefcase, Code, Upload,
  FileText, CheckCircle2, AlertCircle, Loader2, Trash2, FileCheck,
  Globe2, Layers, Database
} from 'lucide-react';

const STORAGE_KEY = 'jobscout_saved_resume_v1';

const FALLBACK_SECTORS = [
  'All Sectors', 'Software & IT', 'AI & Data Science', 'Product & Design',
  'Finance & FinTech', 'Marketing & Growth', 'Sales & Business Dev',
  'Operations & Supply Chain', 'Healthcare & Biotech', 'HR & People',
  'Legal & Compliance', 'Education & EdTech', 'Core Engineering',
];

export function PreferenceForm() {
  const router = useRouter();
  const fileInputRef = useRef<HTMLInputElement>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [isAuthenticated, setIsAuthenticated] = useState(true);

  // Resume state
  const [resumeFileName, setResumeFileName] = useState<string | null>(null);
  const [resumeText, setResumeText] = useState<string | null>(null);
  const [resumeSkills, setResumeSkills] = useState<string[]>([]);
  const [isUploadingResume, setIsUploadingResume] = useState(false);
  const [isSavedInStorage, setIsSavedInStorage] = useState(false);

  // Portals & Sectors loaded from DB
  const [availablePortals, setAvailablePortals] = useState<PortalInfo[]>([]);
  const [selectedPortals, setSelectedPortals] = useState<string[]>([]);
  const [sectors, setSectors] = useState<SectorInfo[]>([]);
  const [sector, setSector] = useState<string>('All Sectors');
  const [excludeSeen, setExcludeSeen] = useState<boolean>(false);

  // Form states
  const [targetRoles, setTargetRoles] = useState<string[]>(['Software Engineer']);
  const [roleInput, setRoleInput] = useState('');

  const [skills, setSkills] = useState<string[]>(['Python', 'React', 'TypeScript']);
  const [skillInput, setSkillInput] = useState('');

  const [locations, setLocations] = useState<string[]>(['Remote', 'Bangalore']);
  const [locationInput, setLocationInput] = useState('');

  const [minStipend, setMinStipend] = useState<number | ''>('');
  const [minSalary, setMinSalary] = useState<number | ''>('');
  const [employmentType, setEmploymentType] = useState('Any');
  const [remoteAllowed, setRemoteAllowed] = useState(true);

  useEffect(() => {
    setIsAuthenticated(Boolean(getStoredToken()));
    const onAuth = () => {
      setIsAuthenticated(Boolean(getStoredToken()));
      setError((prev) => (prev?.toLowerCase().includes('sign in') || prev?.toLowerCase().includes('authentication') ? null : prev));
    };
    window.addEventListener('jobscout:auth-changed', onAuth);

    getPortals()
      .then((list) => {
        setAvailablePortals(list);
        setSelectedPortals(list.filter((p) => p.enabled).map((p) => p.portal_id));
      })
      .catch(() => {});

    getSectors()
      .then((list) => setSectors(list))
      .catch(() => {});

    try {
      const saved = localStorage.getItem(STORAGE_KEY);
      if (saved) {
        const data = JSON.parse(saved);
        if (data.filename && data.skills) {
          setResumeFileName(data.filename);
          setResumeText(data.resume_text || '');
          setResumeSkills(data.skills || []);
          setIsSavedInStorage(true);
          if (data.skills?.length > 0) {
            setSkills((prev) => Array.from(new Set([...prev, ...data.skills])));
          }
          if (data.suggested_roles?.length > 0) {
            setTargetRoles(data.suggested_roles);
          }
        }
      }
    } catch (e) {
      console.warn('Failed to load saved resume:', e);
    }

    return () => window.removeEventListener('jobscout:auth-changed', onAuth);
  }, []);

  const handleResumeUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;

    setResumeFileName(file.name);
    setIsUploadingResume(true);
    setError(null);

    try {
      const parsed: ResumeParseResult = await uploadAndParseResume(file);
      setResumeText(parsed.resume_text);
      setResumeSkills(parsed.skills);
      setIsSavedInStorage(true);
      setSkills(Array.from(new Set([...skills, ...parsed.skills])));
      if (parsed.suggested_roles?.length > 0) {
        setTargetRoles(parsed.suggested_roles);
      }

      try {
        localStorage.setItem(
          STORAGE_KEY,
          JSON.stringify({
            filename: file.name,
            resume_text: parsed.resume_text,
            skills: parsed.skills,
            suggested_roles: parsed.suggested_roles,
            saved_at: new Date().toISOString(),
          })
        );
      } catch (saveErr) {
        console.warn('Could not save to localStorage:', saveErr);
      }
    } catch (err: any) {
      setError(err.message || 'Failed to parse resume file');
    } finally {
      setIsUploadingResume(false);
    }
  };

  const handleRemoveResume = () => {
    try {
      localStorage.removeItem(STORAGE_KEY);
    } catch {}
    setResumeFileName(null);
    setResumeText(null);
    setResumeSkills([]);
    setIsSavedInStorage(false);
    if (fileInputRef.current) fileInputRef.current.value = '';
  };

  const togglePortalSelection = (portalId: string) => {
    setSelectedPortals((prev) =>
      prev.includes(portalId) ? prev.filter((id) => id !== portalId) : [...prev, portalId]
    );
  };

  const applyPreset = (preset: {
    sector: string;
    roles: string[];
    skills: string[];
    locations: string[];
    stipend: number | '';
    type: string;
    remote: boolean;
  }) => {
    setSector(preset.sector);
    setTargetRoles(preset.roles);
    setSkills(preset.skills);
    setLocations(preset.locations);
    setMinStipend(preset.stipend);
    setEmploymentType(preset.type);
    setRemoteAllowed(preset.remote);
  };

  const addTag = (
    input: string,
    setInput: React.Dispatch<React.SetStateAction<string>>,
    list: string[],
    setList: React.Dispatch<React.SetStateAction<string[]>>
  ) => {
    if (!input.trim()) return;
    if (!list.includes(input.trim())) {
      setList([...list, input.trim()]);
    }
    setInput('');
  };

  const removeTag = (tag: string, list: string[], setList: React.Dispatch<React.SetStateAction<string[]>>) => {
    setList(list.filter((t) => t !== tag));
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);

    const prefs: UserPreferences = {
      target_roles: targetRoles.length > 0 ? targetRoles : roleInput ? [roleInput] : ['Software Engineer'],
      sector,
      portals: selectedPortals,
      exclude_seen: excludeSeen,
      min_stipend: minStipend === '' ? null : Number(minStipend),
      min_salary: minSalary === '' ? null : Number(minSalary),
      preferred_locations: locations,
      remote_allowed: remoteAllowed,
      skills,
      employment_type: employmentType,
      resume_text: resumeText,
      resume_skills: resumeSkills.length > 0 ? resumeSkills : skills,
      resume_filename: resumeFileName,
    };

    try {
      const response = await createSearch(prefs);
      router.push(`/processing/${response.search_id}`);
    } catch (err: any) {
      setError(err.message || 'Failed to dispatch agent search');
      setLoading(false);
    }
  };

  const sectorOptions = sectors.length > 0 ? sectors.map((s) => s.name) : FALLBACK_SECTORS;

  return (
    <form onSubmit={handleSubmit} className="glass-card rounded-2xl p-6 sm:p-8 space-y-6 shadow-2xl border border-slate-700/80">
      {!isAuthenticated && (
        <div className="p-4 rounded-xl bg-blue-500/15 border border-blue-400/40 text-blue-100 text-xs sm:text-sm flex items-center justify-between flex-wrap gap-3">
          <span>Sign in (or use the 1-click Demo Account) to run searches and upload resumes.</span>
          <button
            type="button"
            onClick={() => promptAuthModal()}
            className="px-3.5 py-1.5 rounded-lg bg-blue-600 hover:bg-blue-500 text-white text-xs font-bold cursor-pointer"
          >
            Sign In / Demo
          </button>
        </div>
      )}

      {error && (
        <div className="p-4 rounded-xl bg-red-500/15 border border-red-500/30 text-red-300 text-sm flex items-center gap-2">
          <AlertCircle className="w-4 h-4 flex-shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {/* Resume Upload & ATS Matcher Card */}
      <div className="p-5 rounded-2xl bg-gradient-to-br from-indigo-950/70 via-slate-900 to-slate-900 border border-indigo-500/40 space-y-3 shadow-lg">
        <div className="flex items-center justify-between flex-wrap gap-3">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-indigo-500/20 border border-indigo-400/40 flex items-center justify-center text-indigo-300 shadow-inner">
              {isSavedInStorage ? <FileCheck className="w-5 h-5 text-emerald-400" /> : <FileText className="w-5 h-5" />}
            </div>
            <div>
              <div className="flex items-center gap-2 flex-wrap">
                <span className="text-sm font-bold text-white">
                  {resumeFileName ? `Resume: ${resumeFileName}` : 'Candidate Resume Profile (PDF / TXT)'}
                </span>
                {isSavedInStorage && (
                  <span className="text-[10px] px-2 py-0.5 rounded bg-emerald-500/20 text-emerald-300 border border-emerald-500/30 font-bold flex items-center gap-1">
                    <CheckCircle2 className="w-3 h-3" /> Saved in Profile
                  </span>
                )}
              </div>
              <p className="text-xs text-slate-300 mt-0.5">
                {isSavedInStorage
                  ? 'Resume skills are synced for ATS scoring and pitch generation.'
                  : 'Upload your resume to auto-extract skills and score skill gaps across every portal.'}
              </p>
            </div>
          </div>

          <input
            type="file"
            ref={fileInputRef}
            onChange={handleResumeUpload}
            accept=".pdf,.txt,.md"
            className="hidden"
          />

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => fileInputRef.current?.click()}
              disabled={isUploadingResume}
              className="px-3.5 py-2 rounded-xl bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-bold flex items-center gap-1.5 transition-all cursor-pointer shadow-md disabled:opacity-50"
            >
              {isUploadingResume ? (
                <>
                  <Loader2 className="w-4 h-4 animate-spin" />
                  Extracting...
                </>
              ) : (
                <>
                  <Upload className="w-3.5 h-3.5" />
                  {resumeFileName ? 'Replace Resume' : 'Upload Resume'}
                </>
              )}
            </button>

            {resumeFileName && (
              <button
                type="button"
                onClick={handleRemoveResume}
                className="px-3 py-2 rounded-xl bg-rose-500/20 hover:bg-rose-500/30 text-rose-300 hover:text-white border border-rose-500/30 text-xs font-bold flex items-center gap-1.5 transition-all cursor-pointer shadow-sm"
              >
                <Trash2 className="w-3.5 h-3.5" />
                <span>Remove</span>
              </button>
            )}
          </div>
        </div>

        {resumeSkills.length > 0 && (
          <div className="space-y-2 pt-2 border-t border-indigo-800/50">
            <span className="text-[11px] font-bold text-slate-300 uppercase tracking-wider flex items-center gap-1.5">
              <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400" />
              Extracted Skills ({resumeSkills.length}):
            </span>
            <div className="flex flex-wrap gap-1.5 max-h-24 overflow-y-auto pr-1">
              {resumeSkills.map((sk, idx) => (
                <span key={idx} className="px-2.5 py-0.5 rounded-md text-xs font-semibold bg-indigo-500/20 text-indigo-200 border border-indigo-400/30">
                  ✓ {sk}
                </span>
              ))}
            </div>
          </div>
        )}
      </div>

      {/* Multi-Sector Quick Presets */}
      <div className="space-y-3 p-4 rounded-xl bg-slate-900/90 border border-slate-700 shadow-sm">
        <span className="text-xs font-bold text-slate-300 uppercase tracking-wider block flex items-center gap-1.5">
          <Sparkles className="w-4 h-4 text-blue-400" />
          Sector Quick-Launch Presets:
        </span>
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => applyPreset({
              sector: 'Software & IT',
              roles: ['Full Stack Engineer', 'Backend Developer'],
              skills: ['React', 'TypeScript', 'Python', 'Node.js'],
              locations: ['Remote', 'Bangalore'],
              stipend: '',
              type: 'Any',
              remote: true,
            })}
            className="px-3 py-1.5 rounded-lg text-xs font-bold bg-blue-500/20 hover:bg-blue-500/30 text-blue-200 border border-blue-400/40 cursor-pointer"
          >
            ⚡ Software &amp; IT
          </button>

          <button
            type="button"
            onClick={() => applyPreset({
              sector: 'AI & Data Science',
              roles: ['AI Engineer', 'Machine Learning Scientist', 'Data Analyst'],
              skills: ['Python', 'PyTorch', 'LLM', 'SQL'],
              locations: ['Remote', 'Bangalore'],
              stipend: '',
              type: 'Any',
              remote: true,
            })}
            className="px-3 py-1.5 rounded-lg text-xs font-bold bg-indigo-500/20 hover:bg-indigo-500/30 text-indigo-200 border border-indigo-400/40 cursor-pointer"
          >
            🤖 AI &amp; Data Science
          </button>

          <button
            type="button"
            onClick={() => applyPreset({
              sector: 'Finance & FinTech',
              roles: ['Financial Analyst', 'Risk Analyst'],
              skills: ['SQL', 'Financial Modeling', 'Python', 'Excel'],
              locations: ['Remote', 'Mumbai', 'New York'],
              stipend: '',
              type: 'Full-time',
              remote: true,
            })}
            className="px-3 py-1.5 rounded-lg text-xs font-bold bg-emerald-500/20 hover:bg-emerald-500/30 text-emerald-200 border border-emerald-400/40 cursor-pointer"
          >
            💹 Finance &amp; FinTech
          </button>

          <button
            type="button"
            onClick={() => applyPreset({
              sector: 'Product & Design',
              roles: ['Product Designer', 'Product Manager'],
              skills: ['Figma', 'UI/UX', 'User Research', 'Product Strategy'],
              locations: ['Remote'],
              stipend: '',
              type: 'Full-time',
              remote: true,
            })}
            className="px-3 py-1.5 rounded-lg text-xs font-bold bg-purple-500/20 hover:bg-purple-500/30 text-purple-200 border border-purple-400/40 cursor-pointer"
          >
            🎨 Product &amp; Design
          </button>

          <button
            type="button"
            onClick={() => applyPreset({
              sector: 'Marketing & Growth',
              roles: ['Growth Marketing Manager', 'SEO Specialist'],
              skills: ['SEO', 'Performance Marketing', 'Analytics', 'Content'],
              locations: ['Remote'],
              stipend: '',
              type: 'Full-time',
              remote: true,
            })}
            className="px-3 py-1.5 rounded-lg text-xs font-bold bg-amber-500/20 hover:bg-amber-500/30 text-amber-200 border border-amber-400/40 cursor-pointer"
          >
            📣 Marketing &amp; Growth
          </button>

          <button
            type="button"
            onClick={() => applyPreset({
              sector: 'Healthcare & Biotech',
              roles: ['Bioinformatics Analyst', 'Clinical Data Engineer'],
              skills: ['Python', 'Bioinformatics', 'SQL', 'Clinical Data'],
              locations: ['Remote'],
              stipend: '',
              type: 'Full-time',
              remote: true,
            })}
            className="px-3 py-1.5 rounded-lg text-xs font-bold bg-rose-500/20 hover:bg-rose-500/30 text-rose-200 border border-rose-400/40 cursor-pointer"
          >
            🧬 Healthcare &amp; Biotech
          </button>
        </div>
      </div>

      {/* Industry Sector & Freshness Controls */}
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
        <div>
          <label className="block text-sm font-bold text-slate-100 mb-2 flex items-center gap-2">
            <Layers className="w-4 h-4 text-purple-400" /> Target Industry Sector
          </label>
          <select
            value={sector}
            onChange={(e) => setSector(e.target.value)}
            className="w-full bg-slate-900 border border-slate-700 rounded-xl px-4 py-3 text-sm font-semibold text-white focus:outline-none focus:border-blue-400"
          >
            {sectorOptions.map((secName) => (
              <option key={secName} value={secName} className="bg-slate-900 text-white">
                {secName}
              </option>
            ))}
          </select>
        </div>

        <div>
          <label className="block text-sm font-bold text-slate-100 mb-2 flex items-center gap-2">
            <Database className="w-4 h-4 text-emerald-400" /> Persistent DB Deduplication
          </label>
          <div className="flex items-center gap-3 h-[46px] px-4 bg-slate-900 border border-slate-700 rounded-xl">
            <label className="relative inline-flex items-center cursor-pointer">
              <input
                type="checkbox"
                checked={excludeSeen}
                onChange={(e) => setExcludeSeen(e.target.checked)}
                className="sr-only peer"
              />
              <div className="w-11 h-6 bg-slate-800 rounded-full peer peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:border-slate-300 after:border after:rounded-full after:h-5 after:w-5 after:transition-all peer-checked:bg-emerald-600"></div>
              <span className="ml-3 text-xs sm:text-sm font-semibold text-slate-200">
                Prioritize Unseen Jobs Only
              </span>
            </label>
          </div>
        </div>
      </div>

      {/* 10 Job Portals Selector */}
      {availablePortals.length > 0 && (
        <div className="space-y-3 p-4 rounded-xl bg-slate-900/90 border border-slate-700 shadow-sm">
          <div className="flex items-center justify-between flex-wrap gap-2">
            <span className="text-xs font-bold text-slate-200 uppercase tracking-wider flex items-center gap-1.5">
              <Globe2 className="w-4 h-4 text-blue-400" />
              Job Portals to Query ({selectedPortals.length}/{availablePortals.length} Selected)
            </span>
            <div className="flex items-center gap-2 text-xs">
              <button
                type="button"
                onClick={() => setSelectedPortals(availablePortals.map((p) => p.portal_id))}
                className="text-blue-400 hover:text-blue-300 font-semibold cursor-pointer"
              >
                Select All
              </button>
              <span className="text-slate-600">|</span>
              <button
                type="button"
                onClick={() => setSelectedPortals([])}
                className="text-slate-400 hover:text-slate-200 font-semibold cursor-pointer"
              >
                Clear
              </button>
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2">
            {availablePortals.map((p) => {
              const checked = selectedPortals.includes(p.portal_id);
              return (
                <button
                  key={p.portal_id}
                  type="button"
                  onClick={() => togglePortalSelection(p.portal_id)}
                  className={`text-left px-3 py-2 rounded-xl border text-xs transition-all cursor-pointer flex items-center justify-between gap-2 ${
                    checked
                      ? 'bg-blue-600/20 border-blue-500/50 text-blue-100 font-semibold'
                      : 'bg-slate-950/60 border-slate-800 text-slate-400 hover:border-slate-700'
                  }`}
                >
                  <div className="truncate">
                    <div className="truncate">{p.name}</div>
                    <div className="text-[10px] text-slate-400 font-normal">
                      {p.category.replace('_', ' ')} • {p.total_jobs_fetched} stored
                    </div>
                  </div>
                  <span className={`w-2.5 h-2.5 rounded-full flex-shrink-0 ${checked ? 'bg-emerald-400' : 'bg-slate-700'}`} />
                </button>
              );
            })}
          </div>
        </div>
      )}

      {/* Target Roles */}
      <div>
        <label className="block text-sm font-bold text-slate-100 mb-2 flex items-center gap-2">
          <Briefcase className="w-4 h-4 text-blue-400" /> Target Roles &amp; Keywords
        </label>
        <div className="flex flex-wrap gap-2 p-3 rounded-xl bg-slate-900 border border-slate-700 focus-within:border-blue-400 transition-colors shadow-inner">
          {targetRoles.map((role) => (
            <span key={role} className="inline-flex items-center gap-1.5 px-3 py-1 rounded-lg bg-blue-600/30 border border-blue-400/50 text-blue-100 text-sm font-bold shadow-sm">
              {role}
              <button type="button" onClick={() => removeTag(role, targetRoles, setTargetRoles)} className="hover:text-rose-300">
                <X className="w-4 h-4" />
              </button>
            </span>
          ))}
          <input
            type="text"
            placeholder="Type role & press Enter..."
            value={roleInput}
            onChange={(e) => setRoleInput(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter') {
                e.preventDefault();
                addTag(roleInput, setRoleInput, targetRoles, setTargetRoles);
              }
            }}
            className="bg-transparent text-sm focus:outline-none flex-1 min-w-[180px] text-white placeholder-slate-400 font-medium"
          />
        </div>
      </div>

      {/* Employment Type & Remote */}
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
        <div>
          <label className="block text-sm font-bold text-slate-100 mb-2">Employment Type</label>
          <select
            value={employmentType}
            onChange={(e) => setEmploymentType(e.target.value)}
            className="w-full bg-slate-900 border border-slate-700 rounded-xl px-4 py-3 text-sm font-semibold text-white focus:outline-none focus:border-blue-400"
          >
            <option value="Any" className="bg-slate-900 text-white">Any (Full-time, Intern, Contract)</option>
            <option value="Full-time" className="bg-slate-900 text-white">Full-time</option>
            <option value="Internship" className="bg-slate-900 text-white">Internship</option>
            <option value="Contract" className="bg-slate-900 text-white">Contract</option>
          </select>
        </div>

        <div>
          <label className="block text-sm font-bold text-slate-100 mb-2">Work Mode Preference</label>
          <div className="flex items-center gap-3 h-[46px] px-4 bg-slate-900 border border-slate-700 rounded-xl">
            <label className="relative inline-flex items-center cursor-pointer">
              <input
                type="checkbox"
                checked={remoteAllowed}
                onChange={(e) => setRemoteAllowed(e.target.checked)}
                className="sr-only peer"
              />
              <div className="w-11 h-6 bg-slate-800 rounded-full peer peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:border-slate-300 after:border after:rounded-full after:h-5 after:w-5 after:transition-all peer-checked:bg-blue-600"></div>
              <span className="ml-3 text-sm font-semibold text-slate-200">Allow / Prioritize Remote</span>
            </label>
          </div>
        </div>
      </div>

      {/* Compensation requirements */}
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
        <div>
          <label className="block text-sm font-bold text-slate-100 mb-2 flex items-center gap-2">
            <DollarSign className="w-4 h-4 text-emerald-400" /> Min Monthly Stipend (₹ - optional)
          </label>
          <input
            type="number"
            placeholder="e.g. 50000"
            value={minStipend}
            onChange={(e) => setMinStipend(e.target.value === '' ? '' : Number(e.target.value))}
            className="w-full bg-slate-900 border border-slate-700 rounded-xl px-4 py-3 text-sm font-semibold text-white focus:outline-none focus:border-blue-400 placeholder-slate-400"
          />
        </div>

        <div>
          <label className="block text-sm font-bold text-slate-100 mb-2 flex items-center gap-2">
            <DollarSign className="w-4 h-4 text-emerald-400" /> Min Annual Salary (optional)
          </label>
          <input
            type="number"
            placeholder="e.g. 1200000"
            value={minSalary}
            onChange={(e) => setMinSalary(e.target.value === '' ? '' : Number(e.target.value))}
            className="w-full bg-slate-900 border border-slate-700 rounded-xl px-4 py-3 text-sm font-semibold text-white focus:outline-none focus:border-blue-400 placeholder-slate-400"
          />
        </div>
      </div>

      {/* Locations */}
      <div>
        <label className="block text-sm font-bold text-slate-100 mb-2 flex items-center gap-2">
          <MapPin className="w-4 h-4 text-rose-400" /> Preferred Locations
        </label>
        <div className="flex flex-wrap gap-2 p-3 rounded-xl bg-slate-900 border border-slate-700 focus-within:border-blue-400 transition-colors shadow-inner">
          {locations.map((loc) => (
            <span key={loc} className="inline-flex items-center gap-1.5 px-3 py-1 rounded-lg bg-rose-500/20 border border-rose-400/40 text-rose-100 text-sm font-bold shadow-sm">
              {loc}
              <button type="button" onClick={() => removeTag(loc, locations, setLocations)} className="hover:text-white">
                <X className="w-4 h-4" />
              </button>
            </span>
          ))}
          <input
            type="text"
            placeholder="Type city (e.g. Remote, Bangalore, New York) & press Enter..."
            value={locationInput}
            onChange={(e) => setLocationInput(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter') {
                e.preventDefault();
                addTag(locationInput, setLocationInput, locations, setLocations);
              }
            }}
            className="bg-transparent text-sm focus:outline-none flex-1 min-w-[180px] text-white placeholder-slate-400 font-medium"
          />
        </div>
      </div>

      {/* Skills */}
      <div>
        <label className="block text-sm font-bold text-slate-100 mb-2 flex items-center gap-2">
          <Code className="w-4 h-4 text-amber-400" /> Skills &amp; Technologies
        </label>
        <div className="flex flex-wrap gap-2 p-3 rounded-xl bg-slate-900 border border-slate-700 focus-within:border-blue-400 transition-colors shadow-inner">
          {skills.map((s) => (
            <span key={s} className="inline-flex items-center gap-1.5 px-3 py-1 rounded-lg bg-amber-500/20 border border-amber-400/40 text-amber-100 text-sm font-bold shadow-sm">
              {s}
              <button type="button" onClick={() => removeTag(s, skills, setSkills)} className="hover:text-white">
                <X className="w-4 h-4" />
              </button>
            </span>
          ))}
          <input
            type="text"
            placeholder="Type skill & press Enter..."
            value={skillInput}
            onChange={(e) => setSkillInput(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter') {
                e.preventDefault();
                addTag(skillInput, setSkillInput, skills, setSkills);
              }
            }}
            className="bg-transparent text-sm focus:outline-none flex-1 min-w-[180px] text-white placeholder-slate-400 font-medium"
          />
        </div>
      </div>

      <button
        type="submit"
        disabled={loading}
        className="w-full py-4 px-6 rounded-xl font-bold text-white bg-gradient-to-r from-blue-600 via-indigo-600 to-purple-600 hover:from-blue-500 hover:to-indigo-500 shadow-lg shadow-blue-500/30 flex items-center justify-center gap-2 text-base transition-all disabled:opacity-50 disabled:cursor-not-allowed group cursor-pointer"
      >
        {loading ? (
          <div className="flex items-center gap-2">
            <div className="w-5 h-5 border-2 border-white/30 border-t-white rounded-full animate-spin" />
            <span>Dispatching Multi-Portal Agent...</span>
          </div>
        ) : (
          <>
            <Sparkles className="w-5 h-5 group-hover:rotate-12 transition-transform" />
            <span>Search {selectedPortals.length || 'All'} Portals &amp; Persist Results</span>
          </>
        )}
      </button>
    </form>
  );
}
