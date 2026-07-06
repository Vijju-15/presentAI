'use client';
import { useEffect, useState } from 'react';
import { useParams } from 'next/navigation';
import Link from 'next/link';
import { motion, AnimatePresence } from 'framer-motion';
import {
  Sparkles, Crown, GraduationCap, Microscope, Users, HelpCircle,
  TrendingUp, ChevronDown, MessageSquare, Award, Target, Download,
} from 'lucide-react';
import ProtectedRoute from '@/components/ProtectedRoute';
import ScoreRadar from '@/components/ScoreRadar';
import { apiGet, apiGetBlob } from '@/lib/api';
import { cn } from '@/lib/cn';

const PERSONA_META = {
  hod:             { label: 'HOD',             color: '#D97706', accent: 'border-amber-400', Icon: Crown },
  class_teacher:   { label: 'Class Teacher',   color: '#0D9488', accent: 'border-teal-400',  Icon: GraduationCap },
  subject_teacher: { label: 'Subject Expert',  color: '#1A56DB', accent: 'border-brand',     Icon: Microscope },
  panel:           { label: 'Panel Verdict',   color: '#A855F7', accent: 'border-purple-400',Icon: Users },
  viva:            { label: 'Viva Questions',   color: '#0D9488', accent: 'border-teal-400',  Icon: HelpCircle },
};

function ReportInner() {
  const { id } = useParams();
  const [data, setData] = useState(null);
  const [viva, setViva] = useState(null);
  const [error, setError] = useState(null);
  const [active, setActive] = useState(null);

  useEffect(() => {
    apiGet(`/api/evaluation/${id}/reports`)
      .then((r1) => {
        setData(r1);
        const tabs = computeTabs(r1.reports);
        if (tabs.length) setActive(tabs[0]);
      })
      .catch((e) => setError(e.message));
    // Viva questions load independently — tolerate failure so the rest of the report still renders.
    apiGet(`/api/viva/${id}`)
      .then((v) => setViva(v))
      .catch(() => setViva({ viva: [] }));
  }, [id]);

  if (error) {
    return (
      <main className="min-h-screen px-6 py-8 grid place-items-center">
        <div className="glass rounded-2xl p-6 border border-red-500/30 max-w-md">
          <p className="text-red-300">Couldn't load report: {error}</p>
          <Link href="/dashboard" className="text-blue-300 text-sm mt-3 inline-block">
            Back to dashboard
          </Link>
        </div>
      </main>
    );
  }

  if (!data || !viva) {
    return (
      <main className="min-h-screen grid place-items-center text-slate-400 text-sm animate-pulse">
        Loading report…
      </main>
    );
  }

  const tabs = computeTabs(data.reports);
  const reportByPersona = Object.fromEntries(data.reports.map((r) => [r.persona, r.report]));

  return (
    <motion.main
      initial={{ opacity: 0, y: 16 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.35 }}
      className="min-h-screen px-6 py-8"
    >
      <nav className="max-w-6xl mx-auto mb-8 flex items-center justify-between">
        <Link href="/dashboard" className="flex items-center gap-2 group">
          <Sparkles className="w-6 h-6 text-blue-400 group-hover:text-teal-400 transition-colors duration-300" />
          <span className="font-bold text-lg">PresentAI</span>
        </Link>
        <Link href="/dashboard" className="text-sm text-slate-400 hover:text-white transition-colors duration-200 flex items-center gap-1.5">
          ← Back to dashboard
        </Link>
      </nav>

      <section className="max-w-6xl mx-auto">
        <motion.div initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.1 }}>
          <h1 className="text-3xl md:text-4xl font-bold">{data.session.title}</h1>
          <p className="text-slate-400 mt-1.5">
            <span className="text-emerald-400">Complete</span>
            {' · '}{data.session.slide_count} slides
            {' · '}{(data.session.personas_selected || []).map((p) => PERSONA_META[p]?.label || p).join(', ')}
          </p>
        </motion.div>

        {/* Tabs with animated sliding underline */}
        <div className="mt-8 relative flex gap-1 overflow-x-auto border-b border-slate-800 -mx-2 px-2">
          {tabs.map((t) => {
            const meta = PERSONA_META[t];
            const Icon = meta.Icon;
            const isActive = active === t;
            return (
              <button
                key={t}
                onClick={() => setActive(t)}
                className={cn(
                  'relative px-4 py-2.5 text-sm flex items-center gap-2 whitespace-nowrap transition-colors duration-200 pb-[13px]',
                  isActive ? 'text-white' : 'text-slate-400 hover:text-slate-200',
                )}
              >
                <Icon className="w-4 h-4" style={isActive ? { color: meta.color } : {}} />
                {meta.label}
                {isActive && (
                  <motion.div
                    layoutId="tab-underline"
                    className="absolute bottom-0 left-0 right-0 h-0.5 rounded-full"
                    style={{ background: meta.color }}
                    transition={{ type: 'spring', stiffness: 500, damping: 35 }}
                  />
                )}
              </button>
            );
          })}
        </div>

        <AnimatePresence mode="wait">
          <motion.div
            key={active || 'empty'}
            initial={{ opacity: 0, y: 12 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -8 }}
            transition={{ duration: 0.25 }}
            className="mt-8"
          >
            {active === 'panel' ? (
              <PanelTab report={reportByPersona.panel} />
            ) : active === 'viva' ? (
              <VivaTab sessionId={id} viva={viva.viva || []} />
            ) : active ? (
              <PersonaTab personaKey={active} report={reportByPersona[active]} />
            ) : null}
          </motion.div>
        </AnimatePresence>
      </section>
    </motion.main>
  );
}

function computeTabs(reports) {
  const present = new Set(reports.map((r) => r.persona));
  const order = ['hod', 'class_teacher', 'subject_teacher'];
  const tabs = order.filter((k) => present.has(k));
  if (present.has('panel')) tabs.push('panel');
  tabs.push('viva');
  return tabs;
}

function PersonaTab({ personaKey, report }) {
  const meta = PERSONA_META[personaKey];
  if (!report || report.error) {
    return (
      <div className="glass rounded-2xl p-6 text-slate-300">
        Evaluation could not be generated for this persona{report?.detail ? `: ${report.detail}` : '.'}
      </div>
    );
  }
  const overall = report.overall || {};
  const scores = overall.scores || {};
  return (
    <div className="grid grid-cols-1 lg:grid-cols-5 gap-6">
      <div className="lg:col-span-2 glass rounded-2xl p-6">
        <h3 className="text-sm uppercase tracking-widest text-slate-400 mb-3">Overall scores</h3>
        <ScoreRadar scores={scores} color={meta.color} />
      </div>
      <div className="lg:col-span-3 space-y-4">
        <div className="glass rounded-2xl p-6">
          <h3 className="text-sm uppercase tracking-widest text-slate-400 mb-2">Summary</h3>
          <p className="text-slate-200 leading-relaxed">{overall.summary || '—'}</p>
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <HighlightBox tone="emerald" icon={<Award className="w-4 h-4" />} title="Top strength">
            {overall.top_strength}
          </HighlightBox>
          <HighlightBox tone="amber" icon={<Target className="w-4 h-4" />} title="Top improvement">
            {overall.top_improvement}
          </HighlightBox>
        </div>
      </div>

      <div className="lg:col-span-5">
        <h3 className="text-sm uppercase tracking-widest text-slate-400 mt-4 mb-3">Slide-by-slide</h3>
        <div className="space-y-2">
          {(report.slide_evaluations || []).map((s) => (
            <SlideAccordion key={s.slide_number} entry={s} accentColor={meta.color} />
          ))}
        </div>
      </div>
    </div>
  );
}

function PanelTab({ report }) {
  if (!report || report.error) {
    return (
      <div className="glass rounded-2xl p-6 text-slate-300">
        Panel verdict unavailable{report?.detail ? `: ${report.detail}` : '.'}
      </div>
    );
  }
  const overall = report.overall || {};
  return (
    <div className="space-y-6">
      <div className="grid grid-cols-1 lg:grid-cols-5 gap-6">
        <div className="lg:col-span-2 glass rounded-2xl p-6">
          <h3 className="text-sm uppercase tracking-widest text-slate-400 mb-3">Final scores</h3>
          <ScoreRadar scores={overall.final_scores} color="#A855F7" />
        </div>
        <div className="lg:col-span-3 space-y-4">
          <div className="glass rounded-2xl p-6">
            <h3 className="text-sm uppercase tracking-widest text-slate-400 mb-2">Justified summary</h3>
            <p className="text-slate-200 leading-relaxed">{overall.justified_summary || '—'}</p>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <HighlightBox tone="amber" icon={<Target className="w-4 h-4" />} title="Critical improvement">
              {overall.critical_improvement}
            </HighlightBox>
            <HighlightBox tone="emerald" icon={<Award className="w-4 h-4" />} title="Hidden strength">
              {overall.hidden_strength}
            </HighlightBox>
          </div>
        </div>
      </div>

      {(report.consensus_findings || []).length > 0 && (
        <div className="glass rounded-2xl p-6">
          <h3 className="font-semibold mb-3 flex items-center gap-2 text-white">
            <MessageSquare className="w-4 h-4 text-blue-300" /> Consensus across all evaluators
          </h3>
          <ul className="space-y-2">
            {report.consensus_findings.map((f, i) => (
              <li key={i} className="text-slate-300 text-sm flex gap-2"><span className="text-blue-400">•</span>{f}</li>
            ))}
          </ul>
        </div>
      )}

      {(report.disagreements || []).length > 0 && (
        <div>
          <h3 className="font-semibold mb-3 flex items-center gap-2 text-white">
            <TrendingUp className="w-4 h-4 text-amber-300" /> Where evaluators disagreed
          </h3>
          <div className="space-y-3">
            {report.disagreements.map((d, i) => (
              <div key={i} className="glass rounded-2xl p-5">
                <p className="text-xs uppercase tracking-widest text-slate-400 mb-3">{d.dimension}</p>
                <div className="grid grid-cols-1 md:grid-cols-3 gap-3 text-sm">
                  <DisagreeCol label="HOD" text={d.hod_view} color="amber" />
                  <DisagreeCol label="Class Teacher" text={d.ct_view} color="teal" />
                  <DisagreeCol label="Subject Expert" text={d.st_view} color="blue" />
                </div>
                <p className="mt-3 text-emerald-200 text-sm border-l-2 border-emerald-500 pl-3">
                  <span className="text-emerald-300 font-semibold">Panel resolution:</span> {d.resolution}
                </p>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

function DisagreeCol({ label, text, color }) {
  const colorMap = {
    amber: 'border-amber-500/40 text-amber-200',
    teal: 'border-teal-500/40 text-teal-200',
    blue: 'border-blue-500/40 text-blue-200',
  };
  return (
    <div className={cn('rounded-xl p-3 border bg-slate-900/40', colorMap[color])}>
      <p className="text-[10px] uppercase tracking-widest opacity-80 mb-1">{label}</p>
      <p className="text-slate-200">{text || '—'}</p>
    </div>
  );
}

const DIFFICULTY_STYLE = {
  easy:   'bg-emerald-500/15 text-emerald-300 border-emerald-500/30',
  medium: 'bg-amber-500/15 text-amber-300 border-amber-500/30',
  hard:   'bg-red-500/15 text-red-300 border-red-500/30',
};

function VivaTab({ sessionId, viva }) {
  const [downloading, setDownloading] = useState(false);
  const [dlError, setDlError] = useState('');

  async function downloadPdf() {
    if (downloading) return;
    setDownloading(true);
    setDlError('');
    try {
      const blob = await apiGetBlob(`/api/viva/${sessionId}/pdf`);
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = 'viva-questions.pdf';
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    } catch (err) {
      setDlError(err?.message || 'Download failed — try again');
    } finally {
      setDownloading(false);
    }
  }

  if (!viva.length) {
    return <div className="glass rounded-2xl p-6 text-slate-300">No viva questions were generated for this session.</div>;
  }

  return (
    <div className="space-y-5">
      <div className="flex items-center justify-between gap-4 flex-wrap">
        <p className="text-sm text-slate-400 max-w-xl">
          Likely viva questions from each evaluator, with model answers. Tap a question to reveal its answer, or download them all as one PDF.
        </p>
        <button
          onClick={downloadPdf}
          disabled={downloading}
          className="px-4 py-2 rounded-lg bg-gradient-to-r from-blue-500 to-teal-500 text-white text-sm font-semibold
                     flex items-center gap-2 hover:opacity-90 transition-opacity disabled:opacity-50
                     shadow-[0_0_20px_rgba(26,86,219,0.25)]"
        >
          {downloading
            ? <span className="block w-4 h-4 border-2 border-white/40 border-t-white rounded-full animate-spin" />
            : <Download className="w-4 h-4" />}
          {downloading ? 'Preparing…' : 'Download PDF'}
        </button>
      </div>
      {dlError && <p className="text-sm text-red-300">{dlError}</p>}

      {viva.map((section) => {
        const meta = PERSONA_META[section.persona] || { label: section.persona, color: '#0D9488', Icon: HelpCircle };
        const Icon = meta.Icon;
        const questions = section.questions || [];
        return (
          <div key={section.persona} className="space-y-2">
            <div className="flex items-center gap-2 mt-2">
              <Icon className="w-4 h-4" style={{ color: meta.color }} />
              <h3 className="font-semibold text-white">{meta.label}</h3>
              <span className="text-xs text-slate-500">{questions.length} question{questions.length !== 1 ? 's' : ''}</span>
            </div>
            <div className="space-y-2">
              {questions.map((q, i) => (
                <VivaQuestion key={i} index={i + 1} q={q} color={meta.color} />
              ))}
            </div>
          </div>
        );
      })}
    </div>
  );
}

function VivaQuestion({ index, q, color }) {
  const [open, setOpen] = useState(false);
  const diff = (q.difficulty || 'medium').toLowerCase();
  return (
    <div className="glass rounded-xl overflow-hidden">
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        className="w-full p-4 flex items-start justify-between gap-3 text-left hover:bg-slate-800/30"
      >
        <div className="flex-1">
          <p className="text-slate-100 font-medium leading-snug">
            <span className="text-slate-500 mr-1.5">Q{index}.</span>{q.question}
          </p>
          {q.tests && (
            <p className="text-xs text-slate-400 mt-1.5">
              <span className="uppercase tracking-widest text-[10px] text-slate-500 mr-1">Tests</span>· {q.tests}
            </p>
          )}
        </div>
        <div className="flex items-center gap-2 flex-shrink-0">
          <span className={cn('text-[10px] uppercase tracking-wider px-2 py-0.5 rounded-full border', DIFFICULTY_STYLE[diff] || DIFFICULTY_STYLE.medium)}>
            {diff}
          </span>
          <ChevronDown className={cn('w-4 h-4 text-slate-400 transition', open && 'rotate-180')} />
        </div>
      </button>
      <AnimatePresence>
        {open && (
          <motion.div
            initial={{ height: 0, opacity: 0 }}
            animate={{ height: 'auto', opacity: 1 }}
            exit={{ height: 0, opacity: 0 }}
            transition={{ duration: 0.2 }}
          >
            <div className="px-4 pb-4 pt-1">
              <div className="rounded-lg bg-slate-900/50 border-l-2 p-3" style={{ borderColor: color }}>
                <p className="text-xs uppercase tracking-widest text-slate-400 mb-1.5">Model answer</p>
                <p className="text-sm text-slate-200 leading-relaxed whitespace-pre-line">{q.model_answer || '—'}</p>
              </div>
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}

function HighlightBox({ tone, icon, title, children }) {
  const tones = {
    emerald: 'bg-emerald-500/10 border-emerald-500/30 text-emerald-200',
    amber: 'bg-amber-500/10 border-amber-500/30 text-amber-200',
  };
  return (
    <div className={cn('rounded-2xl p-4 border', tones[tone])}>
      <p className="text-xs uppercase tracking-widest flex items-center gap-1.5 opacity-80">
        {icon} {title}
      </p>
      <p className="text-slate-100 mt-1.5 text-sm leading-relaxed">{children || '—'}</p>
    </div>
  );
}

function SlideAccordion({ entry, accentColor }) {
  const [open, setOpen] = useState(false);
  const dims = entry.scores || {};
  return (
    <div className="glass rounded-xl overflow-hidden">
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        className="w-full p-4 flex items-center justify-between hover:bg-slate-800/30"
      >
        <div className="flex items-center gap-4">
          <span className="text-xs uppercase tracking-widest text-slate-400">Slide {entry.slide_number}</span>
          <span className="font-medium text-slate-200">
            Avg {avgScore(dims).toFixed(1)}/10
          </span>
        </div>
        <ChevronDown className={cn('w-4 h-4 text-slate-400 transition', open && 'rotate-180')} />
      </button>
      <AnimatePresence>
        {open && (
          <motion.div
            initial={{ height: 0, opacity: 0 }}
            animate={{ height: 'auto', opacity: 1 }}
            exit={{ height: 0, opacity: 0 }}
            transition={{ duration: 0.2 }}
          >
            <div className="px-5 pb-5 pt-1 space-y-4">
              <div className="grid grid-cols-1 md:grid-cols-2 gap-x-6 gap-y-3 text-sm">
                {Object.entries(dims).map(([k, v]) => (
                  <DimensionBar key={k} label={prettify(k)} value={Number(v)} color={accentColor} />
                ))}
              </div>
              {(entry.questions || []).length > 0 && (
                <div>
                  <p className="text-xs uppercase tracking-widest text-slate-400 mb-2">Questions you'd be asked</p>
                  <ul className="space-y-1.5 text-sm text-slate-200">
                    {entry.questions.map((q, i) => (
                      <li key={i} className="flex gap-2"><span className="text-blue-400">▸</span>{q}</li>
                    ))}
                  </ul>
                </div>
              )}
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                {(entry.strengths || []).length > 0 && (
                  <div className="rounded-lg bg-emerald-500/5 border border-emerald-500/20 p-3">
                    <p className="text-xs uppercase tracking-widest text-emerald-300 mb-1.5">Strengths</p>
                    <ul className="text-sm text-emerald-200 space-y-1">
                      {entry.strengths.map((s, i) => <li key={i}>• {s}</li>)}
                    </ul>
                  </div>
                )}
                {(entry.weaknesses || []).length > 0 && (
                  <div className="rounded-lg bg-amber-500/5 border border-amber-500/20 p-3">
                    <p className="text-xs uppercase tracking-widest text-amber-300 mb-1.5">Weaknesses</p>
                    <ul className="text-sm text-amber-200 space-y-1">
                      {entry.weaknesses.map((s, i) => <li key={i}>• {s}</li>)}
                    </ul>
                  </div>
                )}
              </div>
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}

function DimensionBar({ label, value, color }) {
  const pct = Math.max(0, Math.min(100, (value / 10) * 100));
  return (
    <div>
      <div className="flex items-center justify-between text-xs mb-1.5">
        <span className="text-slate-400">{label}</span>
        <motion.span
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          transition={{ delay: 0.2 }}
          className="text-slate-200 font-medium"
        >
          {value}/10
        </motion.span>
      </div>
      <div className="h-1.5 rounded-full bg-slate-800 overflow-hidden">
        <motion.div
          className="h-full rounded-full"
          initial={{ width: 0 }}
          animate={{ width: `${pct}%` }}
          transition={{ duration: 0.6, ease: 'easeOut', delay: 0.1 }}
          style={{ background: color }}
        />
      </div>
    </div>
  );
}

function prettify(k) {
  return k.split('_').map((w) => w[0].toUpperCase() + w.slice(1)).join(' ');
}

function avgScore(scores) {
  const vals = Object.values(scores || {}).map(Number).filter((n) => !Number.isNaN(n));
  if (!vals.length) return 0;
  return vals.reduce((a, b) => a + b, 0) / vals.length;
}

export default function Page() {
  return (
    <ProtectedRoute>
      <ReportInner />
    </ProtectedRoute>
  );
}
