'use client';
import { useEffect, useState } from 'react';
import Link from 'next/link';
import { Sparkles, User, Mail, MessageSquare, Star, CheckCircle2, ArrowRight } from 'lucide-react';
import ProtectedRoute from '@/components/ProtectedRoute';
import { getSupabase } from '@/lib/supabaseClient';
import { apiPost } from '@/lib/api';

function FeedbackForm() {
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [rating, setRating] = useState(0);
  const [hoverValue, setHoverValue] = useState(0);
  const [message, setMessage] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [submitted, setSubmitted] = useState(false);

  useEffect(() => {
    const sb = getSupabase();
    sb.auth.getUser().then(({ data }) => {
      if (data?.user?.email) setEmail(data.user.email);
    });
  }, []);

  async function submit(e) {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      await apiPost('/api/feedback', { name, email, rating, message });
      setSubmitted(true);
    } catch (err) {
      setError(err?.message ?? String(err));
    } finally {
      setBusy(false);
    }
  }

  const canSubmit = !busy && rating > 0 && message.trim().length > 0;

  if (submitted) {
    return (
      <div className="relative z-10 glass w-full max-w-md mx-6 rounded-2xl p-8 text-center animate-slide-up">
        <div className="w-14 h-14 rounded-full bg-emerald-500/15 flex items-center justify-center mx-auto mb-4">
          <CheckCircle2 className="w-7 h-7 text-emerald-300" />
        </div>
        <h1 className="text-2xl font-bold text-white mb-2">Thank you!</h1>
        <p className="text-slate-400 text-sm mb-8">
          Your feedback helps us build a better PresentAI.
        </p>
        <Link
          href="/dashboard"
          className="inline-flex items-center justify-center gap-2 px-6 py-3 rounded-xl bg-gradient-to-r from-blue-500 to-teal-500 text-white font-semibold hover:opacity-95 transition"
        >
          Back to dashboard <ArrowRight className="w-4 h-4" />
        </Link>
      </div>
    );
  }

  return (
    <div className="relative z-10 glass w-full max-w-lg mx-6 rounded-2xl p-8 animate-slide-up">
      <h1 className="text-3xl font-bold mb-1 text-white">Suggest a Feature</h1>
      <p className="text-slate-400 mb-8 text-sm">
        Tell us what would make PresentAI more useful for you.
      </p>

      <form onSubmit={submit} className="space-y-5">
        <Field icon={<User className="w-4 h-4" />} label="Name">
          <input
            type="text"
            required
            maxLength={120}
            value={name}
            onChange={(e) => setName(e.target.value)}
            className="w-full bg-transparent outline-none text-white placeholder-slate-500"
            placeholder="Your name"
            autoComplete="name"
          />
        </Field>
        <Field icon={<Mail className="w-4 h-4" />} label="Email">
          <input
            type="email"
            required
            maxLength={200}
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            className="w-full bg-transparent outline-none text-white placeholder-slate-500"
            placeholder="you@university.edu"
            autoComplete="email"
          />
        </Field>

        {/* Star rating */}
        <div>
          <span className="text-xs text-slate-400 mb-1.5 block font-medium">
            How would you rate your experience so far?
          </span>
          <div className="flex items-center gap-1.5">
            {[1, 2, 3, 4, 5].map((i) => {
              const filled = i <= (hoverValue || rating);
              return (
                <button
                  type="button"
                  key={i}
                  onClick={() => setRating(i)}
                  onMouseEnter={() => setHoverValue(i)}
                  onMouseLeave={() => setHoverValue(0)}
                  className={`p-1.5 rounded-full transition-transform duration-150 hover:scale-110 ${filled ? 'glow-amber' : ''}`}
                >
                  <Star
                    className={`w-7 h-7 ${filled ? 'text-amber-400' : 'text-slate-600'}`}
                    fill={filled ? 'currentColor' : 'none'}
                  />
                </button>
              );
            })}
          </div>
        </div>

        {/* Feature suggestion */}
        <label className="block">
          <span className="text-xs text-slate-400 mb-1.5 block font-medium flex items-center gap-1.5">
            <MessageSquare className="w-3.5 h-3.5" /> What feature would help you, and how should it work?
          </span>
          <textarea
            value={message}
            onChange={(e) => setMessage(e.target.value.slice(0, 4000))}
            rows={8}
            placeholder="Describe the feature you'd like to see and how you'd want it to work…"
            className="w-full bg-slate-900/60 border border-slate-700 rounded-xl px-4 py-3 outline-none
                       text-white placeholder-slate-500 focus:border-blue-400 resize-none transition-colors duration-200"
            maxLength={4000}
          />
          <span className="block mt-1.5 text-xs text-slate-500 text-right">{message.length}/4000</span>
        </label>

        {error && (
          <p className="text-sm text-red-300 bg-red-500/10 border border-red-500/30 px-3 py-2 rounded-lg">
            {error}
          </p>
        )}

        <button
          type="submit"
          disabled={!canSubmit}
          className="w-full py-3 rounded-xl bg-gradient-to-r from-blue-500 to-teal-500 text-white font-semibold flex items-center justify-center gap-2 disabled:opacity-60 hover:opacity-95 transition"
        >
          {busy ? 'Submitting…' : 'Submit feedback'}
        </button>
      </form>
    </div>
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

function FeedbackPage() {
  return (
    <main className="relative min-h-screen flex items-center justify-center overflow-hidden py-14">
      <Link href="/dashboard" className="absolute top-6 left-8 z-10 flex items-center gap-2 group">
        <Sparkles className="w-6 h-6 text-blue-400 group-hover:text-teal-400 transition-colors duration-300" />
        <span className="font-bold text-lg">PresentAI</span>
      </Link>
      <FeedbackForm />
    </main>
  );
}

export default function Page() {
  return (
    <ProtectedRoute>
      <FeedbackPage />
    </ProtectedRoute>
  );
}
