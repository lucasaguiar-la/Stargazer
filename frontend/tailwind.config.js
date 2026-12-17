/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      colors: {
        // Stargazer palette (the same values as the --stargazer-* tokens in src/index.css).
        noite: '#12151C',
        luar: '#F3EFE6',
        giz: '#FFFFFF',
        nevoa: '#1B2030',
        linha: '#2B3245',
        poeira: {
          DEFAULT: '#8A8578', // lines, icons, disabled: not for small text on light
          clara: '#A39E90',   // secondary text on noite and nevoa
          escura: '#5F5B50',  // secondary text on luar
        },

        // App surfaces (dark theme).
        canvas: '#12151C', // noite
        card: '#1B2030',   // nevoa
        raised: '#232A3B', // hover and chips, between nevoa and linha
        edge: '#2B3245',   // linha
        soft: '#A39E90',   // poeira clara
        // Antares: rare on purpose, one element per screen.
        lava: {
          DEFAULT: '#FF4500',
          hover: '#FF5C1A',
          dim: 'rgba(255,69,0,0.12)',
        },
        up: '#22c55e',
        down: '#ef4444',
      },
      fontFamily: {
        display: ['Space Grotesk', 'Inter', 'system-ui', 'sans-serif'],
        sans: ['Inter', 'system-ui', '-apple-system', 'sans-serif'],
        mono: ['JetBrains Mono', 'Fira Code', 'ui-monospace', 'monospace'],
      },
      borderRadius: {
        card: '16px',
        button: '12px',
      },
    },
  },
  plugins: [],
}
