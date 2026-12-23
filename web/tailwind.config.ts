import type { Config } from "tailwindcss";
import plugin from "tailwindcss/plugin";

/** A colour token: an "r g b" triplet in a CSS variable, so opacity modifiers keep working. */
const v = (name: string) => `rgb(var(--c-${name}) / <alpha-value>)`;

const sf = (cut: string) => ["-apple-system", "BlinkMacSystemFont", `"SF Pro ${cut}"`, "var(--font-inter)", "system-ui", '"Helvetica Neue"', "Arial"];
const cjk = ['"PingFang SC"', '"Noto Sans SC"', '"Microsoft YaHei"'];

export default {
  content: ["./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        // Two sets of the same tokens (values in globals.css, as CSS variables):
        // the dark stage, for the landing page's 3D room, and the white set of the brand guide (.theme-light, .light-part)
        // for everything else. Amber marks what needs attention, green only ever means done.
        bay: v("bay"), // the room — page
        panel: v("panel"), // raised surface — cards, inputs, menus
        panel2: v("panel2"), // second level — hover, wells
        rowhover: v("rowhover"), // a list line under the pointer
        hair: v("hair"), // hairline
        hair2: v("hair2"), // a stronger hairline, for line drawings
        hairsoft: v("hairsoft"), // faint grid
        fg: v("fg"), // text
        mute: v("mute"), // secondary text
        ice: v("ice"), // primary buttons, focus (white on the dark stage, ink on white)
        icehi: v("icehi"), // a primary button under the pointer
        icetint: v("icetint"), // quiet fill
        onice: v("onice"), // text on a primary (ice) button
        link: v("link"), // inline links
        band: v("band"), // heading strip inside a white card
        scan: v("scan"), // a blue accent: progress
        amber: v("amber"), // damaged / needs attention / being keyed / error
        ambertint: v("ambertint"),
        go: v("go"), // done
        gotint: v("gotint"),
      },
      fontFamily: {
        // Brand guide: SF Pro, shown through the system stack (it may not be shipped as a web font);
        // other devices fall back to Helvetica Neue / Arial. Chinese falls back to system CJK fonts.
        display: [...sf("Display"), ...cjk, "sans-serif"],
        sans: [...sf("Text"), ...cjk, "sans-serif"],
        mono: ["ui-monospace", '"SF Mono"', "SFMono-Regular", "Menlo", "Consolas", ...cjk, "monospace"],
      },
      maxWidth: { sheet: "1320px" },
    },
  },
  plugins: [
    // the landing page's stage in its wide setting: a wide screen, or a phone held sideways (WIDE in components/landing/journey.tsx)
    plugin(({ addVariant }) => {
      addVariant("wide", "@media (min-width: 768px), (min-aspect-ratio: 3/2)");
      addVariant("tablet", "@media (min-width: 768px) and (orientation: portrait)"); // the same setting on a tablet held upright
    }),
  ],
} satisfies Config;
