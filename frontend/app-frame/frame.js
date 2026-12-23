// Waits for the page around it to send an app, and then turns into that app.
(() => {
  const page = window.parent;
  const tell = (message) => page.postMessage(message, "*");
  const receive = (event) => {
    if (event.source !== page || typeof event.data?.html !== "string") return;
    removeEventListener("message", receive);
    document.open(); // This takes away every listener, so those for errors come after it.
    addEventListener("error", (problem) => tell({ error: String(problem.message || "Something could not be loaded.") }));
    addEventListener("unhandledrejection", (problem) => tell({ error: String(problem.reason) }));
    addEventListener("securitypolicyviolation", (problem) => {
      tell({ error: `The app may not use ${problem.blockedURI || "this"} (${problem.effectiveDirective}).` });
    });
    // No browser has a policy against these connections yet, so the app does not get them.
    for (const name of ["RTCPeerConnection", "webkitRTCPeerConnection", "WebTransport"]) delete window[name];
    document.write(event.data.html);
    document.close();
  };
  addEventListener("message", receive);
  tell({ ready: true });
})();
