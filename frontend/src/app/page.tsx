import Link from 'next/link';
import {
  Sparkles, Search, ShieldCheck, Cpu, ArrowRight,
  CheckCircle2, BookOpen, Compass, Database, Globe2
} from 'lucide-react';

export default function HomePage() {
  return (
    <div className="space-y-20 py-8 sm:py-14">
      <section className="text-center space-y-8 max-w-4xl mx-auto">
        <div className="inline-flex items-center gap-2 px-4 py-1.5 rounded-full bg-blue-500/10 text-blue-400 text-xs font-bold tracking-wide border border-blue-500/20 shadow-lg shadow-blue-500/10">
          <Sparkles className="w-3.5 h-3.5 animate-pulse" />
          10-Portal Autonomous Job &amp; Sector Research Agent
        </div>

        <h1 className="text-4xl sm:text-6xl md:text-7xl font-black text-white tracking-tight leading-[1.08]">
          Find verified jobs. <br />
          <span className="text-gradient">10 portals, 12 sectors</span> &amp; persistent memory.
        </h1>

        <p className="text-base sm:text-lg text-slate-400 max-w-2xl mx-auto leading-relaxed font-normal">
          JobScout queries 10 live job portals and ATS boards concurrently across Software, AI/Data, Finance, Healthcare, Marketing, Design, Operations &amp; more—storing every listing persistently in a database so you track fresh openings, verify missing pay, and audit ghost jobs.
        </p>

        <div className="flex items-center justify-center gap-4 pt-2 flex-wrap">
          <Link
            href="/search"
            className="px-8 py-4 rounded-2xl font-bold text-white bg-gradient-to-r from-blue-600 via-indigo-600 to-purple-600 hover:from-blue-500 hover:to-purple-500 shadow-xl shadow-blue-500/25 flex items-center gap-2.5 text-sm transition-all hover:scale-[1.02] group cursor-pointer"
          >
            <span>Launch Multi-Portal Search</span>
            <ArrowRight className="w-4 h-4 group-hover:translate-x-1 transition-transform" />
          </Link>

          <Link
            href="/explorer"
            className="px-7 py-4 rounded-2xl font-semibold text-slate-200 bg-slate-900/90 hover:bg-slate-800 border border-slate-700 hover:text-white text-sm transition-all shadow-md flex items-center gap-2"
          >
            <Database className="w-4 h-4 text-emerald-400" />
            Browse Persistent Job DB
          </Link>

          <Link
            href="/alerts"
            className="px-6 py-4 rounded-2xl font-semibold text-amber-200 bg-amber-500/10 hover:bg-amber-500/20 border border-amber-500/30 hover:text-white text-sm transition-all shadow-md flex items-center gap-2"
          >
            <Sparkles className="w-4 h-4 text-amber-400" />
            Watchlist Alerts
          </Link>
        </div>

        <div className="pt-6 flex items-center justify-center gap-6 sm:gap-10 text-xs font-semibold text-slate-400 flex-wrap">
          <span className="flex items-center gap-1.5">
            <Globe2 className="w-4 h-4 text-blue-400" /> 10 Live Portals &amp; ATS Boards
          </span>
          <span className="flex items-center gap-1.5">
            <Database className="w-4 h-4 text-emerald-400" /> Persistent Job &amp; Evidence DB
          </span>
          <span className="flex items-center gap-1.5">
            <ShieldCheck className="w-4 h-4 text-purple-400" /> Real-Age Ghost Job Auditor
          </span>
          <span className="flex items-center gap-1.5">
            <BookOpen className="w-4 h-4 text-amber-400" /> Dynamic Interview Blueprints
          </span>
        </div>
      </section>

      <section id="pipeline" className="space-y-6 pt-6">
        <div className="text-center space-y-2 max-w-xl mx-auto">
          <h2 className="text-2xl sm:text-3xl font-bold text-white tracking-tight">The Autonomous Pipeline</h2>
          <p className="text-xs sm:text-sm text-slate-400">Everything runs concurrently across portals and persists in the database.</p>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
          <div className="glass-card glass-card-hover rounded-2xl p-6 space-y-3">
            <div className="w-10 h-10 rounded-xl bg-blue-500/10 border border-blue-500/20 flex items-center justify-center text-blue-400">
              <Search className="w-5 h-5" />
            </div>
            <h3 className="text-base font-bold text-white">10-Portal Sector Discovery</h3>
            <p className="text-xs text-slate-400 leading-relaxed">
              Queries Remotive, Jobicy, Arbeitnow, Working Nomads, RemoteOK, Himalayas, We Work Remotely, Greenhouse, Ashby, Lever &amp; web job boards by sector.
            </p>
          </div>

          <div className="glass-card glass-card-hover rounded-2xl p-6 space-y-3">
            <div className="w-10 h-10 rounded-xl bg-indigo-500/10 border border-indigo-500/20 flex items-center justify-center text-indigo-400">
              <Cpu className="w-5 h-5" />
            </div>
            <h3 className="text-base font-bold text-white">Cached Web Evidence</h3>
            <p className="text-xs text-slate-400 leading-relaxed">
              Verifies missing compensation, location &amp; work modes using DB-cached evidence with deterministic confidence tiers (Confirmed ≥ 0.95 to Low &lt; 0.45).
            </p>
          </div>

          <div className="glass-card glass-card-hover rounded-2xl p-6 space-y-3">
            <div className="w-10 h-10 rounded-xl bg-purple-500/10 border border-purple-500/20 flex items-center justify-center text-purple-400">
              <ShieldCheck className="w-5 h-5" />
            </div>
            <h3 className="text-base font-bold text-white">Persistent Ghost Audit</h3>
            <p className="text-xs text-slate-400 leading-relaxed">
              Tracks first-seen timestamps, repeat appearances across searches, ATS domains, and pay transparency to score legitimacy (0–100%).
            </p>
          </div>

          <div className="glass-card glass-card-hover rounded-2xl p-6 space-y-3">
            <div className="w-10 h-10 rounded-xl bg-emerald-500/10 border border-emerald-500/20 flex items-center justify-center text-emerald-400">
              <Compass className="w-5 h-5" />
            </div>
            <h3 className="text-base font-bold text-white">Job Explorer &amp; Action Center</h3>
            <p className="text-xs text-slate-400 leading-relaxed">
              Browse all persisted jobs by sector or portal, track Saved/Applied statuses, and generate tailored interview blueprints &amp; pitches.
            </p>
          </div>
        </div>
      </section>
    </div>
  );
}
