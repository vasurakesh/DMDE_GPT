import { createReadStream, globSync, readFileSync } from "node:fs";
import { readFile } from "node:fs/promises";

import type { Plugin } from "vite";

const at = (path: string) => new URL(path, import.meta.url).pathname;
const FONTS = at("./node_modules/@excalidraw/excalidraw/dist/prod/");
const CHART = at("./node_modules/chart.js/dist/chart.umd.min.js");

/** The whiteboard loads its fonts at run time. They have to come from this server and not from a CDN. */
export const whiteboardFonts = (): Plugin => ({
  name: "whiteboard-fonts",
  // The library also names a CDN as the second place to look. It gets the address of this server instead.
  transform(code, id) {
    if (!id.includes("/@excalidraw/excalidraw/") || !code.includes("https://esm.sh/")) return;
    return { code: code.replaceAll(/`https:\/\/esm\.sh\/.*?\/dist\/prod\/`/g, "`${location.origin}/whiteboard/`"), map: null };
  },
  configureServer(server) {
    server.middlewares.use("/whiteboard", (request, response, next) => {
      const path = (request.url ?? "").split("?")[0]!;
      if (!/^\/fonts\/[\w-]+\/[\w.-]+\.woff2$/.test(path)) return next();
      response.setHeader("Content-Type", "font/woff2");
      createReadStream(FONTS + path).on("error", next).pipe(response);
    });
  },
  async generateBundle(_options, bundle) {
    for (const file of Object.values(bundle)) {
      if (file.type === "chunk" && file.code.includes("https://esm.sh/")) this.error("The whiteboard still names a CDN for its fonts.");
    }
    for (const path of globSync("fonts/**/*.woff2", { cwd: FONTS })) {
      this.emitFile({ type: "asset", fileName: `whiteboard/${path}`, source: await readFile(FONTS + path) });
    }
  },
});

const chart = () => readFileSync(CHART, "utf8").replace(/\n\/\/# sourceMappingURL=.*\s*$/, "");

/** One file with everything in it, because its policy does not let it load a second one. */
const frame = () =>
  readFileSync(at("./app-frame/index.html"), "utf8")
    .replace("%CHART%", chart)
    .replace("%FRAME%", () => readFileSync(at("./app-frame/frame.js"), "utf8"));

/** The frame for apps that an AI model wrote. nginx adds the headers of app-frame/headers.conf. */
export const appFrame = (): Plugin => ({
  name: "app-frame",
  configureServer(server) {
    const policy = /Content-Security-Policy "([^"]+)"/.exec(readFileSync(at("./app-frame/headers.conf"), "utf8"))![1]!;
    server.middlewares.use("/app-frame/index.html", (_request, response) => {
      response.setHeader("Content-Type", "text/html");
      response.setHeader("Content-Security-Policy", policy);
      response.end(frame());
    });
    server.middlewares.use("/app-frame/chart.js", (_request, response) => {
      response.setHeader("Content-Type", "text/javascript");
      response.end(chart());
    });
  },
  generateBundle() {
    this.emitFile({ type: "asset", fileName: "app-frame/index.html", source: frame() });
    this.emitFile({ type: "asset", fileName: "app-frame/chart.js", source: chart() });
  },
});
