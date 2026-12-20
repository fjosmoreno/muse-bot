/** Normalize an HTTP(S) URL people type (Http://, a bare domain, spaces) for service forms. */
export function normalizeServiceUrl(value: string): string {
  let text = value.trim();
  if (!text) return text;
  if (!/^[a-z][a-z0-9+.-]*:\/\//i.test(text)) {
    if (/^[A-Za-z0-9.-]+\.[A-Za-z]{2,}(?::\d+)?(?:\/.*)?$/.test(text)) text = `https://${text}`;
  }
  return text.replace(/^[a-z][a-z0-9+.-]*:\/\//i, (scheme) => scheme.toLowerCase());
}

/** A stable service/model identifier from a display name. */
export function normalizeServiceName(value: string): string {
  return value.trim().toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 31);
}
