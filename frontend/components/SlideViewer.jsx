'use client';
import { useState, useEffect } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { Maximize2, Minimize2 } from 'lucide-react';

export default function SlideViewer({ slide, currentNumber, total }) {
  const [fullscreen, setFullscreen] = useState(false);

  useEffect(() => {
    function onKey(e) {
      if (e.key === 'Escape') setFullscreen(false);
      if (e.key === 'f' || e.key === 'F') setFullscreen((v) => !v);
    }
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, []);

  if (!slide) {
    return (
      <div className="glass rounded-2xl h-full grid place-items-center text-slate-400">
        No slide loaded.
      </div>
    );
  }

  const hasImage = Boolean(slide.image_signed_url || slide.image_url_public);
  const imgSrc = slide.image_signed_url || slide.image_url_public;

  const innerCard = (
    <div className="glass rounded-2xl h-full flex flex-col p-6 md:p-8 overflow-hidden relative">
      <div className="flex items-center justify-between text-xs uppercase tracking-[0.25em] text-slate-400 mb-4">
        <span>Slide {currentNumber} of {total}</span>
        <div className="flex items-center gap-3">
          <span className="text-slate-500 hidden md:block">
            Speak naturally · Next slide when ready · Press F for fullscreen
          </span>
          <button
            type="button"
            onClick={() => setFullscreen((v) => !v)}
            className="text-slate-400 hover:text-white p-1 rounded-md hover:bg-slate-800/60"
            title={fullscreen ? 'Exit fullscreen (Esc)' : 'Fullscreen (F)'}
          >
            {fullscreen ? <Minimize2 className="w-4 h-4" /> : <Maximize2 className="w-4 h-4" />}
          </button>
        </div>
      </div>

      <div className="flex-1 min-h-0">
        <AnimatePresence mode="wait">
          {hasImage ? (
            <motion.div
              key={`img-${slide.slide_number}`}
              initial={{ opacity: 0, scale: 0.98 }}
              animate={{ opacity: 1, scale: 1 }}
              exit={{ opacity: 0, scale: 0.98 }}
              transition={{ duration: 0.3 }}
              className="h-full w-full grid place-items-center bg-slate-950/40 rounded-xl border border-slate-700/60 overflow-hidden"
            >
              {/* aspect-ratio 16:9 frame to keep slide proportional */}
              <div className="w-full" style={{ maxHeight: '100%' }}>
                <img
                  src={imgSrc}
                  alt={slide.title || `Slide ${slide.slide_number}`}
                  className="w-full h-auto object-contain block"
                  style={{ aspectRatio: '16 / 9' }}
                  draggable={false}
                />
              </div>
            </motion.div>
          ) : (
            <motion.div
              key={`text-${slide.slide_number}`}
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              transition={{ duration: 0.3 }}
              className="h-full overflow-y-auto pr-2"
            >
              <h2 className="text-3xl md:text-5xl font-bold leading-tight text-white">
                {slide.title || `Slide ${slide.slide_number}`}
              </h2>
              <ul className="mt-8 space-y-4">
                {(slide.content || []).map((item, i) => (
                  <li key={i} className="flex gap-3 text-lg md:text-xl text-slate-200 leading-relaxed">
                    <span className="text-blue-400 mt-2.5">▸</span>
                    <span>{item}</span>
                  </li>
                ))}
                {(!slide.content || slide.content.length === 0) && (
                  <li className="text-slate-500 italic">No bullets on this slide.</li>
                )}
              </ul>
            </motion.div>
          )}
        </AnimatePresence>
      </div>
    </div>
  );

  if (fullscreen) {
    return (
      <div className="fixed inset-0 z-50 bg-black/95 backdrop-blur-sm p-6 md:p-12 flex flex-col">
        <div className="flex items-center justify-between text-xs uppercase tracking-[0.3em] text-slate-400 mb-4">
          <span>Slide {currentNumber} of {total}</span>
          <button
            type="button"
            onClick={() => setFullscreen(false)}
            className="text-slate-300 hover:text-white p-1.5 rounded-md hover:bg-slate-800/60 flex items-center gap-2 normal-case tracking-normal text-sm"
            title="Exit fullscreen (Esc)"
          >
            <Minimize2 className="w-4 h-4" /> Exit
          </button>
        </div>
        <div className="flex-1 min-h-0 grid place-items-center">
          {hasImage ? (
            <img
              src={imgSrc}
              alt={slide.title || `Slide ${slide.slide_number}`}
              className="max-w-full max-h-full object-contain"
              draggable={false}
            />
          ) : (
            <div className="max-w-5xl w-full">
              <h2 className="text-4xl md:text-6xl font-bold leading-tight text-white">
                {slide.title || `Slide ${slide.slide_number}`}
              </h2>
              <ul className="mt-10 space-y-5">
                {(slide.content || []).map((item, i) => (
                  <li key={i} className="flex gap-4 text-2xl md:text-3xl text-slate-200 leading-relaxed">
                    <span className="text-blue-400 mt-3">▸</span>
                    <span>{item}</span>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      </div>
    );
  }

  return innerCard;
}
