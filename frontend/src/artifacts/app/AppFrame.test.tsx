import { fireEvent, render, screen } from "@testing-library/react";
import { expect, test, vi } from "vitest";

import { AppFrame, standalone } from "./AppFrame";

test("an app gets a frame of its own and only its messages count", () => {
  const onError = vi.fn();
  render(<AppFrame html="<p>Hi</p>" title="Mine" onError={onError} />);
  const frame = screen.getByTitle<HTMLIFrameElement>("Mine");
  expect(frame.getAttribute("sandbox")).toBe("allow-scripts allow-forms");
  const send = vi.spyOn(frame.contentWindow!, "postMessage").mockImplementation(() => undefined);
  fireEvent(window, new MessageEvent("message", { data: { ready: true }, source: window }));
  fireEvent(window, new MessageEvent("message", { data: { error: "fake" }, source: window }));
  expect(send).not.toHaveBeenCalled();
  expect(onError).not.toHaveBeenCalled();
  fireEvent(window, new MessageEvent("message", { data: { ready: true }, source: frame.contentWindow }));
  expect(send).toHaveBeenCalledWith({ html: "<p>Hi</p>" }, "*");
  fireEvent(window, new MessageEvent("message", { data: { error: "It broke" }, source: frame.contentWindow }));
  expect(onError).toHaveBeenCalledWith("It broke");
});

test("a downloaded app carries its policy before anything else", async () => {
  const made = await standalone("<!doctype html><html><head><script>go()</script></head></html>");
  expect(made.indexOf("Content-Security-Policy")).toBeLessThan(made.indexOf("go()"));
  expect(made).toContain("default-src 'none'");
});
