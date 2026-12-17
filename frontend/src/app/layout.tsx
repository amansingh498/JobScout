import type { Metadata } from "next";
import Link from "next/link";
import { AlertBell } from "@/components/alert-bell";
import { AuthMenu } from "@/components/auth-menu";
import { Database, Search } from "lucide-react";
import "./globals.css";

export const metadata: Metadata = {
  title: "JobScout — Multi-Portal Autonomous Job Research Agent",
  description: "Discovers sector-wise jobs across 11 portals, persists intelligence in PostgreSQL/SQLite, verifies missing info, and ranks listings.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" className="dark">
      <body className="antialiased selection:bg-blue-600 selection:text-white bg-[#07090e] text-slate-100 min-h-screen flex flex-col relative">
        <div className="bg-mesh-glow" />

        <header className="border-b border-slate-800/60 bg-slate-950/80 backdrop-blur-xl sticky top-0 z-50">
          <div className="max-w-7xl mx-auto px-3 sm:px-6 lg:px-8 min-h-16 py-2 flex items-center justify-between gap-2">
            <Link href="/" className="flex items-center gap-2.5 sm:gap-3 group min-w-0">
              <div className="relative flex-shrink-0">
                <div className="w-9 h-9 sm:w-10 sm:h-10 rounded-xl bg-gradient-to-tr from-blue-600 via-indigo-600 to-purple-600 flex items-center justify-center text-white font-black text-sm sm:text-base shadow-lg shadow-blue-500/25 group-hover:scale-105 transition-all duration-300">
                  JS
                </div>
                <div className="absolute -bottom-0.5 -right-0.5 w-2.5 h-2.5 sm:w-3 sm:h-3 bg-emerald-500 border-2 border-slate-950 rounded-full animate-pulse-dot" />
              </div>
              <div className="flex flex-col min-w-0">
                <span className="font-bold text-base sm:text-lg text-slate-100 tracking-tight flex items-center gap-2">
                  JobScout
                  <span className="hidden sm:inline-block text-[10px] uppercase font-extrabold tracking-wider px-2 py-0.5 rounded-md bg-blue-500/10 text-blue-400 border border-blue-500/20 whitespace-nowrap">
                    11 Portals
                  </span>
                </span>
                <span className="hidden md:block text-[11px] text-slate-400 -mt-0.5 truncate">
                  Sector-Wise Autonomous Research
                </span>
              </div>
            </Link>

            <nav className="flex items-center gap-1.5 sm:gap-2.5 text-sm font-medium flex-shrink-0">
              <AlertBell />
              <Link
                href="/explorer"
                className="px-2.5 sm:px-3.5 py-2 rounded-xl text-xs font-semibold text-slate-200 bg-slate-900 hover:bg-slate-800 border border-slate-700/80 transition-colors flex items-center gap-1.5 whitespace-nowrap"
                title="Persistent Job Database & History"
              >
                <Database className="w-3.5 h-3.5 text-emerald-400 sm:hidden" />
                <span className="hidden sm:inline">DB Explorer</span>
                <span className="sm:hidden">DB</span>
              </Link>
              <Link
                href="/search"
                className="px-3 sm:px-4 py-2 rounded-xl text-xs font-semibold text-white bg-blue-600 hover:bg-blue-500 shadow-md shadow-blue-500/20 transition-all flex items-center gap-1.5 cursor-pointer whitespace-nowrap"
              >
                <Search className="w-3.5 h-3.5 sm:hidden" />
                <span className="hidden sm:inline">New Search</span>
                <span className="sm:hidden">Search</span>
              </Link>
              <AuthMenu />
              <a
                href="https://github.com/amansingh498/JobScout"
                target="_blank"
                rel="noreferrer"
                className="hidden lg:inline-block text-xs text-slate-400 hover:text-slate-200 border border-slate-800/80 px-3 py-2 rounded-xl hover:bg-slate-800/50 transition-colors whitespace-nowrap"
              >
                GitHub
              </a>
            </nav>
          </div>
        </header>

        <main className="flex-1 max-w-7xl w-full mx-auto px-4 sm:px-6 lg:px-8 py-8 relative z-10">
          {children}
        </main>
      </body>
    </html>
  );
}
