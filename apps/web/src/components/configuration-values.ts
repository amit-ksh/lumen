export class ConfigurationValidation extends Error {}

export function readable(
  raw: string,
  minimum: number,
  maximum: number,
  name: string,
) {
  const value = raw.trim();
  if (
    !value.isWellFormed() ||
    /[\u0000-\u001F\u007F]/.test(value) ||
    [...value].length < minimum ||
    [...value].length > maximum
  )
    throw new ConfigurationValidation(
      `${name}: use ${minimum}–${maximum} readable characters.`,
    );
  return value;
}

export function utc(raw: string, name: string) {
  const value = raw.trim();
  if (!value) return null;
  if (!/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,6})?Z$/.test(value))
    throw new ConfigurationValidation(
      `${name}: use a UTC timestamp, for example 2026-12-01T12:00:00Z.`,
    );
  return value;
}

export function timeKey(value: string) {
  const [seconds, fraction = ""] = value.slice(0, -1).split(".");
  return seconds + "." + fraction.padEnd(6, "0");
}

export function canonicalAddress(value: string | null | undefined) {
  if (!value) return null;
  return new URL("http://" + (value.includes(":") ? `[${value}]` : value))
    .hostname;
}
