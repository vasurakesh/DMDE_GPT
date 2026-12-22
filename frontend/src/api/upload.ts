import { ApiError, csrfToken } from "./client";

/** Send a file. `fetch` cannot report how much of it has been sent, so this uses the older API. */
export function upload<T>(path: string, file: File, onProgress: (percent: number) => void, more: Record<string, string> = {}): Promise<T> {
  return new Promise((resolve, reject) => {
    const request = new XMLHttpRequest();
    request.open("POST", `/api/${path}`);
    request.setRequestHeader("Accept", "application/json");
    request.setRequestHeader("X-CSRFToken", csrfToken());
    request.upload.onprogress = (event) =>
      event.lengthComputable && onProgress(Math.round((event.loaded / event.total) * 100));
    request.onerror = () => reject(new ApiError("The file could not be sent. Check your connection.", 0, "offline"));
    request.onload = () => {
      let data;
      try {
        data = JSON.parse(request.responseText);
      } catch {
        data = {};
      }
      if (request.status < 300) return resolve(data);
      const large = request.status === 413 && !data.detail && "This file is larger than the server accepts.";
      const text = large || data.fields?.file?.[0] || data.detail || "The file could not be stored. Try again.";
      reject(new ApiError(text, request.status, data.code ?? "error", data.fields));
    };
    const form = new FormData();
    form.append("file", file);
    for (const [name, value] of Object.entries(more)) form.append(name, value);
    request.send(form);
  });
}
