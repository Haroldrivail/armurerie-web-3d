/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        obsidian: '#070b14',
        slatepanel: '#0f172a',
      },
    },
  },
  plugins: [],
};
