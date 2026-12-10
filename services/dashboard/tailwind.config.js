/** @type {import('tailwindcss').Config} */
module.exports = {
  content: ["./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      fontFamily: {
        // IBM Plex: an engineering-instrument family; Condensed for labels,
        // Mono for identifiers and numbers. Real fallbacks when offline.
        sans: ['"IBM Plex Sans"', "ui-sans-serif", "system-ui", "-apple-system", "Segoe UI", "sans-serif"],
        cond: ['"IBM Plex Sans Condensed"', '"IBM Plex Sans"', "ui-sans-serif", "system-ui", "sans-serif"],
        mono: ['"IBM Plex Mono"', "ui-monospace", "SFMono-Regular", "Menlo", "Consolas", "monospace"],
      },
      colors: {
        // OrbitGuard OSINT console. Neutrals carry a slight blue bias toward
        // the orbital accent; amber is the OSINT surface's identity.
        og: {
          bg: "#090D14",
          panel: "#0F141D",
          raised: "#141B26",
          line: "#1C2533",
          line2: "#283345",
          text: "#E6EBF2",
          dim: "#A3AEC0",
          mute: "#6B778C",
          amber: "#F0B341",
          amberdim: "#7A5A1F",
          sky: "#6CC6EE",
          crit: "#FF5A5F",
          high: "#FF9A3D",
          med: "#F2CB4C",
          low: "#45C99A",
          info: "#7D8BA3",
        },
      },
      keyframes: {
        "og-pulse": { "0%,100%": { opacity: "1" }, "50%": { opacity: ".45" } },
        "og-in": { from: { transform: "translateX(16px)", opacity: "0" }, to: { transform: "none", opacity: "1" } },
      },
      animation: {
        "og-pulse": "og-pulse 2s ease-in-out infinite",
        "og-in": "og-in .18s ease-out",
      },
    },
  },
  plugins: [],
};
