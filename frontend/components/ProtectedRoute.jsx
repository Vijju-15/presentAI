'use client';
import { useEffect, useState } from 'react';
import { useRouter } from 'next/navigation';
import { getSupabase } from '@/lib/supabaseClient';

export default function ProtectedRoute({ children }) {
  const router = useRouter();
  const [ready, setReady] = useState(false);

  useEffect(() => {
    const sb = getSupabase();
    sb.auth.getSession().then(({ data }) => {
      if (!data?.session) {
        router.replace('/auth');
      } else {
        setReady(true);
      }
    });
    const { data: sub } = sb.auth.onAuthStateChange((_event, session) => {
      if (!session) router.replace('/auth');
    });
    return () => sub.subscription?.unsubscribe?.();
  }, [router]);

  if (!ready) {
    return (
      <div className="min-h-screen grid place-items-center text-slate-400">
        <div className="text-sm animate-pulse">Loading…</div>
      </div>
    );
  }
  return children;
}
