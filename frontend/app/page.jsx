'use client';
import { useEffect, useRef } from 'react';
import Link from 'next/link';
import anime from 'animejs';
import { Mic, FileBarChart2, Users, Sparkles, ArrowRight, Github } from 'lucide-react';
import ParticleBackground from '@/components/ParticleBackground';

export default function Landing() {
  const heroRef = useRef(null);

  useEffect(() => {
    anime
      .timeline({ easing: 'easeOutExpo' })
      .add({ targets: '.hero-title',    opacity: [0, 1], translateY: [40, 0], duration: 900 })
      .add({ targets: '.hero-sub',      opacity: [0, 1], translateY: [25, 0], duration: 800 }, '-=600')
      .add({ targets: '.hero-cta',      opacity: [0, 1], translateY: [20, 0], duration: 700 }, '-=550')
      .add({ targets: '.feature-card', opacity: [0, 1], translateY: [30, 0], delay: anime.stagger(120), duration: 700 }, '-=300');
  }, []);

  return (
    <main className="relative min-h-screen overflow-hidden">
      <ParticleBackground />

      {/* Nav */}
      <nav className="relative z-10 px-8 py-6 flex justify-between items-center">
        <div className="flex items-center gap-2">
          <Sparkles className="w-7 h-7 text-blue-400" />
          <span className="font-bold text-xl">PresentAI</span>
        </div>
        <Link
          href="/auth"
          className="px-5 py-2 rounded-lg bg-gradient-to-r from-blue-500 to-teal-500 text-white font-medium hover:opacity-90 transition"
        >
          Get Started
        </Link>
      </nav>

      {/* Hero */}
      <section ref={heroRef} className="relative z-10 px-8 mt-16 md:mt-28 max-w-6xl mx-auto text-center">
        <div className="hero-title opacity-0">
          <p className="text-blue-300 text-sm uppercase tracking-[0.3em] mb-5">
            Agentic AI · Voice-based Evaluator
          </p>
          <h1 className="text-5xl md:text-7xl font-extrabold leading-tight">
            Practice your presentation.
            <br />
            <span className="gradient-text">Get expert feedback.</span>
          </h1>
        </div>
        <p className="hero-sub opacity-0 mt-7 text-lg md:text-xl text-slate-300 max-w-3xl mx-auto">
          Upload your slides, narrate them as if you were presenting, and receive structured evaluation
          from three independent AI personas plus a panel verdict — instantly.
        </p>
        <div className="hero-cta opacity-0 mt-10 flex flex-col sm:flex-row gap-4 justify-center">
          <Link
            href="/auth"
            className="group px-7 py-3.5 rounded-xl bg-gradient-to-r from-blue-500 to-teal-500 text-white font-semibold flex items-center justify-center gap-2 hover:scale-105 transition transform"
          >
            Start a Session
            <ArrowRight className="w-5 h-5 group-hover:translate-x-1 transition" />
          </Link>
          <a
            href="#how"
            className="px-7 py-3.5 rounded-xl glass text-slate-200 font-semibold hover:bg-slate-700/60 transition"
          >
            How it works
          </a>
        </div>
      </section>

      {/* Feature cards */}
      <section id="how" className="relative z-10 px-8 mt-32 max-w-6xl mx-auto pb-32">
        <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
          <FeatureCard
            icon={<Mic className="w-7 h-7 text-blue-400" />}
            title="Voice-First Practice"
            body="Narrate each slide naturally. We capture timing per slide so feedback ties directly to what you said and when."
          />
          <FeatureCard
            icon={<Users className="w-7 h-7 text-teal-400" />}
            title="Three Personas, One Panel"
            body="HOD, Class Teacher, and Subject Expert evaluate in parallel. A panel moderator synthesises one verdict."
          />
          <FeatureCard
            icon={<FileBarChart2 className="w-7 h-7 text-amber-400" />}
            title="Inline Slide Edits"
            body="Color-coded KEEP / IMPROVE / REMOVE / ADD annotations per slide. Concrete suggestions you can apply."
          />
        </div>

        <div className="mt-20 text-center">
          <p className="text-slate-400 text-sm">
            V1 — Limited to 5 sessions/day. Future versions will add team review, slide-image rendering, and exportable
            annotated decks.
          </p>
        </div>
      </section>
    </main>
  );
}

function FeatureCard({ icon, title, body }) {
  return (
    <div className="feature-card opacity-0 glass p-7 rounded-2xl hover:translate-y-[-4px] transition transform">
      <div className="w-12 h-12 rounded-xl bg-slate-800/80 grid place-items-center mb-4">{icon}</div>
      <h3 className="font-semibold text-xl text-white mb-2">{title}</h3>
      <p className="text-slate-300 text-[15px] leading-relaxed">{body}</p>
    </div>
  );
}
