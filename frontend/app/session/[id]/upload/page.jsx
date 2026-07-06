'use client';
import { useState } from 'react';
import { useDropzone } from 'react-dropzone';
import { useRouter, useParams } from 'next/navigation';
import Link from 'next/link';
import { motion, AnimatePresence } from 'framer-motion';
import { Sparkles, UploadCloud, FileText, ArrowRight, CheckCircle2, X } from 'lucide-react';
import ProtectedRoute from '@/components/ProtectedRoute';
import { apiPostForm } from '@/lib/api';

function UploadPageInner() {
  const { id } = useParams();
  const router = useRouter();
  const [file, setFile] = useState(null);
  const [progress, setProgress] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  const onDrop = (accepted, rejected) => {
    setError(null);
    if (rejected?.length) {
      setError('Only .pptx and .pdf files are accepted.');
      return;
    }
    if (accepted?.[0]) setFile(accepted[0]);
  };

  const { getRootProps, getInputProps, isDragActive } = useDropzone({
    onDrop,
    multiple: false,
    accept: {
      'application/vnd.openxmlformats-officedocument.presentationml.presentation': ['.pptx'],
      'application/pdf': ['.pdf'],
    },
  });

  async function startUpload() {
    if (!file) return;
    setBusy(true);
    setError(null);
    setProgress(10);
    try {
      const fd = new FormData();
      fd.append('file', file);
      fd.append('session_id', id);
      const tick = setInterval(() => setProgress((p) => Math.min(p + 7, 88)), 350);
      await apiPostForm('/api/upload/pptx-or-pdf', fd);
      clearInterval(tick);
      setProgress(100);
      router.push(`/session/${id}/personas`);
    } catch (err) {
      setError(err.message);
      setBusy(false);
      setProgress(0);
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
      <nav className="max-w-5xl mx-auto mb-10 flex items-center justify-between">
        <Link href="/dashboard" className="flex items-center gap-2 group">
          <Sparkles className="w-6 h-6 text-blue-400 group-hover:text-teal-400 transition-colors duration-300" />
          <span className="font-bold text-lg">PresentAI</span>
        </Link>
        <div className="flex items-center gap-2 text-sm text-slate-400">
          <span className="px-2.5 py-1 rounded-full bg-blue-500/15 text-blue-300 text-xs font-medium">Step 1 of 4</span>
          <span>Upload</span>
        </div>
      </nav>

      <section className="max-w-3xl mx-auto">
        <motion.div
          initial={{ opacity: 0, y: 8 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: 0.1, duration: 0.3 }}
        >
          <h1 className="text-3xl md:text-4xl font-bold mb-1">Upload your presentation</h1>
          <p className="text-slate-400 mb-8">
            Accepted formats: <span className="text-slate-200">.pptx</span> or{' '}
            <span className="text-slate-200">.pdf</span> · 15–20 slides recommended · Max 20
          </p>
        </motion.div>

        {/* Dropzone */}
        <motion.div
          initial={{ opacity: 0, scale: 0.98 }}
          animate={{ opacity: 1, scale: 1 }}
          transition={{ delay: 0.15, duration: 0.3 }}
        >
          <div
            {...getRootProps()}
            className={`relative glass rounded-2xl border-2 border-dashed cursor-pointer p-12 text-center
              transition-all duration-300 overflow-hidden
              ${isDragActive
                ? 'border-blue-400 bg-blue-500/8 shadow-[0_0_40px_rgba(26,86,219,0.2)]'
                : 'border-slate-700 hover:border-blue-500/50 hover:shadow-[0_0_24px_rgba(26,86,219,0.1)]'
              }`}
          >
            <input {...getInputProps()} />

            {/* Drag-active shimmer overlay */}
            {isDragActive && (
              <motion.div
                initial={{ opacity: 0 }}
                animate={{ opacity: 1 }}
                className="absolute inset-0 bg-gradient-to-br from-blue-600/5 to-teal-500/5 pointer-events-none"
              />
            )}

            <AnimatePresence mode="wait">
              {file ? (
                <motion.div
                  key="file"
                  initial={{ opacity: 0, scale: 0.9 }}
                  animate={{ opacity: 1, scale: 1 }}
                  exit={{ opacity: 0, scale: 0.9 }}
                  transition={{ duration: 0.2 }}
                  className="flex flex-col items-center gap-3"
                >
                  <div className="w-14 h-14 rounded-full bg-emerald-500/15 flex items-center justify-center">
                    <CheckCircle2 className="w-7 h-7 text-emerald-400" />
                  </div>
                  <div>
                    <p className="text-white font-semibold flex items-center justify-center gap-2">
                      <FileText className="w-4 h-4 text-emerald-400" />
                      {file.name}
                    </p>
                    <p className="text-sm text-slate-400 mt-1">{(file.size / 1024 / 1024).toFixed(2)} MB</p>
                  </div>
                  <button
                    onClick={(e) => { e.stopPropagation(); setFile(null); }}
                    className="text-xs text-slate-500 hover:text-slate-300 flex items-center gap-1 transition-colors"
                  >
                    <X className="w-3 h-3" /> Remove
                  </button>
                </motion.div>
              ) : (
                <motion.div
                  key="empty"
                  initial={{ opacity: 0 }}
                  animate={{ opacity: 1 }}
                  exit={{ opacity: 0 }}
                  transition={{ duration: 0.2 }}
                >
                  <motion.div
                    animate={isDragActive ? { scale: 1.15, y: -4 } : { scale: 1, y: 0 }}
                    transition={{ type: 'spring', stiffness: 300, damping: 20 }}
                    className="w-14 h-14 rounded-full bg-blue-500/15 flex items-center justify-center mx-auto mb-4"
                  >
                    <UploadCloud className="w-7 h-7 text-blue-400" />
                  </motion.div>
                  <p className="text-white font-medium">
                    {isDragActive ? 'Drop it here…' : 'Drag & drop or click to choose a file'}
                  </p>
                  <p className="text-slate-500 text-sm mt-1">We'll parse slides and prepare them for narration.</p>
                </motion.div>
              )}
            </AnimatePresence>
          </div>
        </motion.div>

        {/* Error */}
        <AnimatePresence>
          {error && (
            <motion.p
              initial={{ opacity: 0, y: -8 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0 }}
              className="mt-4 text-sm text-red-300 bg-red-500/10 border border-red-500/30 px-3 py-2 rounded-lg"
            >
              {error}
            </motion.p>
          )}
        </AnimatePresence>

        {/* Progress bar */}
        <AnimatePresence>
          {busy && (
            <motion.div
              initial={{ opacity: 0, height: 0 }}
              animate={{ opacity: 1, height: 'auto' }}
              exit={{ opacity: 0 }}
              className="mt-5 overflow-hidden"
            >
              <div className="h-2 rounded-full bg-slate-800 overflow-hidden">
                <motion.div
                  className="h-full rounded-full bg-gradient-to-r from-blue-500 to-teal-500 shadow-[0_0_8px_rgba(13,148,136,0.5)]"
                  initial={{ width: '10%' }}
                  animate={{ width: `${progress}%` }}
                  transition={{ duration: 0.3 }}
                />
              </div>
              <p className="text-xs text-slate-400 mt-2">
                {progress < 100 ? 'Uploading and parsing slides…' : 'Done — redirecting'}
              </p>
            </motion.div>
          )}
        </AnimatePresence>

        {/* Continue button */}
        <motion.div
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          transition={{ delay: 0.25 }}
          className="mt-8 flex justify-end"
        >
          <button
            onClick={startUpload}
            disabled={!file || busy}
            className="px-7 py-3 rounded-xl bg-gradient-to-r from-blue-500 to-teal-500 text-white font-semibold
                       flex items-center gap-2 disabled:opacity-40 hover:opacity-90 hover:scale-[1.02]
                       transition-all duration-200 shadow-[0_0_20px_rgba(26,86,219,0.25)]
                       hover:shadow-[0_0_32px_rgba(26,86,219,0.4)]"
          >
            Continue <ArrowRight className="w-4 h-4" />
          </button>
        </motion.div>
      </section>
    </motion.main>
  );
}

export default function Page() {
  return (
    <ProtectedRoute>
      <UploadPageInner />
    </ProtectedRoute>
  );
}
