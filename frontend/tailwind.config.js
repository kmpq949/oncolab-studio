/** @type {import('tailwindcss').Config} */
export default {
  darkMode: 'class',
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        tealbrand: {
          50: '#EDF7F8',
          100: '#D2ECEF',
          200: '#A5D8DF',
          500: '#146C78',
          600: '#0F4C5C',
          700: '#0B3A47',
          900: '#072630',
        },
        navybrand: {
          700: '#1B2A4A',
          800: '#131F38',
          900: '#0C1426',
        },
      },
      fontFamily: {
        sans: ['Inter', 'Segoe UI', 'system-ui', '-apple-system', 'sans-serif'],
        mono: ['JetBrains Mono', 'Consolas', 'ui-monospace', 'monospace'],
      },
    },
  },
  plugins: [],
};
