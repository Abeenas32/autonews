const FALLBACK = "Something went wrong in the news API. Check its log, then try again.";

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

/** Readable text from a FastAPI error body: `detail` is a string or a list of field errors. */
export function errorMessage(body: unknown): string {
  if (!isRecord(body)) return FALLBACK;
  const { detail } = body;
  if (typeof detail === "string") return detail;
  if (!Array.isArray(detail)) return FALLBACK;
  const messages = detail.filter(isRecord).map((item) => {
    const field = Array.isArray(item.loc) ? String(item.loc[1] ?? "") : "";
    return field ? `${field}: ${String(item.msg)}` : String(item.msg);
  });
  return messages.join(". ") || FALLBACK;
}
