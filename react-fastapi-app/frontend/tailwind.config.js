/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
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