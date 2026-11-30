/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      colors: {
        obsidian: "#0a0d14",
        panel: "#111622",
        elevated: "#182032",
        valo: "#ff4655",
      },
    },
  },
  plugins: [],
};
