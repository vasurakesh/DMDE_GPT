import { act, renderHook } from "@testing-library/react";

import { useLiveAnswer } from "./stream";

class FakeSocket {
  static all: FakeSocket[] = [];
  onmessage?: (event: { data: string }) => void;
  onclose?: (event: { code: number }) => void;
  close = vi.fn();
  constructor(readonly url: string) {
    FakeSocket.all.push(this);
  }
  receive(event: unknown) {
    act(() => this.onmessage?.({ data: JSON.stringify(event) }));
  }
}

beforeEach(() => {
  FakeSocket.all = [];
  vi.stubGlobal("WebSocket", FakeSocket);
  vi.useFakeTimers();
});
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

test("collects text, and continues after a lost connection where it was", () => {
  const onFinal = vi.fn();
  const { result } = renderHook(() => useLiveAnswer("m1", onFinal));
  const [first] = FakeSocket.all;
  expect(first!.url).toMatch(/\/ws\/messages\/m1\?after=0$/);
  first!.receive({ type: "queued", id: "1-0", position: 2 });
  expect(result.current.answer.queuePosition).toBe(2);
  first!.receive({ type: "content", id: "2-0", text: "Hel" });
  act(() => first!.onclose?.({ code: 1006 }));
  expect(result.current.connected).toBe(false);
  act(() => vi.advanceTimersByTime(600));

  const second = FakeSocket.all[1]!;
  expect(second.url).toMatch(/after=2-0$/);
  second.receive({ type: "content", id: "3-0", text: "lo" });
  expect(result.current.answer).toEqual({ content: "Hello", reasoning: "", queuePosition: null, step: "" });
  expect(result.current.connected).toBe(true);
  second.receive({ type: "final", message: { id: "m1" } });
  expect(onFinal).toHaveBeenCalledWith({ id: "m1" });
  act(() => second.onclose?.({ code: 1000 }));
  act(() => vi.advanceTimersByTime(20_000));
  expect(FakeSocket.all).toHaveLength(2);
});

test("a restarted answer begins again", () => {
  const { result } = renderHook(() => useLiveAnswer("m1", vi.fn()));
  const [socket] = FakeSocket.all;
  socket!.receive({ type: "content", id: "1-0", text: "Lost" });
  socket!.receive({ type: "reset", id: "2-0" });
  expect(result.current.answer.content).toBe("");
});

test("does not retry when access is refused", () => {
  renderHook(() => useLiveAnswer("m1", vi.fn()));
  act(() => FakeSocket.all[0]!.onclose?.({ code: 4404 }));
  act(() => vi.advanceTimersByTime(20_000));
  expect(FakeSocket.all).toHaveLength(1);
});
