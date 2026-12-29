import localFont from "next/font/local";

// Anek Latin by Ek Type (OFL). The basic Latin file has no rupee sign, so the latin-ext file
// is a second family behind it and supplies ₹.
const anek = localFont({
  src: "../node_modules/@fontsource-variable/anek-latin/files/anek-latin-latin-wdth-normal.woff2",
  weight: "100 800",
  variable: "--font-anek",
  declarations: [{ prop: "font-stretch", value: "75% 125%" }],
});

const anekExtended = localFont({
  src: "../node_modules/@fontsource-variable/anek-latin/files/anek-latin-latin-ext-wdth-normal.woff2",
  weight: "100 800",
  variable: "--font-anek-ext",
  declarations: [{ prop: "font-stretch", value: "75% 125%" }],
  preload: false,
});

// Hashes only. Nothing else on the site is set in a monospace face.
const mono = localFont({
  src: "../node_modules/@fontsource/ibm-plex-mono/files/ibm-plex-mono-latin-400-normal.woff2",
  weight: "400",
  variable: "--font-mono",
  preload: false,
});

export const fonts = `${anek.variable} ${anekExtended.variable} ${mono.variable}`;
