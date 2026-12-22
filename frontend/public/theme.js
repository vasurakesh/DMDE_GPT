// Runs before the first paint so that the page never flashes in the wrong theme.
(function () {
  var choice = localStorage.getItem("theme");
  var dark = choice === "dark" || (choice !== "light" && matchMedia("(prefers-color-scheme: dark)").matches);
  document.documentElement.classList.toggle("dark", dark);
})();
