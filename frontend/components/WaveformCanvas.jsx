'use client';
import { useEffect, useRef } from 'react';

export default function WaveformCanvas({ analyser, active }) {
  const canvasRef = useRef(null);
  const rafRef = useRef(0);

  useEffect(() => {
    if (!active || !analyser || !canvasRef.current) return;
    const canvas = canvasRef.current;
    const ctx = canvas.getContext('2d');
    const W = canvas.width = canvas.clientWidth * (window.devicePixelRatio || 1);
    const H = canvas.height = canvas.clientHeight * (window.devicePixelRatio || 1);
    const data = new Uint8Array(analyser.frequencyBinCount);

    function draw() {
      analyser.getByteFrequencyData(data);
      ctx.clearRect(0, 0, W, H);
      const barCount = 48;
      const step = Math.floor(data.length / barCount);
      const barW = W / barCount;
      for (let i = 0; i < barCount; i++) {
        const v = data[i * step] / 255;
        const h = v * H * 0.92;
        const grad = ctx.createLinearGradient(0, H, 0, H - h);
        grad.addColorStop(0, 'rgba(26,86,219,1)');
        grad.addColorStop(1, 'rgba(13,148,136,1)');
        ctx.fillStyle = grad;
        const x = i * barW + barW * 0.15;
        ctx.fillRect(x, H - h, barW * 0.7, h);
      }
      rafRef.current = requestAnimationFrame(draw);
    }
    draw();
    return () => cancelAnimationFrame(rafRef.current);
  }, [analyser, active]);

  return <canvas ref={canvasRef} className="w-full h-24 rounded-xl bg-slate-900/60 border border-slate-700" />;
}
