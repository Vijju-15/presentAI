'use client';
import { useEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { useRouter } from 'next/navigation';
import Link from 'next/link';
import { motion, AnimatePresence } from 'framer-motion';
import {
  Sparkles, LogOut, FileBarChart2, Clock, CheckCircle2,
  AlertCircle, Edit2, Check, X, Plus, ChevronRight,
  LayoutGrid, TrendingUp, Activity, Trash2, AlertTriangle, Lightbulb,
} from 'lucide-react';
import ProtectedRoute from '@/components/ProtectedRoute';
import { getSupabase } from '@/lib/supabaseClient';
import { apiGet, apiPost, apiPatch, apiDelete } from '@/lib/api';

const STATUS_META = {
  complete:     { label: 'Complete',          color: 'text-emerald-300', bg: 'bg-emerald-500/12 border-emerald-500/30', dot: 'bg-emerald-400',  Icon: CheckCircle2, accent: 'from-emerald-500/20 to-emerald-500/0', border: 'border-t-emerald-500/60' },
  uploading:    { label: 'Uploading',          color: 'text-blue-300',    bg: 'bg-blue-500/12 border-blue-500/30',       dot: 'bg-blue-400',     Icon: Clock,        accent: 'from-blue-500/20 to-blue-500/0',    border: 'border-t-blue-500/60' },
  parsing:      { label: 'Parsing',            color: 'text-blue-300',    bg: 'bg-blue-500/12 border-blue-500/30',       dot: 'bg-blue-400',     Icon: Clock,        accent: 'from-blue-500/20 to-blue-500/0',    border: 'border-t-blue-500/60' },
  selecting:    { label: 'Select Personas',    color: 'text-amber-300',   bg: 'bg-amber-500/12 border-amber-500/30',     dot: 'bg-amber-400',    Icon: Clock,        accent: 'from-amber-500/20 to-amber-500/0',  border: 'border-t-amber-500/60' },
  briefing:     { label: 'Briefing',           color: 'text-amber-300',   bg: 'bg-amber-500/12 border-amber-500/30',     dot: 'bg-amber-400',    Icon: Clock,        accent: 'from-amber-500/20 to-amber-500/0',  border: 'border-t-amber-500/60' },
  presenting:   { label: 'Ready to Present',  color: 'text-teal-300',    bg: 'bg-teal-500/12 border-teal-500/30',       dot: 'bg-teal-400',     Icon: Clock,        accent: 'from-teal-500/20 to-teal-500/0',    border: 'border-t-teal-500/60' },
  transcribing: { label: 'Transcribing',       color: 'text-teal-300',    bg: 'bg-teal-500/12 border-teal-500/30',       dot: 'bg-teal-400',     Icon: Clock,        accent: 'from-teal-500/20 to-teal-500/0',    border: 'border-t-teal-500/60' },
  evaluating:   { label: 'Evaluating',         color: 'text-teal-300',    bg: 'bg-teal-500/12 border-teal-500/30',       dot: 'bg-teal-400',     Icon: Clock,        accent: 'from-teal-500/20 to-teal-500/0',    border: 'border-t-teal-500/60' },
  error:        { label: 'Error',              color: 'text-red-300',     bg: 'bg-red-500/12 border-red-500/30',         dot: 'bg-red-400',      Icon: AlertCircle,  accent: 'from-red-500/20 to-red-500/0',      border: 'border-t-red-500/60' },
};

const TARGET = {
  uploading:    (id) => `/session/${id}/upload`,
  parsing:      (id) => `/session/${id}/upload`,
  selecting:    (id) => `/session/${id}/personas`,
  briefing:     (id) => `/session/${id}/personas`,
  presenting:   (id) => `/session/${id}/present`,
  transcribing: (id) => `/session/${id}/processing`,
  evaluating:   (id) => `/session/${id}/processing`,
  complete:     (id) => `/session/${id}/report`,
  error:        (id) => `/session/${id}/upload`,
};

// ─── Session Card ─────────────────────────────────────────────────────────────

function SessionCard({ session, index, onTitleUpdate, onDelete }) {
  const router = useRouter();
  const [editing, setEditing] = useState(false);
  const [editTitle, setEditTitle] = useState('');
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState('');
  const [confirming, setConfirming] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState('');
  const [mounted, setMounted] = useState(false);
  const inputRef = useRef(null);
  const isSavingRef = useRef(false);

  // createPortal needs document — only available on the client after mount.
  useEffect(() => setMounted(true), []);

  // Close the delete modal on Escape (unless a delete is in flight).
  useEffect(() => {
    if (!confirming) return;
    const onKey = (e) => { if (e.key === 'Escape' && !deleting) cancelDelete(); };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [confirming, deleting]);

  const meta = STATUS_META[session.status] || STATUS_META.uploading;
  const { Icon } = meta;
  const href = (TARGET[session.status] || TARGET.uploading)(session.id);

  const date = new Date(session.created_at);
  const dateStr = date.toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' });
  const timeStr = date.toLocaleTimeString('en-US', { hour: '2-digit', minute: '2-digit' });

  function startEdit(e) {
    e.stopPropagation();
    setEditTitle(session.title);
    setSaveError('');
    setEditing(true);
    setTimeout(() => {
      inputRef.current?.focus();
      inputRef.current?.select();
    }, 0);
  }

  function cancelEdit(e) {
    e?.stopPropagation();
    setEditing(false);
    setSaveError('');
  }

  async function doSave(e) {
    e?.stopPropagation();
    if (isSavingRef.current) return;
    const trimmed = editTitle.trim();
    if (!trimmed) { cancelEdit(); return; }
    // Same title — just close without calling API
    if (trimmed === session.title) { setEditing(false); return; }

    isSavingRef.current = true;
    setSaving(true);
    setSaveError('');
    try {
      await apiPatch(`/api/sessions/${session.id}`, { title: trimmed });
      onTitleUpdate(session.id, trimmed);
      setEditing(false);
    } catch (err) {
      setSaveError(err?.message || 'Save failed — try again');
    } finally {
      setSaving(false);
      isSavingRef.current = false;
    }
  }

  function handleKeyDown(e) {
    if (e.key === 'Enter') { e.preventDefault(); doSave(e); }
    if (e.key === 'Escape') cancelEdit(e);
  }

  function startDelete(e) {
    e.stopPropagation();
    setDeleteError('');
    setConfirming(true);
  }

  function cancelDelete(e) {
    e?.stopPropagation();
    if (deleting) return;
    setConfirming(false);
    setDeleteError('');
  }

  async function confirmDelete(e) {
    e?.stopPropagation();
    if (deleting) return;
    setDeleting(true);
    setDeleteError('');
    try {
      await onDelete(session.id);
      // Success → parent removes this card from the list (it unmounts).
    } catch (err) {
      setDeleteError(err?.message || 'Delete failed — try again');
      setDeleting(false);
    }
  }

  return (
    <motion.div
      layout
      initial={{ opacity: 0, y: 24 }}
      animate={{ opacity: 1, y: 0 }}
      exit={{ opacity: 0, scale: 0.85, transition: { duration: 0.2 } }}
      transition={{ duration: 0.35, delay: index * 0.07, ease: 'easeOut', layout: { duration: 0.25, ease: 'easeOut' } }}
      className="group relative"
    >
      {/* Edit + delete actions — top-right, appear on hover */}
      {!editing && !confirming && (
        <div className="absolute top-3 right-3 z-20 flex items-center gap-1
                        opacity-0 group-hover:opacity-100 transition-all duration-200">
          <button
            onClick={startEdit}
            title="Rename"
            className="p-1.5 rounded-lg bg-slate-800/90 text-slate-400
                       hover:text-white hover:bg-slate-700 transition-colors shadow-sm"
          >
            <Edit2 className="w-3.5 h-3.5" />
          </button>
          <button
            onClick={startDelete}
            title="Delete session"
            className="p-1.5 rounded-lg bg-slate-800/90 text-slate-400
                       hover:text-red-300 hover:bg-red-500/20 transition-colors shadow-sm"
          >
            <Trash2 className="w-3.5 h-3.5" />
          </button>
        </div>
      )}

      {/* Delete confirmation — centered modal, portaled to <body> so the card's
          framer-motion transforms don't reposition the fixed overlay. */}
      {mounted && createPortal(
        <AnimatePresence>
          {confirming && (
            <motion.div
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              onClick={cancelDelete}
              className="fixed inset-0 z-[70] bg-black/60 backdrop-blur-sm flex items-center justify-center p-4"
            >
              <motion.div
                initial={{ opacity: 0, scale: 0.92, y: 12 }}
                animate={{ opacity: 1, scale: 1, y: 0 }}
                exit={{ opacity: 0, scale: 0.92, y: 12 }}
                transition={{ type: 'spring', stiffness: 320, damping: 26 }}
                onClick={(e) => e.stopPropagation()}
                role="dialog"
                aria-modal="true"
                className="glass rounded-2xl border border-red-500/30 w-full max-w-md p-6 text-center
                           shadow-[0_24px_70px_rgba(0,0,0,0.55)]"
              >
                <div className="w-12 h-12 rounded-full bg-red-500/15 flex items-center justify-center mx-auto mb-4">
                  <AlertTriangle className="w-6 h-6 text-red-300" />
                </div>
                <h3 className="text-white font-semibold text-lg">Delete this session?</h3>
                <p className="text-slate-400 text-sm mt-2 leading-relaxed">
                  “{session.title}” and its report will be permanently removed. This can’t be undone.
                </p>
                {deleteError && <p className="text-red-300 text-sm mt-3">{deleteError}</p>}
                <div className="flex items-center justify-center gap-3 mt-6">
                  <button
                    onClick={confirmDelete}
                    disabled={deleting}
                    className="px-5 py-2.5 rounded-lg bg-red-500/90 text-white text-sm font-semibold
                               hover:bg-red-500 transition-colors disabled:opacity-50
                               flex items-center gap-2"
                  >
                    {deleting
                      ? <span className="block w-4 h-4 border-2 border-white/40 border-t-white rounded-full animate-spin" />
                      : <Trash2 className="w-4 h-4" />}
                    {deleting ? 'Deleting…' : 'Delete'}
                  </button>
                  <button
                    onClick={cancelDelete}
                    disabled={deleting}
                    className="px-5 py-2.5 rounded-lg bg-slate-700/70 text-slate-200 text-sm font-medium
                               hover:bg-slate-700 transition-colors disabled:opacity-50"
                  >
                    Cancel
                  </button>
                </div>
              </motion.div>
            </motion.div>
          )}
        </AnimatePresence>,
        document.body
      )}

      <div
        onClick={() => !editing && !confirming && router.push(href)}
        className={`relative glass rounded-2xl overflow-hidden cursor-pointer
          border border-slate-700/60 border-t-2 ${meta.border}
          transition-all duration-250
          hover:border-slate-600/70 hover:shadow-[0_8px_32px_rgba(0,0,0,0.35)]
          hover:-translate-y-1
          ${editing ? 'ring-1 ring-blue-500/50 cursor-default' : ''}`}
      >
        {/* Top gradient accent */}
        <div className={`absolute inset-x-0 top-0 h-20 bg-gradient-to-b ${meta.accent} pointer-events-none`} />

        <div className="relative p-5">
          {/* Header row: icon + status badge */}
          <div className="flex items-start justify-between mb-4">
            <div className={`w-10 h-10 rounded-xl flex items-center justify-center
              ${meta.bg} border ${session.status === 'complete' ? 'border-emerald-500/40' : 'border-slate-600/40'}`}>
              <Icon className={`w-5 h-5 ${meta.color}`} />
            </div>
            <span className={`text-xs px-2.5 py-1 rounded-full border flex items-center gap-1.5 ${meta.bg} ${meta.color}`}>
              <span className={`w-1.5 h-1.5 rounded-full ${meta.dot}`} />
              {meta.label}
            </span>
          </div>

          {/* Title */}
          {editing ? (
            <div onClick={(e) => e.stopPropagation()} className="mb-3">
              <div className="flex items-center gap-1.5">
                <input
                  ref={inputRef}
                  value={editTitle}
                  onChange={(e) => setEditTitle(e.target.value)}
                  onKeyDown={handleKeyDown}
                  maxLength={100}
                  className="flex-1 bg-slate-900/80 border border-blue-500/60 rounded-lg px-2.5 py-1.5
                             text-white text-sm font-semibold outline-none focus:border-blue-400"
                />
                <button
                  onClick={doSave}
                  disabled={saving}
                  title="Save"
                  className="p-1.5 rounded-lg bg-blue-500/20 text-blue-300 hover:bg-blue-500/40
                             transition-colors disabled:opacity-40"
                >
                  {saving
                    ? <span className="block w-3.5 h-3.5 border-2 border-blue-300/40 border-t-blue-300 rounded-full animate-spin" />
                    : <Check className="w-3.5 h-3.5" />}
                </button>
                <button
                  onClick={cancelEdit}
                  title="Cancel"
                  className="p-1.5 rounded-lg bg-slate-700/60 text-slate-400 hover:text-white transition-colors"
                >
                  <X className="w-3.5 h-3.5" />
                </button>
              </div>
              {saveError && (
                <p className="mt-1.5 text-xs text-red-300">{saveError}</p>
              )}
            </div>
          ) : (
            <h3 className="font-semibold text-white text-base leading-snug mb-3 pr-6 line-clamp-2">
              {session.title}
            </h3>
          )}

          {/* Divider */}
          <div className="h-px bg-slate-700/50 mb-3" />

          {/* Meta row */}
          <div className="flex items-center justify-between text-xs text-slate-400">
            <div className="space-y-0.5">
              <p>{dateStr} · {timeStr}</p>
              <p className="text-slate-500">
                {session.slide_count ? `${session.slide_count} slides` : 'No slides'}
                {session.personas_selected?.length
                  ? ` · ${session.personas_selected.length} evaluator${session.personas_selected.length !== 1 ? 's' : ''}`
                  : ''}
              </p>
            </div>
            {session.status === 'complete' ? (
              <span className="text-emerald-400/80 font-medium flex items-center gap-0.5">
                Report <ChevronRight className="w-3.5 h-3.5" />
              </span>
            ) : (
              <span className={`font-medium flex items-center gap-0.5 ${meta.color}`}>
                Continue <ChevronRight className="w-3.5 h-3.5" />
              </span>
            )}
          </div>
        </div>
      </div>
    </motion.div>
  );
}

// ─── Stat Chip ────────────────────────────────────────────────────────────────

function StatChip({ icon: Icon, value, label, color }) {
  return (
    <div className={`glass rounded-xl px-4 py-3 flex items-center gap-3 border border-slate-700/50`}>
      <div className={`w-8 h-8 rounded-lg flex items-center justify-center ${color}`}>
        <Icon className="w-4 h-4" />
      </div>
      <div>
        <p className="text-lg font-bold leading-none">{value}</p>
        <p className="text-xs text-slate-400 mt-0.5">{label}</p>
      </div>
    </div>
  );
}

// ─── Main Dashboard ───────────────────────────────────────────────────────────

function Dashboard() {
  const router = useRouter();
  const [sessions, setSessions] = useState([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [user, setUser] = useState(null);
  const [limitStatus, setLimitStatus] = useState(null); // { used, limit, remaining, resetAt }
  const [countdown, setCountdown] = useState('');
  const countdownInterval = useRef(0);

  useEffect(() => {
    refresh();
    fetchLimitStatus();
    const sb = getSupabase();
    sb.auth.getUser().then(({ data }) => setUser(data?.user || null));
  }, []);

  // Live "Resets in HH:MM:SS" countdown once the daily session limit is hit.
  useEffect(() => {
    clearInterval(countdownInterval.current);
    if (!limitStatus || limitStatus.remaining > 0 || !limitStatus.resetAt) {
      setCountdown('');
      return;
    }
    // Counts ticks spent at zero. `next_reset_utc` on the backend is a fixed
    // 4:00 AM IST boundary, so if the client clock reaches zero slightly
    // ahead of the server (routine clock/network skew), the re-fetch below
    // can come back bit-for-bit identical (`remaining: 0`, same `resetAt`).
    // Identical values mean this effect's deps won't change, so it won't
    // re-run on its own — instead of relying on that, we keep this interval
    // alive and keep polling every few seconds until the server actually
    // crosses the boundary and returns fresh data (at which point the deps
    // genuinely change and this effect reruns, clearing the interval below).
    let zeroPolls = 0;
    function tick() {
      const msLeft = new Date(limitStatus.resetAt).getTime() - Date.now();
      if (msLeft <= 0) {
        setCountdown('00:00:00');
        if (zeroPolls % 3 === 0) fetchLimitStatus();
        zeroPolls++;
        return;
      }
      const totalSeconds = Math.floor(msLeft / 1000);
      const h = Math.floor(totalSeconds / 3600).toString().padStart(2, '0');
      const m = Math.floor((totalSeconds % 3600) / 60).toString().padStart(2, '0');
      const s = Math.floor(totalSeconds % 60).toString().padStart(2, '0');
      setCountdown(`${h}:${m}:${s}`);
    }
    tick();
    countdownInterval.current = setInterval(tick, 1000);
    return () => clearInterval(countdownInterval.current);
  }, [limitStatus?.remaining, limitStatus?.resetAt]);

  async function refresh() {
    try {
      const data = await apiGet('/api/sessions');
      setSessions(Array.isArray(data) ? data : []);
    } catch (e) {
      setError(e.message);
    }
  }

  async function fetchLimitStatus() {
    try {
      const data = await apiGet('/api/sessions/limit-status');
      setLimitStatus({
        used: data.used,
        limit: data.limit,
        remaining: data.remaining,
        resetAt: data.reset_at,
      });
    } catch {
      // Non-fatal — the dashboard still works without the quota indicator.
    }
  }

  async function handleNewSession() {
    if (busy) return;
    setBusy(true);
    setError(null);
    try {
      const now = new Date();
      const placeholder = `Session ${now.toLocaleDateString('en-US', { month: 'short', day: 'numeric' })}`;
      const sess = await apiPost('/api/sessions', { title: placeholder });
      router.push(`/session/${sess.id}/upload`);
    } catch (err) {
      if (err.status === 429) {
        // Race-condition safety net (e.g. two open tabs): the button should
        // already be disabled by then, but if we still got a 429, fall into
        // the same disabled/countdown state instead of a generic error.
        const detail = err.body?.detail || {};
        setLimitStatus((prev) => ({
          used: detail.used ?? prev?.used ?? 0,
          limit: detail.limit ?? prev?.limit ?? 0,
          remaining: 0,
          resetAt: detail.reset_at ?? prev?.resetAt ?? null,
        }));
      } else {
        setError(err.message);
      }
      setBusy(false);
    }
  }

  function handleTitleUpdate(id, newTitle) {
    setSessions((prev) => prev.map((s) => s.id === id ? { ...s, title: newTitle } : s));
  }

  async function handleDelete(id) {
    // Throws on failure so the card can surface the error; on success we drop it.
    await apiDelete(`/api/sessions/${id}`);
    setSessions((prev) => prev.filter((s) => s.id !== id));
  }

  async function signOut() {
    const sb = getSupabase();
    await sb.auth.signOut();
    router.replace('/auth');
  }

  const completedCount = sessions.filter((s) => s.status === 'complete').length;
  const inProgressCount = sessions.filter((s) => s.status !== 'complete' && s.status !== 'error').length;
  const limitReached = !!limitStatus && limitStatus.remaining <= 0;

  return (
    <main className="min-h-screen relative">
      {/* Nav */}
      <nav className="px-8 py-5 flex justify-between items-center max-w-6xl mx-auto">
        <Link href="/" className="flex items-center gap-2 group">
          <Sparkles className="w-6 h-6 text-blue-400 group-hover:text-teal-400 transition-colors duration-300" />
          <span className="font-bold text-lg">PresentAI</span>
        </Link>
        <div className="flex items-center gap-4">
          <span className="text-sm text-slate-400 hidden md:block">{user?.email}</span>
          <Link
            href="/feedback"
            className="flex items-center gap-1.5 px-3.5 py-1.5 rounded-full bg-amber-500/15 border border-amber-500/30
                       text-amber-300 text-sm font-medium hover:bg-amber-500/25 hover:text-amber-200
                       transition-all duration-200"
          >
            <Lightbulb className="w-4 h-4" /> Suggest a Feature
          </Link>
          <button
            onClick={signOut}
            className="text-slate-300 hover:text-white text-sm flex items-center gap-1.5 px-3 py-1.5
                       rounded-lg hover:bg-slate-800/60 transition-all duration-200"
          >
            <LogOut className="w-4 h-4" /> Sign out
          </button>
        </div>
      </nav>

      {/* Hero — centered button */}
      <motion.section
        initial={{ opacity: 0, y: 24 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.4 }}
        className="max-w-6xl mx-auto px-8 mt-8 mb-12 flex flex-col items-center text-center"
      >
        <p className="text-slate-400 text-xs font-semibold uppercase tracking-widest mb-5">
          Ready to practice?
        </p>
        {limitStatus && (
          <p className="text-slate-500 text-xs mb-3">
            {limitStatus.used} of {limitStatus.limit} sessions used today
          </p>
        )}
        <button
          onClick={handleNewSession}
          disabled={busy || limitReached}
          className="group relative px-14 py-5 rounded-2xl font-bold text-lg text-white
                     bg-gradient-to-r from-blue-600 to-teal-500
                     shadow-[0_0_48px_rgba(26,86,219,0.40)]
                     hover:shadow-[0_0_72px_rgba(26,86,219,0.60)]
                     hover:scale-[1.04] active:scale-[0.98]
                     transition-all duration-300 disabled:opacity-60 disabled:cursor-not-allowed"
        >
          <span className="flex items-center gap-3">
            <Plus className="w-5 h-5 group-hover:rotate-90 transition-transform duration-300" />
            {busy ? 'Starting…' : limitReached ? 'Daily limit reached' : 'Start New Session'}
          </span>
          <span className="absolute inset-0 rounded-2xl bg-white/0 group-hover:bg-white/5 transition-colors duration-300" />
        </button>
        {limitReached ? (
          <p className="text-amber-300 text-xs mt-4 font-mono tracking-wide">
            Resets in {countdown || '--:--:--'}
          </p>
        ) : (
          <p className="text-slate-500 text-xs mt-4">
            Upload slides · Record your narration · Get AI-powered feedback
          </p>
        )}
      </motion.section>

      {/* Sessions section */}
      <section className="max-w-6xl mx-auto px-8 pb-16">

        {/* Stats chips — only show when there are sessions */}
        {sessions.length > 0 && (
          <motion.div
            initial={{ opacity: 0, y: 12 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: 0.15, duration: 0.3 }}
            className="flex flex-wrap gap-3 mb-8"
          >
            <StatChip icon={LayoutGrid}   value={sessions.length}   label="Total sessions"  color="bg-blue-500/15 text-blue-300" />
            <StatChip icon={CheckCircle2} value={completedCount}    label="Completed"        color="bg-emerald-500/15 text-emerald-300" />
            <StatChip icon={Activity}     value={inProgressCount}   label="In progress"      color="bg-amber-500/15 text-amber-300" />
          </motion.div>
        )}

        {/* Header */}
        <motion.div
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          transition={{ delay: 0.1 }}
          className="flex items-center justify-between mb-6"
        >
          <div>
            <h2 className="text-2xl font-bold">Your sessions</h2>
            <p className="text-slate-400 text-sm mt-0.5">
              {sessions.length === 0
                ? 'No sessions yet'
                : `${sessions.length} session${sessions.length !== 1 ? 's' : ''}`}
            </p>
          </div>
          {sessions.length > 0 && (
            <button
              onClick={refresh}
              className="text-xs text-slate-400 hover:text-white transition-colors duration-200 flex items-center gap-1.5"
            >
              <TrendingUp className="w-3.5 h-3.5" /> Refresh
            </button>
          )}
        </motion.div>

        {/* Error */}
        <AnimatePresence>
          {error && (
            <motion.p
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              className="mb-6 text-sm text-red-300 bg-red-500/10 border border-red-500/30 px-3 py-2 rounded-lg"
            >
              {error}
            </motion.p>
          )}
        </AnimatePresence>

        {/* Grid */}
        {sessions.length === 0 ? (
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            transition={{ delay: 0.2 }}
            className="glass rounded-2xl p-14 text-center border border-dashed border-slate-700/60"
          >
            <motion.div
              animate={{ y: [0, -6, 0] }}
              transition={{ duration: 2.5, repeat: Infinity, ease: 'easeInOut' }}
            >
              <FileBarChart2 className="w-12 h-12 mx-auto text-slate-600 mb-3" />
            </motion.div>
            <p className="text-slate-400">Your sessions will appear here.</p>
            <p className="text-slate-600 text-sm mt-1">Click "Start New Session" to begin.</p>
          </motion.div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            <AnimatePresence>
              {sessions.map((s, i) => (
                <SessionCard
                  key={s.id}
                  session={s}
                  index={i}
                  onTitleUpdate={handleTitleUpdate}
                  onDelete={handleDelete}
                />
              ))}
            </AnimatePresence>
          </div>
        )}
      </section>
    </main>
  );
}

export default function Page() {
  return (
    <ProtectedRoute>
      <Dashboard />
    </ProtectedRoute>
  );
}
