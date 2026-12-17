'use client';

import React, { useEffect, useState } from 'react';
import Link from 'next/link';
import { Bell, RefreshCw } from 'lucide-react';
import { getAlerts, getStoredToken, getSyncStatus } from '@/lib/api';

export function AlertBell() {
  const [unreadCount, setUnreadCount] = useState(0);
  const [isSyncing, setIsSyncing] = useState(false);

  useEffect(() => {
    let active = true;
    const poll = async () => {
      if (!getStoredToken()) {
        if (active) {
          setUnreadCount(0);
          setIsSyncing(false);
        }
        return;
      }
      try {
        const [alertsRes, syncRes] = await Promise.all([
          getAlerts(true, 1),
          getSyncStatus(),
        ]);
        if (active) {
          setUnreadCount(alertsRes.unread_count || 0);
          setIsSyncing(Boolean(syncRes.is_syncing));
        }
      } catch {
        // Ignore transient offline or auth states
      }
    };

    poll();
    window.addEventListener('jobscout:auth-changed', poll);
    const timer = setInterval(poll, 20000);
    return () => {
      active = false;
      window.removeEventListener('jobscout:auth-changed', poll);
      clearInterval(timer);
    };
  }, []);

  return (
    <Link
      href="/alerts"
      className="relative px-2.5 sm:px-3.5 py-2 rounded-xl text-xs font-semibold text-slate-200 bg-slate-900 hover:bg-slate-800 border border-slate-700/80 transition-colors flex items-center gap-1.5 whitespace-nowrap"
      title="Automated Sync & Job Alerts"
    >
      {isSyncing ? (
        <RefreshCw className="w-3.5 h-3.5 text-blue-400 animate-spin" />
      ) : (
        <Bell className={`w-3.5 h-3.5 ${unreadCount > 0 ? 'text-amber-400' : 'text-slate-300'}`} />
      )}
      <span className="hidden sm:inline">Alerts</span>
      {unreadCount > 0 && (
        <span className="px-1.5 py-0.5 rounded-full text-[10px] font-extrabold bg-rose-500 text-white leading-none">
          {unreadCount > 99 ? '99+' : unreadCount}
        </span>
      )}
    </Link>
  );
}
