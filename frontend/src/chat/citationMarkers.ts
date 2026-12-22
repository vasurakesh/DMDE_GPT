interface Node {
  type: string;
  tagName?: string;
  value?: string;
  properties?: Record<string, unknown>;
  children?: Node[];
}

const LEFT_ALONE = new Set(["code", "pre", "a", "math"]);

/** A rehype plugin that turns [1] into a button, for the numbers that the answer really has. */
export function citationMarkers(numbers: number[]) {
  const known = new Set(numbers.map(String));
  const split = (text: string): Node[] =>
    text.split(/\[(\d{1,3})\]/).map((part, index, parts) => {
      if (index % 2 === 0) return { type: "text", value: part };
      if (!known.has(part)) return { type: "text", value: `[${parts[index]}]` };
      return { type: "element", tagName: "button", properties: { value: part }, children: [{ type: "text", value: part }] };
    });
  const walk = (node: Node) => {
    if (!node.children || LEFT_ALONE.has(node.tagName ?? "")) return;
    if (/katex/.test(String(node.properties?.className ?? ""))) return;
    node.children = node.children.flatMap((child) => {
      if (child.type === "text" && child.value?.includes("[")) return split(child.value);
      walk(child);
      return [child];
    });
  };
  return () => walk;
}
