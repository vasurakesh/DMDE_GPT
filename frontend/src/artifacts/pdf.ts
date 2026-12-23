/** A PDF file with one page that is one picture. The width and height are in points. */
export async function pictureToPdf(jpeg: Blob, pixels: { width: number; height: number }, width: number, height: number): Promise<Blob> {
  const image = new Uint8Array(await jpeg.arrayBuffer());
  const page = `q ${width} 0 0 ${height} 0 0 cm /Picture Do Q`;
  const objects: (string | Uint8Array<ArrayBuffer>)[][] = [
    ["<< /Type /Catalog /Pages 2 0 R >>"],
    ["<< /Type /Pages /Kids [3 0 R] /Count 1 >>"],
    [`<< /Type /Page /Parent 2 0 R /MediaBox [0 0 ${width} ${height}] /Resources << /XObject << /Picture 4 0 R >> >> /Contents 5 0 R >>`],
    [
      `<< /Type /XObject /Subtype /Image /Width ${pixels.width} /Height ${pixels.height} /ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode /Length ${image.length} >>\nstream\n`,
      image,
      "\nendstream",
    ],
    [`<< /Length ${page.length} >>\nstream\n${page}\nendstream`],
  ];
  const parts: (string | Uint8Array<ArrayBuffer>)[] = ["%PDF-1.4\n"];
  let size = parts[0]!.length;
  const add = (part: string | Uint8Array<ArrayBuffer>) => {
    parts.push(part);
    size += part.length;
  };
  const places = objects.map((object, index) => {
    const place = size;
    for (const part of [`${index + 1} 0 obj\n`, ...object, "\nendobj\n"]) add(part);
    return place;
  });
  const start = size;
  const lines = places.map((place) => `${String(place).padStart(10, "0")} 00000 n \n`).join("");
  add(`xref\n0 ${objects.length + 1}\n0000000000 65535 f \n${lines}`);
  add(`trailer\n<< /Size ${objects.length + 1} /Root 1 0 R >>\nstartxref\n${start}\n%%EOF\n`);
  return new Blob(parts, { type: "application/pdf" });
}
