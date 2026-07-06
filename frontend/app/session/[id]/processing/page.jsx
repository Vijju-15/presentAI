'use client';
import { useEffect, useState, useRef } from 'react';
import { useRouter, useParams } from 'next/navigation';
import Link from 'next/link';
import { motion, AnimatePresence } from 'framer-motion';
import { Sparkles, AlertCircle, RotateCw, CheckCircle2, Circle, Loader2 } from 'lucide-react';
import ProtectedRoute from '@/components/ProtectedRoute';
import { apiGet, apiPost } from '@/lib/api';

const STEPS = [
  { label: 'Transcribing audio',                statuses: ['transcribing'] },
  { label: 'Building structured payload',        statuses: ['evaluating'], minMs: 1500 },
  { label: 'Persona evaluations running',        statuses: ['evaluating'], minMs: 4000 },
  { label: 'Panel verdict aggregating',          statuses: ['evaluating'], minMs: 8000 },
  { label: 'Generating viva questions',          statuses: ['evaluating'], minMs: 14000 },
];

function StepItem({ label, state, index }) {
  // state: 'done' | 'active' | 'pending'
  return (
    <motion.div
      initial={{ opacity: 0, x: -16 }}
      animate={{ opacity: 1, x: 0 }}
      transition={{ delay: index * 0.08, duration: 0.3 }}
      className="flex items-center gap-4"
    >
      <div className="relative flex-shrink-0 w-8 h-8">
        <AnimatePresence mode="wait">
          {state === 'done' ? (
            <motion.div
              key="done"
              initial={{ scale: 0.5, opacity: 0 }}
              animate={{ scale: 1, opacity: 1 }}
              exit={{ scale: 0.5, opacity: 0 }}
              transition={{ type: 'spring', stiffness: 400, damping: 20 }}
              className="w-8 h-8 rounded-full bg-emerald-500/20 flex items-center justify-center"
            >
              <CheckCircle2 className="w-5 h-5 text-emerald-400" />
            </motion.div>
          ) : state === 'active' ? (
            <motion.div
              key="active"
              initial={{ scale: 0.8, opacity: 0 }}
              animate={{ scale: 1, opacity: 1 }}
              exit={{ scale: 0.8, opacity: 0 }}
              className="w-8 h-8 rounded-full bg-blue-500/20 flex items-center justify-center"
            >
              <motion.div
                animate={{ rotate: 360 }}
                transition={{ duration: 1.2, repeat: Infinity, ease: 'linear' }}
              >
                <Loader2 className="w-5 h-5 text-blue-400" />
              </motion.div>
            </motion.div>
          ) : (
            <motion.div
              key="pending"
              className="w-8 h-8 rounded-full bg-slate-800 flex items-center justify-center"
            >
              <Circle className="w-4 h-4 text-slate-600" />
            </motion.div>
          )}
        </AnimatePresence>
      </div>

      <span className={`text-sm font-medium transition-colors duration-300 ${
        state === 'done' ? 'text-emerald-300' :
        state === 'active' ? 'text-white' :
        'text-slate-500'
      }`}>
        {label}
      </span>
    </motion.div>
  );
}

function ProcessingInner() {
  const router = useRouter();
  const { id } = useParams();
  const [status, setStatus] = useState('evaluating');
  const [errored, setErrored] = useState(false);
  const [activeIndex, setActiveIndex] = useState(0);
  const startRef = useRef(Date.now());
  const triggeredRef = useRef(false);

  useEffect(() => {
    if (triggeredRef.current) return;
    triggeredRef.current = true;
    apiPost(`/api/evaluation/run/${id}`, {}).catch((e) => console.error(e));
  }, [id]);

  useEffect(() => {
    let stop = false;
    async function poll() {
      while (!stop) {
        try {
          const s = await apiGet(`/api/sessions/${id}/status`);
          setStatus(s.status);
          if (s.status === 'complete') {
            setActiveIndex(STEPS.length);
            await new Promise((r) => setTimeout(r, 700));
            router.replace(`/session/${id}/report`);
            return;
          }
          if (s.status === 'error') {
            setErrored(true);
            return;
          }
          const elapsed = Date.now() - startRef.current;
          let idx = 0;
          if (s.status === 'transcribing') idx = 0;
          else if (s.status === 'evaluating') {
            for (let i = 1; i < STEPS.length; i++) {
              if (elapsed >= (STEPS[i].minMs ?? 0)) idx = i;
            }
          }
          setActiveIndex(idx);
        } catch (e) {
          console.error(e);
        }
        await new Promise((r) => setTimeout(r, 2200));
      }
    }
    poll();
    return () => { stop = true; };
  }, [id, router]);

  const completedCount = activeIndex >= STEPS.length ? STEPS.length : activeIndex;
  const progressPct = Math.round((completedCount / STEPS.length) * 100);

  return (
    <motion.main
      initial={{ opacity: 0, y: 16 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.35 }}
      className="min-h-screen px-6 py-8"
    >
      {/* Nav */}
      <nav className="max-w-5xl mx-auto mb-10 flex items-center justify-between">
        <Link href="/dashboard" className="flex items-center gap-2 group">
          <Sparkles className="w-6 h-6 text-blue-400 group-hover:text-teal-400 transition-colors duration-300" />
          <span className="font-bold text-lg">PresentAI</span>
        </Link>
        <div className="flex items-center gap-2 text-sm text-slate-400">
          <span className="px-2.5 py-1 rounded-full bg-teal-500/15 text-teal-300 text-xs font-medium">Step 4 of 4</span>
          <span>Evaluating</span>
        </div>
      </nav>

      <section className="max-w-2xl mx-auto">
        <motion.div
          initial={{ opacity: 0, y: 8 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: 0.1 }}
        >
          <h1 className="text-3xl md:text-4xl font-bold">Running the panel</h1>
          <p className="text-slate-400 mt-2">Hang tight — this usually takes 20-40 seconds.</p>
        </motion.div>

        {/* Progress ring + steps */}
        <motion.div
          initial={{ opacity: 0, y: 12 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: 0.2 }}
          className="glass rounded-2xl p-8 mt-8"
        >
          {/* Overall progress bar */}
          <div className="mb-8">
            <div className="flex justify-between items-center mb-2">
              <span className="text-xs text-slate-400 font-medium">Overall progress</span>
              <span className="text-xs text-slate-300 font-semibold">{progressPct}%</span>
            </div>
            <div className="h-1.5 bg-slate-800 rounded-full overflow-hidden">
              <motion.div
                className="h-full rounded-full bg-gradient-to-r from-blue-500 to-teal-500 shadow-[0_0_6px_rgba(13,148,136,0.4)]"
                animate={{ width: `${progressPct}%` }}
                transition={{ duration: 0.6, ease: 'easeOut' }}
              />
            </div>
          </div>

          {/* Step list */}
          <div className="space-y-4">
            {STEPS.map((step, i) => {
              const state = i < activeIndex ? 'done' : i === activeIndex ? 'active' : 'pending';
              return <StepItem key={step.label} label={step.label} state={state} index={i} />;
            })}
          </div>

          {/* Ambient pulse while running */}
          {!errored && activeIndex < STEPS.length && (
            <motion.p
              animate={{ opacity: [0.4, 1, 0.4] }}
              transition={{ duration: 2, repeat: Infinity, ease: 'easeInOut' }}
              className="text-xs text-slate-500 text-center mt-6"
            >
              AI evaluators at work…
            </motion.p>
          )}
        </motion.div>

        {/* Error state */}
        <AnimatePresence>
          {errored && (
            <motion.div
              initial={{ opacity: 0, y: 12 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0 }}
              className="mt-6 glass rounded-2xl p-6 border border-red-500/30"
            >
              <div className="flex items-center gap-2 text-red-300 mb-1">
                <AlertCircle className="w-5 h-5" />
                <h3 className="font-semibold">Something went wrong</h3>
              </div>
              <p className="text-sm text-slate-400">The evaluation pipeline failed. You can retry or re-record.</p>
              <div className="mt-4 flex gap-3">
                <button
                  onClick={() => {
                    setErrored(false);
                    startRef.current = Date.now();
                    apiPost(`/api/evaluation/run/${id}`, {}).catch(() => {});
                  }}
                  className="px-4 py-2 rounded-lg bg-blue-500 hover:bg-blue-400 text-white text-sm font-medium
                             flex items-center gap-2 transition-colors duration-200"
                >
                  <RotateCw className="w-4 h-4" /> Retry
                </button>
                <Link
                  href={`/session/${id}/present`}
                  className="px-4 py-2 rounded-lg bg-slate-700 hover:bg-slate-600 text-white text-sm font-medium transition-colors duration-200"
                >
                  Re-record
                </Link>
              </div>
            </motion.div>
          )}
        </AnimatePresence>
      </section>
    </motion.main>
  );
}

export default function Page() {
  return (
    <ProtectedRoute>
      <ProcessingInner />
    </ProtectedRoute>
  );
}
