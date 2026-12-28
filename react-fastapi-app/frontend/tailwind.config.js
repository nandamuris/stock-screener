/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        // Unified design system tokens — synced with streamlit-app/design_system.py
        terminal: {
          bg: '#0B0E14',
          card: '#151B26',
          header: '#1C2330',
          border: '#2A3340',
          text: '#E5E7EB',
          bright: '#F9FAFB',
          muted: '#8B949E',
          green: '#3FB950',
          red: '#F85149',
          blue: '#539BF5',
          yellow: '#DBAB09',
          purple: '#A371F7',
          cyan: '#39C5CF',
          grid: '#2A3340',
        },
        // Backward-compatible aliases for existing components
        tradingview: {
          dark: '#0e1117',
          panel: '#1e222d',
          border: '#383d47',
          text: '#d1d4dc',
          green: '#2ecc71',
          red: '#e74c3c',
          blue: '#3498db',
          yellow: '#f1c40f',
        },
      },
      fontFamily: {
        sans: ['Inter', 'system-ui', 'sans-serif'],
        mono: ['JetBrains Mono', 'monospace'],
      },
    },
  },
  plugins: [],
}