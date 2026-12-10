/** Tailwind config for the explorer stylesheet (`npm run build:css`). */
module.exports = {
  // Every class lives in the generator, including the ones in its embedded JS strings.
  content: ["./tools/build_explorer.py"],
  darkMode: ["selector", '[data-theme="dark"]'],
  theme: { extend: {} },
  plugins: [],
};
