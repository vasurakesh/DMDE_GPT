import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { Markdown, normalizeMath } from "./Markdown";

test("HTML from a model is never turned into elements", () => {
  const { container } = render(<Markdown text={'<img src="x" onerror="alert(1)"> <script>alert(1)</script>'} />);
  expect(container.querySelector("img, script")).toBeNull();
});

test("pictures and unsafe links are not loaded or followed", () => {
  const { container } = render(<Markdown text={"![chart](https://example.com/a.png) [go](javascript:alert(1))"} />);
  expect(container.querySelector("img")).toBeNull();
  expect(screen.getByText(/Image: chart/)).toBeInTheDocument();
  expect(container.querySelector("a")?.getAttribute("href")).toBeFalsy();
});

test("tables, code and mathematics", () => {
  const text = "| a | b |\n|---|---|\n| 1 | 2 |\n\n```python\nprint(1)\n```\n\n\\(x^2\\)";
  const { container } = render(<Markdown text={text} />);
  expect(screen.getByRole("table")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Copy code" })).toBeInTheDocument();
  expect(container.querySelector(".hljs-built_in")).toHaveTextContent("print");
  expect(container.querySelector(".katex")).toBeInTheDocument();
});

test("mathematics inside code is left alone", () => {
  expect(normalizeMath("`\\(x\\)` and \\(y\\)")).toBe("`\\(x\\)` and $y$");
});

test("only the numbers of real citations open something", async () => {
  const onCitation = vi.fn();
  const text = "Yes [1], no [2]. `rows[1]` and [1](https://example.com)";
  const { container } = render(<Markdown text={text} citations={[1]} onCitation={onCitation} />);
  const buttons = screen.getAllByRole("button");
  expect(buttons.map((b) => b.getAttribute("aria-label"))).toEqual(["Source 1"]);
  expect(container).toHaveTextContent("no [2]. rows[1]");
  await userEvent.click(buttons[0]!);
  expect(onCitation).toHaveBeenCalledWith(1);
});
