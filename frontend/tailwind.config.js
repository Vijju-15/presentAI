/** @type {import('tailwindcss').Config} */
module.exports = {
  content: ['./app/**/*.{js,jsx}', './components/**/*.{js,jsx}'],
  theme: {
    extend: {
      colors: {
        brand:   { DEFAULT: '#1A56DB', dark: '#1E3A5F', light: '#DBEAFE' },
        teal:    { DEFAULT: '#0D9488', light: '#CCFBF1' },
        coral:   { DEFAULT: '#DC2626', light: '#FEE2E2' },
        amber:   { DEFAULT: '#D97706', light: '#FEF3C7' },
        surface: '#0F172A',
        panel:   '#1E293B',
        card:    '#334155',
      },
      fontFamily: { sans: ['Inter', 'system-ui', 'sans-serif'] },
      animation: {
        'fade-in':    'fadeIn 0.4s ease-out',
        'slide-up':   'slideUp 0.5s ease-out',
        'pulse-slow': 'pulse 3s ease-in-out infinite',
        'spin-slow':  'spin 8s linear infinite',
      },
      keyframes: {
        fadeIn:  { '0%': { opacity: 0 },                                       '100%': { opacity: 1 } },
        slideUp: { '0%': { transform: 'translateY(20px)', opacity: 0 },        '100%': { transform: 'translateY(0)', opacity: 1 } },
      },
    },
  },
  plugins: [],
};
