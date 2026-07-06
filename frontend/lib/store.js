'use client';
import { create } from 'zustand';

export const useSessionStore = create((set) => ({
  sessionId: null,
  slides: [],
  personasSelected: [],
  setSession: (id) => set({ sessionId: id }),
  setSlides: (slides) => set({ slides }),
  setPersonas: (personas) => set({ personasSelected: personas }),
  reset: () => set({ sessionId: null, slides: [], personasSelected: [] }),
}));
