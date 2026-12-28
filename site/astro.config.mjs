import { defineConfig } from "astro/config";

export default defineConfig({
  site: "https://furball.computer",
  vite: { server: { fs: { allow: [".."] } } }, // the landscapes and the screenshot are those of the app, one folder up
});
