/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        navy: {
          950: "#071827",
          900: "#0b2133",
          800: "#123149",
          700: "#1d455e",
        },
        emerald: {
          50: "#ecfdf5",
          500: "#10b981",
          600: "#059669",
          700: "#047857",
        },
        cyan: {
          400: "#22d3ee",
          500: "#06b6d4",
        },
      },
      boxShadow: {
        card: "0 10px 35px rgba(13, 35, 54, .06)",
      },
    },
  },
  plugins: [],
};
