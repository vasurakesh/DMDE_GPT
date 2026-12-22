import { fireEvent, render, screen } from "@testing-library/react";

import { MarkedText, PageImage, placeText, previewText } from "./Place";

test("the marked text is counted in characters, as the server does", () => {
  render(<MarkedText text="😀😀 the cited words end" start={3} end={18} />);
  expect(screen.getByTestId("highlight")).toHaveTextContent("the cited words");
});

const TABLE = "Sites\n\n| Site | Staff |\n| --- | --- |\n| North | 214 |\n| South | 96 |\n\nEnd";

test("a table is shown as one, with the cited rows marked", () => {
  const start = TABLE.indexOf("| South");
  render(<MarkedText text={TABLE} start={start} end={start + 14} />);
  expect(screen.getAllByRole("columnheader").map((c) => c.textContent)).toEqual(["Site", "Staff"]);
  expect(screen.getAllByTestId("highlight")).toHaveLength(1);
  expect(screen.getByTestId("highlight")).toHaveTextContent("South96");
  expect(screen.getByText("End")).toBeInTheDocument();
});

test("a preview leaves out the signs of a table", () => {
  expect(previewText(TABLE)).toBe("Sites\n\nSite · Staff\nNorth · 214\nSouth · 96\n\nEnd");
});

test("the cited lines are marked on the page once it is there", () => {
  render(<PageImage version="v" page={2} boxes={[[0.1, 0.2, 0.6, 0.25]]} />);
  expect(screen.queryByTestId("highlight")).toBeNull();
  fireEvent.load(screen.getByRole("img", { name: "Page 2" }));
  expect(screen.getByTestId("highlight")).toHaveStyle({ left: "10%", top: "20%" });
});

test("a page that is not there says so", () => {
  render(<PageImage version="v" page={2} />);
  fireEvent.error(screen.getByRole("img"));
  expect(screen.getByText("This page cannot be shown.")).toBeInTheDocument();
});

test("a place in words", () => {
  expect(placeText({ heading_path: ["Leave", "Sick leave"], page: 4 })).toBe("Leave, Sick leave, page 4");
  expect(placeText({ heading_path: [], page: null })).toBe("");
});
