'use client';
import { useEffect, useState } from 'react';
import { useRouter, useParams } from 'next/navigation';
import Link from 'next/link';
import { motion, AnimatePresence } from 'framer-motion';
import { Sparkles, ArrowRight, AlertTriangle, Users } from 'lucide-react';
import ProtectedRoute from '@/components/ProtectedRoute';
import PersonaCard, { PERSONAS } from '@/components/PersonaCard';
import { apiPost } from '@/lib/api';

const PERSONA_KEYS = ['hod', 'class_teacher', 'subject_teacher'];

const cardVariants = {
  hidden: { opacity: 0, y: 28 },
  show:   (i) => ({ opacity: 1, y: 0, transition: { delay: i * 0.12, duration: 0.4, ease: 'easeOut' } }),
};

function PersonasPageInner() {
  const router = useRouter();
  const { id } = useParams();
  const [selected, setSelected] = useState(new Set());
  const [instructions, setInstructions] = useState({});
  const [feedback, setFeedback] = useState({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  function toggle(key) {
    setSelected((prev) => {
      const next = new Set(prev);
      next.has(key) ? next.delete(key) : next.add(key);
      return next;
    });
  }

  async function confirm() {
    if (selected.size === 0) return;
    setBusy(true);
    setError(null);
    setFeedback({});
    try {
      const personas = Array.from(selected);
      const configs = personas.map((p) => ({ persona: p, custom_instruction: instructions[p] || '' }));
      const res = await apiPost(`/api/sessions/${id}/persona-config`, { personas, configs });
      const fbMap = {};
      for (const r of res.results || []) fbMap[r.persona] = r;
      setFeedback(fbMap);
      await apiPost(`/api/sessions/${id}/brief`, {});
      router.push(`/session/${id}/present`);
    } catch (err) {
      setError(err.message);
      setBusy(false);
    }
  }

  return (
    <motion.main
      initial={{ opacity: 0, y: 16 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.35 }}
      className="min-h-screen px-6 py-8"
    >
      {/* Nav */}
      <nav className="max-w-6xl mx-auto mb-10 flex items-center justify-between">
        <Link href="/dashboard" className="flex items-center gap-2 group">
          <Sparkles className="w-6 h-6 text-blue-400 group-hover:text-teal-400 transition-colors duration-300" />
          <span className="font-bold text-lg">PresentAI</span>
        </Link>
        <div className="flex items-center gap-2 text-sm text-slate-400">
          <span className="px-2.5 py-1 rounded-full bg-amber-500/15 text-amber-300 text-xs font-medium">Step 2 of 4</span>
          <span>Choose Personas</span>
        </div>
      </nav>

      <section className="max-w-6xl mx-auto">
        <motion.div
          initial={{ opacity: 0, y: 8 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: 0.1 }}
        >
          <div className="flex items-start justify-between flex-wrap gap-4 mb-10">
            <div>
              <h1 className="text-3xl md:text-4xl font-bold">Who should evaluate your presentation?</h1>
              <p className="text-slate-400 mt-2">Pick one or more. Each evaluates independently — then a panel combines them.</p>
            </div>
            {/* Selection counter badge */}
            <AnimatePresence>
              {selected.size > 0 && (
                <motion.div
                  initial={{ opacity: 0, scale: 0.8 }}
                  animate={{ opacity: 1, scale: 1 }}
                  exit={{ opacity: 0, scale: 0.8 }}
                  className="flex items-center gap-2 px-4 py-2 rounded-full bg-blue-500/15 border border-blue-500/30 text-blue-300 text-sm font-medium"
                >
                  <Users className="w-4 h-4" />
                  {selected.size} / 3 selected
                </motion.div>
              )}
            </AnimatePresence>
          </div>
        </motion.div>

        {/* Persona cards */}
        <div className="grid grid-cols-1 md:grid-cols-3 gap-5">
          {PERSONA_KEYS.map((key, i) => (
            <motion.div
              key={key}
              custom={i}
              variants={cardVariants}
              initial="hidden"
              animate="show"
              className={`persona-card transition-all duration-200 ${
                selected.has(key) ? 'scale-[1.01]' : ''
              }`}
            >
              <PersonaCard
                personaKey={key}
                selected={selected.has(key)}
                onToggle={() => toggle(key)}
              />
            </motion.div>
          ))}
        </div>

        {/* Instruction fields */}
        <AnimatePresence>
          {selected.size > 0 && (
            <motion.div
              initial={{ opacity: 0, height: 0 }}
              animate={{ opacity: 1, height: 'auto' }}
              exit={{ opacity: 0, height: 0 }}
              transition={{ duration: 0.3 }}
              className="mt-10 overflow-hidden"
            >
              <h2 className="text-xl font-semibold mb-5">Customise their behaviour <span className="text-slate-500 font-normal text-base">(optional)</span></h2>
              <div className="space-y-4">
                {Array.from(selected).map((key) => (
                  <motion.div
                    key={key}
                    initial={{ opacity: 0, x: -12 }}
                    animate={{ opacity: 1, x: 0 }}
                    exit={{ opacity: 0, x: -12 }}
                    transition={{ duration: 0.25 }}
                  >
                    <InstructionField
                      personaKey={key}
                      value={instructions[key] || ''}
                      onChange={(v) => setInstructions((s) => ({ ...s, [key]: v }))}
                      feedback={feedback[key]}
                    />
                  </motion.div>
                ))}
              </div>
            </motion.div>
          )}
        </AnimatePresence>

        {/* Error */}
        <AnimatePresence>
          {error && (
            <motion.p
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              className="mt-6 text-sm text-red-300 bg-red-500/10 border border-red-500/30 px-3 py-2 rounded-lg"
            >
              {error}
            </motion.p>
          )}
        </AnimatePresence>

        {/* Continue */}
        <div className="mt-10 flex justify-end">
          <motion.button
            onClick={confirm}
            disabled={selected.size === 0 || busy}
            whileHover={selected.size > 0 && !busy ? { scale: 1.03 } : {}}
            whileTap={selected.size > 0 && !busy ? { scale: 0.98 } : {}}
            className="px-7 py-3 rounded-xl bg-gradient-to-r from-blue-500 to-teal-500 text-white font-semibold
                       flex items-center gap-2 disabled:opacity-40 transition-all duration-200
                       shadow-[0_0_20px_rgba(26,86,219,0.25)] hover:shadow-[0_0_32px_rgba(26,86,219,0.4)]"
          >
            {busy ? (
              <>
                <motion.span
                  animate={{ rotate: 360 }}
                  transition={{ duration: 1, repeat: Infinity, ease: 'linear' }}
                  className="inline-block w-4 h-4 border-2 border-white/30 border-t-white rounded-full"
                />
                Preparing brief…
              </>
            ) : (
              <>Confirm personas <ArrowRight className="w-4 h-4" /></>
            )}
          </motion.button>
        </div>
      </section>
    </motion.main>
  );
}

function InstructionField({ personaKey, value, onChange, feedback }) {
  const meta = PERSONAS[personaKey];
  return (
    <div className="glass rounded-2xl p-5 border border-slate-700/50 hover:border-slate-600/50 transition-colors duration-200">
      <label className="block text-sm font-semibold mb-1.5 text-white">
        Customise <span className="text-slate-400 font-normal">{meta.title}</span> behaviour
      </label>
      <textarea
        value={value}
        onChange={(e) => onChange(e.target.value.slice(0, 500))}
        rows={3}
        placeholder="Example: Focus more on practical applications and real-world examples."
        className="w-full bg-slate-900/60 border border-slate-700 rounded-xl px-4 py-3 outline-none
                   text-white placeholder-slate-500 focus:border-blue-400 resize-none transition-colors duration-200"
        maxLength={500}
      />
      <div className="flex justify-between mt-2 text-xs">
        <span className="text-slate-500">{value.length}/500</span>
        {feedback?.was_filtered && (
          <span className="text-red-300 flex items-center gap-1.5">
            <AlertTriangle className="w-3.5 h-3.5" /> Instruction contained inappropriate content and was removed.
          </span>
        )}
        {feedback && !feedback.was_filtered && value.length > 0 && (
          <span className="text-emerald-300">Accepted ✓</span>
        )}
      </div>
    </div>
  );
}

export default function Page() {
  return (
    <ProtectedRoute>
      <PersonasPageInner />
    </ProtectedRoute>
  );
}
