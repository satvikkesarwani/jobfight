/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        space: '#070A12',      // page background (deep space)
        space2: '#0B0F1C',     // slightly lifted
        panel: '#111726',      // card base
        coral: '#FF5A3C',      // primary accent (brand)
        rose: '#E7899B',       // muted rose (tf2cart button vibe)
        mint: '#4ADE80',       // status / success green
        gold: '#F6C445',       // key/highlight
        violet: '#A78BFA',
        azure: '#5AA0F2',
        ash: '#9AA6BD',        // muted body text
      },
      fontFamily: {
        mono: ['"JetBrains Mono"', 'ui-monospace', 'SFMono-Regular', 'Menlo', 'monospace'],
      },
      boxShadow: {
        glow: '0 0 80px -20px rgba(255,90,60,0.55)',
        card: '0 20px 60px -24px rgba(0,0,0,0.7)',
        ring: 'inset 0 1px 0 0 rgba(255,255,255,0.05)',
      },
      keyframes: {
        marquee: { '0%': { transform: 'translateX(0)' }, '100%': { transform: 'translateX(-50%)' } },
        marqueeRev: { '0%': { transform: 'translateX(-50%)' }, '100%': { transform: 'translateX(0)' } },
        float: { '0%,100%': { transform: 'translateY(0)' }, '50%': { transform: 'translateY(-14px)' } },
        aurora: { '0%,100%': { transform: 'translate(0,0) scale(1)', opacity: '0.55' }, '50%': { transform: 'translate(5%,-6%) scale(1.2)', opacity: '0.8' } },
        pulseDot: { '0%,100%': { opacity: '1' }, '50%': { opacity: '0.35' } },
        shimmer: { '0%': { backgroundPosition: '-200% 0' }, '100%': { backgroundPosition: '200% 0' } },
      },
      animation: {
        marquee: 'marquee 40s linear infinite',
        marqueeRev: 'marqueeRev 40s linear infinite',
        float: 'float 7s ease-in-out infinite',
        aurora: 'aurora 20s ease-in-out infinite',
        pulseDot: 'pulseDot 1.8s ease-in-out infinite',
        shimmer: 'shimmer 6s linear infinite',
      },
    },
  },
  plugins: [],
}
