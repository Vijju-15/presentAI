'use client';
import { useEffect, useRef, useState } from 'react';
import { useRouter, useParams } from 'next/navigation';
import Link from 'next/link';
import { Sparkles, Mic, Play, ChevronRight, StopCircle, Upload } from 'lucide-react';
import ProtectedRoute from '@/components/ProtectedRoute';
import SlideViewer from '@/components/SlideViewer';
import WaveformCanvas from '@/components/WaveformCanvas';
import { apiGet, apiPostForm } from '@/lib/api';

const PREFERRED_MIME = ['audio/webm;codecs=opus', 'audio/webm', 'audio/mp4', 'audio/ogg'];

function PresentInner() {
  const router = useRouter();
  const { id } = useParams();
  const [slides, setSlides] = useState([]);
  const [current, setCurrent] = useState(0); // 0-indexed
  const [state, setState] = useState('idle'); // idle | recording | finished | uploading
  const [elapsed, setElapsed] = useState(0);
  const [error, setError] = useState(null);

  const mediaRecorder = useRef(null);
  const audioChunks = useRef([]);
  const timeLog = useRef([]); // [{slide, start_seconds}]
  const startTime = useRef(0);
  const analyser = useRef(null);
  const audioCtx = useRef(null);
  const stream = useRef(null);
  const timerInterval = useRef(0);
  const [analyserNode, setAnalyserNode] = useState(null);

  // load slides
  useEffect(() => {
    apiGet(`/api/sessions/${id}`)
      .then((s) => setSlides((s.slides || []).sort((a, b) => a.slide_number - b.slide_number)))
      .catch((e) => setError(e.message));
  }, [id]);

  useEffect(() => () => cleanup(), []);

  function cleanup() {
    clearInterval(timerInterval.current);
    if (stream.current) stream.current.getTracks().forEach((t) => t.stop());
    if (audioCtx.current) audioCtx.current.close().catch(() => {});
  }

  async function startRecording() {
    setError(null);
    try {
      stream.current = await navigator.mediaDevices.getUserMedia({ audio: true });
    } catch (err) {
      setError('Microphone permission denied. Please allow microphone access for this site and reload.');
      return;
    }
    let mimeType = '';
    for (const m of PREFERRED_MIME) {
      if (typeof MediaRecorder !== 'undefined' && MediaRecorder.isTypeSupported(m)) {
        mimeType = m;
        break;
      }
    }
    try {
      mediaRecorder.current = new MediaRecorder(stream.current, mimeType ? { mimeType } : undefined);
    } catch (err) {
      setError(`MediaRecorder failed: ${err.message}`);
      return;
    }
    audioChunks.current = [];
    timeLog.current = [];
    mediaRecorder.current.ondataavailable = (e) => {
      if (e.data && e.data.size > 0) audioChunks.current.push(e.data);
    };

    // Audio analyser for waveform
    audioCtx.current = new (window.AudioContext || window.webkitAudioContext)();
    const src = audioCtx.current.createMediaStreamSource(stream.current);
    analyser.current = audioCtx.current.createAnalyser();
    analyser.current.fftSize = 256;
    src.connect(analyser.current);
    setAnalyserNode(analyser.current);

    mediaRecorder.current.start(250);
    startTime.current = Date.now();
    logSlideSwitch(1);
    setState('recording');
    setCurrent(0);
    setElapsed(0);
    timerInterval.current = setInterval(
      () => setElapsed((Date.now() - startTime.current) / 1000),
      200,
    );
  }

  function logSlideSwitch(slideNumber) {
    const t = (Date.now() - startTime.current) / 1000;
    timeLog.current.push({ slide: slideNumber, start_seconds: parseFloat(t.toFixed(2)) });
  }

  function nextSlide() {
    if (current + 1 >= slides.length) return;
    const next = current + 1;
    setCurrent(next);
    logSlideSwitch(slides[next].slide_number);
  }

  async function finishRecording() {
    if (!mediaRecorder.current) return;
    mediaRecorder.current.stop();
    await new Promise((r) => setTimeout(r, 300)); // let final chunk arrive
    clearInterval(timerInterval.current);
    if (stream.current) stream.current.getTracks().forEach((t) => t.stop());
    setState('finished');
  }

  async function uploadRecording() {
    setState('uploading');
    setError(null);
    try {
      const mime = audioChunks.current[0]?.type || 'audio/webm';
      const blob = new Blob(audioChunks.current, { type: mime });
      const ext = mime.includes('mp4') ? 'mp4' : mime.includes('ogg') ? 'ogg' : 'webm';
      const fd = new FormData();
      fd.append('audio', blob, `recording.${ext}`);
      fd.append('time_log', JSON.stringify(timeLog.current));
      fd.append('session_id', id);
      await apiPostForm('/api/recording/upload', fd);
      router.push(`/session/${id}/processing`);
    } catch (err) {
      setError(err.message);
      setState('finished');
    }
  }

  const slide = slides[current];
  const onLastSlide = current >= slides.length - 1;
  const minutes = Math.floor(elapsed / 60).toString().padStart(2, '0');
  const seconds = Math.floor(elapsed % 60).toString().padStart(2, '0');

  return (
    <main className="min-h-screen px-6 py-6 flex flex-col">
      <nav className="max-w-7xl w-full mx-auto mb-6 flex items-center justify-between">
        <Link href="/dashboard" className="flex items-center gap-2">
          <Sparkles className="w-6 h-6 text-blue-400" />
          <span className="font-bold text-lg">PresentAI</span>
        </Link>
        <span className="text-sm text-slate-400">Step 3 of 4 · Present</span>
      </nav>

      <section className="max-w-7xl w-full mx-auto flex-1 grid grid-cols-1 lg:grid-cols-5 gap-6 min-h-[70vh]">
        <div className="lg:col-span-3">
          <SlideViewer slide={slide} currentNumber={slide?.slide_number ?? '–'} total={slides.length || '–'} />
        </div>

        <div className="lg:col-span-2 flex flex-col gap-5">
          <div className="glass rounded-2xl p-6">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-3">
                {state === 'recording' ? (
                  <div className="rec-dot" />
                ) : (
                  <Mic className="w-5 h-5 text-slate-400" />
                )}
                <div>
                  <p className="text-xs uppercase tracking-widest text-slate-400">
                    {state === 'recording' ? 'Recording' : state === 'finished' ? 'Stopped' : 'Ready'}
                  </p>
                  <p className="text-3xl font-mono text-white">{minutes}:{seconds}</p>
                </div>
              </div>
              <div className="text-right">
                <p className="text-xs uppercase tracking-widest text-slate-400">Slide</p>
                <p className="text-3xl font-bold text-white">
                  {(slide?.slide_number ?? '–')} <span className="text-slate-500 text-lg">/ {slides.length || '–'}</span>
                </p>
              </div>
            </div>
            <div className="mt-5">
              <WaveformCanvas analyser={analyserNode} active={state === 'recording'} />
            </div>
          </div>

          <div className="glass rounded-2xl p-6 flex flex-col gap-3">
            {state === 'idle' && (
              <button
                onClick={startRecording}
                disabled={slides.length === 0}
                className="w-full py-4 rounded-xl bg-gradient-to-r from-blue-500 to-teal-500 text-white font-semibold flex items-center justify-center gap-2 disabled:opacity-50"
              >
                <Play className="w-5 h-5" /> Start Presentation
              </button>
            )}
            {state === 'recording' && (
              <>
                <button
                  onClick={nextSlide}
                  disabled={onLastSlide}
                  className="w-full py-4 rounded-xl bg-blue-500 text-white font-semibold flex items-center justify-center gap-2 disabled:opacity-40"
                >
                  Next Slide <ChevronRight className="w-5 h-5" />
                </button>
                <button
                  onClick={finishRecording}
                  className="w-full py-4 rounded-xl bg-red-500/90 hover:bg-red-500 text-white font-semibold flex items-center justify-center gap-2"
                >
                  <StopCircle className="w-5 h-5" /> Finish Presentation
                </button>
              </>
            )}
            {state === 'finished' && (
              <button
                onClick={uploadRecording}
                className="w-full py-4 rounded-xl bg-gradient-to-r from-blue-500 to-teal-500 text-white font-semibold flex items-center justify-center gap-2"
              >
                <Upload className="w-5 h-5" /> Upload & evaluate
              </button>
            )}
            {state === 'uploading' && (
              <div className="text-center text-slate-300 text-sm py-4 animate-pulse">
                Uploading audio…
              </div>
            )}
            {error && (
              <p className="text-sm text-red-300 bg-red-500/10 border border-red-500/30 px-3 py-2 rounded-lg mt-2">
                {error}
              </p>
            )}
          </div>

          <div className="text-xs text-slate-500">
            Tip: speak naturally — we transcribe with word-level timing and map your speech back to each slide using the
            timestamps captured when you click <em>Next Slide</em>.
          </div>
        </div>
      </section>
    </main>
  );
}

export default function Page() {
  return (
    <ProtectedRoute>
      <PresentInner />
    </ProtectedRoute>
  );
}
