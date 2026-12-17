'use client';

import React, { useEffect, useState } from 'react';
import { createPortal } from 'react-dom';
import { AuthUser } from '@/types/job';
import {
  clearAuthSession,
  demoLogin,
  getStoredToken,
  getStoredUser,
  loginUser,
  registerUser,
} from '@/lib/api';
import { LogIn, LogOut, UserCheck, X, Sparkles } from 'lucide-react';

export function AuthMenu() {
  const [mounted, setMounted] = useState(false);
  const [user, setUser] = useState<AuthUser | null>(null);
  const [modalOpen, setModalOpen] = useState(false);
  const [mode, setMode] = useState<'login' | 'register'>('login');
  const [email, setEmail] = useState('');
  const [name, setName] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    setMounted(true);
    setUser(getStoredToken() ? getStoredUser() : null);

    const onAuthChanged = (e: Event) => {
      const detail = (e as CustomEvent<AuthUser | null>).detail;
      setUser(detail);
    };
    const onAuthRequired = () => {
      setError(null);
      setModalOpen(true);
    };

    window.addEventListener('jobscout:auth-changed', onAuthChanged);
    window.addEventListener('jobscout:auth-required', onAuthRequired);
    return () => {
      window.removeEventListener('jobscout:auth-changed', onAuthChanged);
      window.removeEventListener('jobscout:auth-required', onAuthRequired);
    };
  }, []);

  useEffect(() => {
    if (!modalOpen) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setModalOpen(false);
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [modalOpen]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      if (mode === 'login') {
        await loginUser(email, password);
      } else {
        await registerUser(email, name, password);
      }
      setModalOpen(false);
      setPassword('');
    } catch (err: any) {
      setError(err.message || 'Authentication failed');
    } finally {
      setSubmitting(false);
    }
  };

  const handleDemo = async () => {
    setError(null);
    setSubmitting(true);
    try {
      await demoLogin();
      setModalOpen(false);
    } catch (err: any) {
      setError(err.message || 'Demo login unavailable');
    } finally {
      setSubmitting(false);
    }
  };

  const modalContent = modalOpen ? (
    <div
      className="fixed inset-0 z-[9999] bg-black/75 backdrop-blur-sm flex items-center justify-center p-4 overflow-y-auto"
      onClick={() => setModalOpen(false)}
      role="dialog"
      aria-modal="true"
      aria-label="JobScout Authentication"
    >
      <div
        className="glass-card rounded-2xl p-6 w-full max-w-md border border-slate-700 space-y-5 shadow-2xl relative my-auto"
        onClick={(e) => e.stopPropagation()}
      >
        <button
          type="button"
          onClick={() => setModalOpen(false)}
          aria-label="Close modal"
          className="absolute right-4 top-4 text-slate-400 hover:text-white cursor-pointer p-1 rounded-lg hover:bg-slate-800/70 transition-colors"
        >
          <X className="w-5 h-5" />
        </button>

        <div className="space-y-1 pr-6">
          <h2 className="text-xl font-black text-white">
            {mode === 'login' ? 'Sign In to JobScout' : 'Create JobScout Account'}
          </h2>
          <p className="text-xs text-slate-400">
            Your searches, saved jobs, resume parsing, and watchlist alerts are isolated per account.
          </p>
        </div>

        {error && (
          <div className="p-3 rounded-xl bg-rose-500/15 border border-rose-500/30 text-rose-200 text-xs">
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-3">
          {mode === 'register' && (
            <div>
              <label className="block text-xs font-bold text-slate-300 mb-1">Full Name</label>
              <input
                type="text"
                required
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="Aman Singh"
                className="w-full bg-slate-900 border border-slate-700 rounded-xl px-3.5 py-2.5 text-sm text-white focus:outline-none focus:border-blue-400"
              />
            </div>
          )}

          <div>
            <label className="block text-xs font-bold text-slate-300 mb-1">Email</label>
            <input
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="you@example.com"
              className="w-full bg-slate-900 border border-slate-700 rounded-xl px-3.5 py-2.5 text-sm text-white focus:outline-none focus:border-blue-400"
            />
          </div>

          <div>
            <label className="block text-xs font-bold text-slate-300 mb-1">Password</label>
            <input
              type="password"
              required
              minLength={6}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="At least 6 characters"
              className="w-full bg-slate-900 border border-slate-700 rounded-xl px-3.5 py-2.5 text-sm text-white focus:outline-none focus:border-blue-400"
            />
          </div>

          <button
            type="submit"
            disabled={submitting}
            className="w-full py-2.5 rounded-xl bg-blue-600 hover:bg-blue-500 text-white text-sm font-bold cursor-pointer disabled:opacity-50 transition-colors"
          >
            {submitting ? 'Authenticating...' : mode === 'login' ? 'Sign In' : 'Create Account'}
          </button>
        </form>

        <div className="pt-2 border-t border-slate-800 space-y-2.5">
          <button
            type="button"
            disabled={submitting}
            onClick={handleDemo}
            className="w-full py-2.5 rounded-xl bg-indigo-500/20 hover:bg-indigo-500/30 border border-indigo-400/40 text-indigo-200 text-xs font-bold flex items-center justify-center gap-1.5 cursor-pointer transition-colors"
          >
            <Sparkles className="w-4 h-4" />
            1-Click Demo Account (Local Dev)
          </button>

          <div className="text-center text-xs text-slate-400">
            {mode === 'login' ? (
              <>
                New here?{' '}
                <button
                  type="button"
                  onClick={() => {
                    setError(null);
                    setMode('register');
                  }}
                  className="text-blue-400 hover:underline font-semibold cursor-pointer"
                >
                  Create an account
                </button>
              </>
            ) : (
              <>
                Already have an account?{' '}
                <button
                  type="button"
                  onClick={() => {
                    setError(null);
                    setMode('login');
                  }}
                  className="text-blue-400 hover:underline font-semibold cursor-pointer"
                >
                  Sign in
                </button>
              </>
            )}
          </div>
        </div>
      </div>
    </div>
  ) : null;

  return (
    <>
      {user ? (
        <div className="flex items-center gap-2">
          <span className="hidden lg:inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-emerald-500/15 border border-emerald-500/30 text-emerald-200 text-xs font-semibold whitespace-nowrap">
            <UserCheck className="w-3.5 h-3.5 text-emerald-400" />
            {user.name}
          </span>
          <button
            type="button"
            onClick={() => clearAuthSession()}
            className="px-3 py-2 rounded-xl text-xs font-semibold text-slate-300 hover:text-white bg-slate-900 hover:bg-slate-800 border border-slate-700/80 flex items-center gap-1 cursor-pointer whitespace-nowrap"
            title={`Signed in as ${user.email} — Click to Sign Out`}
          >
            <LogOut className="w-3.5 h-3.5" />
            <span className="hidden sm:inline">Sign Out</span>
          </button>
        </div>
      ) : (
        <button
          type="button"
          onClick={() => {
            setError(null);
            setModalOpen(true);
          }}
          className="px-3 py-2 rounded-xl text-xs font-semibold text-slate-100 bg-slate-900 hover:bg-slate-800 border border-slate-700 flex items-center gap-1.5 cursor-pointer whitespace-nowrap"
        >
          <LogIn className="w-3.5 h-3.5 text-blue-400" />
          <span>Sign In</span>
        </button>
      )}

      {mounted && modalContent ? createPortal(modalContent, document.body) : null}
    </>
  );
}
