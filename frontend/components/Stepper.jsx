'use client';
import { motion } from 'framer-motion';
import { Check, Loader2 } from 'lucide-react';
import { cn } from '@/lib/cn';

export default function Stepper({ steps, activeIndex, errored }) {
  return (
    <ol className="space-y-5">
      {steps.map((step, i) => {
        const done = i < activeIndex || (activeIndex >= steps.length && !errored);
        const active = i === activeIndex && !errored;
        const failed = errored && i === activeIndex;
        return (
          <motion.li
            key={step}
            initial={{ opacity: 0, x: -10 }}
            animate={{ opacity: 1, x: 0 }}
            transition={{ delay: i * 0.06 }}
            className="flex items-center gap-4"
          >
            <span
              className={cn(
                'w-8 h-8 rounded-full grid place-items-center border',
                done
                  ? 'bg-emerald-500/15 border-emerald-500 text-emerald-300'
                  : active
                    ? 'bg-blue-500/15 border-blue-500 text-blue-300'
                    : failed
                      ? 'bg-red-500/15 border-red-500 text-red-300'
                      : 'bg-slate-800 border-slate-700 text-slate-500',
              )}
            >
              {done ? (
                <Check className="w-4 h-4" />
              ) : active ? (
                <Loader2 className="w-4 h-4 animate-spin" />
              ) : (
                <span className="text-xs">{i + 1}</span>
              )}
            </span>
            <span
              className={cn(
                'text-sm md:text-base',
                done ? 'text-slate-200' : active ? 'text-white font-medium' : 'text-slate-500',
              )}
            >
              {step}
            </span>
          </motion.li>
        );
      })}
    </ol>
  );
}
