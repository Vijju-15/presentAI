'use client';
import { useState, useEffect } from 'react';
import { useRouter } from 'next/navigation';
import Link from 'next/link';
import { Sparkles, Mail, Lock, ArrowRight } from 'lucide-react';
import { getSupabase } from '@/lib/supabaseClient';
import ParticleBackground from '@/components/ParticleBackground';

export default function AuthPage() {
  const router = useRouter();
  const [mode, setMode] = useState('signin'); // 'signin' | 'signup'
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [info, setInfo] = useState(null);

  useEffect(() => {
    const sb = getSupabase();
    sb.auth.getSession().then(({ data }) => {
      if (data?.session) router.replace('/dashboard');
    });
  }, [router]);

  async function submit(e) {
    e.preventDefault();
    setError(null);
    setInfo(null);
    setBusy(true);
    try {
      const sb = getSupabase();
      if (mode === 'signup') {
        const { error: e1 } = await sb.auth.signUp({ email, password });
        if (e1) throw e1;
        setInfo('Account created. If your project requires email confirmation, check your inbox.');
        // Try a sign-in if email confirmation is disabled
        const { data, error: e2 } = await sb.auth.signInWithPassword({ email, password });
        if (!e2 && data.session) router.replace('/dashboard');
      } else {
        const { error: e1 } = await sb.auth.signInWithPassword({ email, password });
        if (e1) throw e1;
        router.replace('/dashboard');
      }
    } catch (err) {
      setError(err?.message ?? String(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="relative min-h-screen flex items-center justify-center overflow-hidden">
      <ParticleBackground />
      <Link href="/" className="absolute top-6 left-8 z-10 flex items-center gap-2">
        <Sparkles className="w-6 h-6 text-blue-400" />
        <span className="font-bold text-lg">PresentAI</span>
      </Link>

      <div className="relative z-10 glass w-full max-w-md mx-6 rounded-2xl p-8 animate-slide-up">
        <h1 className="text-3xl font-bold mb-1 text-white">
          {mode === 'signin' ? 'Welcome back' : 'Create your account'}
        </h1>
        <p className="text-slate-400 mb-8 text-sm">
          {mode === 'signin'
            ? 'Sign in to start your next practice session.'
            : 'Free for students. 5 sessions per day.'}
        </p>

        <form onSubmit={submit} className="space-y-4">
          <Field icon={<Mail className="w-4 h-4" />} label="Email">
            <input
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="w-full bg-transparent outline-none text-white placeholder-slate-500"
              placeholder="you@university.edu"
              autoComplete="email"
            />
          </Field>
          <Field icon={<Lock className="w-4 h-4" />} label="Password">
            <input
              type="password"
              required
              minLength={6}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="w-full bg-transparent outline-none text-white placeholder-slate-500"
              placeholder="••••••••"
              autoComplete={mode === 'signin' ? 'current-password' : 'new-password'}
            />
          </Field>

          {error && (
            <p className="text-sm text-red-300 bg-red-500/10 border border-red-500/30 px-3 py-2 rounded-lg">
              {error}
            </p>
          )}
          {info && (
            <p className="text-sm text-emerald-300 bg-emerald-500/10 border border-emerald-500/30 px-3 py-2 rounded-lg">
              {info}
            </p>
          )}

          <button
            type="submit"
            disabled={busy}
            className="w-full py-3 rounded-xl bg-gradient-to-r from-blue-500 to-teal-500 text-white font-semibold flex items-center justify-center gap-2 disabled:opacity-60 hover:opacity-95 transition"
          >
            {busy ? 'Working…' : mode === 'signin' ? 'Sign In' : 'Sign Up'}
            {!busy && <ArrowRight className="w-4 h-4" />}
          </button>
        </form>

        <button
          type="button"
          onClick={() => {
            setMode(mode === 'signin' ? 'signup' : 'signin');
            setError(null);
            setInfo(null);
          }}
          className="w-full mt-6 text-sm text-slate-400 hover:text-slate-200"
        >
          {mode === 'signin' ? "Don't have an account? Sign up" : 'Already have an account? Sign in'}
        </button>
      </div>
    </main>
  );
}

function Field({ icon, label, children }) {
  return (
    <label className="block">
      <span className="text-xs text-slate-400 mb-1.5 block font-medium">{label}</span>
      <div className="flex items-center gap-2 px-3.5 py-3 rounded-xl bg-slate-900/60 border border-slate-700 focus-within:border-blue-400 transition">
        <span className="text-slate-400">{icon}</span>
        {children}
      </div>
    </label>
  );
}
