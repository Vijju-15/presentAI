'use client';
import { Crown, GraduationCap, Microscope, Check } from 'lucide-react';
import { cn } from '@/lib/cn';

const PERSONAS = {
  hod: {
    title: 'Head of Department',
    style: 'Strict on delivery, lenient on depth',
    description: 'Asks broad conceptual questions. Cares about professional flow and clarity.',
    Icon: Crown,
    glow: 'glow-amber',
    accent: 'from-amber-400 to-amber-600',
    ring: 'ring-amber-400',
  },
  class_teacher: {
    title: 'Class Teacher',
    style: 'Balanced delivery + content',
    description: 'Knows what was covered in class. Looks for examples, applications, complete coverage.',
    Icon: GraduationCap,
    glow: 'glow-teal',
    accent: 'from-teal-400 to-teal-600',
    ring: 'ring-teal-400',
  },
  subject_teacher: {
    title: 'Subject Expert',
    style: 'Hardest evaluator — content above all',
    description: 'Deep technical questions, terminology checks, conceptual rigour.',
    Icon: Microscope,
    glow: 'glow-brand',
    accent: 'from-blue-400 to-blue-600',
    ring: 'ring-brand',
  },
};

export default function PersonaCard({ personaKey, selected, onToggle }) {
  const meta = PERSONAS[personaKey];
  const { Icon } = meta;
  return (
    <button
      type="button"
      onClick={onToggle}
      className={cn(
        'persona-card relative w-full text-left rounded-2xl p-6 border transition-all duration-200',
        'bg-panel/60 backdrop-blur-md',
        selected ? `${meta.glow} border-transparent` : 'border-slate-700 hover:border-slate-500',
      )}
    >
      <div className="flex items-start justify-between">
        <div className={cn('w-12 h-12 rounded-xl grid place-items-center bg-gradient-to-br', meta.accent)}>
          <Icon className="w-6 h-6 text-white" />
        </div>
        {selected && (
          <div className="w-7 h-7 rounded-full bg-emerald-500 grid place-items-center">
            <Check className="w-4 h-4 text-white" />
          </div>
        )}
      </div>
      <h3 className="mt-4 text-lg font-semibold text-white">{meta.title}</h3>
      <p className="text-xs uppercase tracking-wider text-slate-400 mt-0.5">{meta.style}</p>
      <p className="mt-3 text-sm text-slate-300 leading-relaxed">{meta.description}</p>
    </button>
  );
}

export { PERSONAS };
