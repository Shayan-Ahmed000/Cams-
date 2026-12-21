/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      colors: {
        cams: {
          deep: '#090D16',
          slate: '#0F172A',
          turf: '#10B981',
          'turf-dark': '#059669',
          gold: '#F59E0B',
          'gold-dark': '#D97706',
        },
      },
      fontFamily: {
        // Inter comes from Google Fonts; when that CDN is unreachable (offline / blocked) the system stack below is used
        sans: ['Inter', 'Segoe UI', 'system-ui', '-apple-system', 'BlinkMacSystemFont', 'Roboto', 'Helvetica Neue', 'Arial', 'sans-serif'],
      },
      boxShadow: {
        glow: '0 0 20px rgba(16, 185, 129, 0.35)',
        'glow-gold': '0 0 20px rgba(245, 158, 11, 0.35)',
      },
    },
  },
  plugins: [],
}
