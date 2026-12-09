const c = (v) => `rgb(var(--${v}) / <alpha-value>)`;
export default {
  content: ["./index.html", "./src/**/*.{js,jsx}"],
  theme: {
    extend: {
      colors: { bg: c("bg"), surface: c("surface"), ink: c("ink"), muted: c("muted"), line: c("line"),
        paddy: c("paddy"), sprout: c("sprout"), sonali: c("sonali"), chilli: c("chilli") },
      fontFamily: { display: ['"Bricolage Grotesque"', '"Anek Bangla"', "sans-serif"],
        sans: ['"Anek Bangla"', '"Bricolage Grotesque"', "system-ui", "sans-serif"] },
    },
  },
  plugins: [],
};
