export const ENVIRONMENTAL_SCHEDULED_EVENT_STORE = 'scheduledEvents';

const ISO_INSTANT = /^(\\d{4})-(\\d{2})-(\\d{2})[Tt](\\d{2}):(\\d{2}):(\\d{2})(?:\\.(\\d{1,9}))?([Zz]|([+-])(\\d{2}):(\\d{2}))$/;

/**
 * Parse a timezone-qualified ISO-8601 instant without Date.parse's permissive
 * locale parsing or millisecond-only precision. Invalid calendar dates,
 * missing offsets and invalid offset fields fail closed.
 */
export function parseEnvironmentalInstantNanoseconds(value: string): bigint | null {
  if (typeof value !== 'string') return null;
  const match = ISO_INSTANT.exec(value);
  if (!match || match[0] !== value) return null;

  const year = Number(match[1]);
  const month = Number(match[2]);
  const day = Number(match[3]);
  const hour = Number(match[4]);
  const minute = Number(match[5]);
  const second = Number(match[6]);
  const fraction = (match[7] ?? '').padEnd(9, '0');
  const offsetSign = match[9] === '-' ? -1 : 1;
  const offsetHour = Number(match[10] ?? '0');
  const offsetMinute = Number(match[11] ?? '0');

  if (month < 1 || month > 12 || hour > 23 || minute > 59 || second > 59 ||
      offsetHour > 23 || offsetMinute > 59) return null;

  const date = new Date(0);
  date.setUTCFullYear(year, month - 1, day);
  date.setUTCHours(hour, minute, second, 0);
  if (date.getUTCFullYear() !== year || date.getUTCMonth() !== month - 1 ||
      date.getUTCDate() !== day || date.getUTCHours() !== hour ||
      date.getUTCMinutes() !== minute || date.getUTCSeconds() !== second) return null;

  const fractionalNanoseconds = BigInt(fraction || '0');
  date.setUTCMilliseconds(Number(fractionalNanoseconds / 1_000_000n));
  const localInstant = BigInt(date.getTime()) * 1_000_000n +
    (fractionalNanoseconds % 1_000_000n);
  const offsetNanoseconds = BigInt(offsetSign * (offsetHour * 60 + offsetMinute)) *
    60_000_000_000n;
  return localInstant - offsetNanoseconds;
}

/** Scheduling is millisecond-granular; journal chronology retains nanoseconds. */
export function environmentalInstantEpochMilliseconds(value: string): number {
  const instant = parseEnvironmentalInstantNanoseconds(value);
  if (instant === null) throw new TypeError('Timestamp must be a timezone-qualified ISO-8601 instant.');
  let milliseconds = instant / 1_000_000n;
  if (instant < 0n && instant % 1_000_000n !== 0n) milliseconds -= 1n;
  const result = Number(milliseconds);
  if (!Number.isSafeInteger(result)) throw new TypeError('Timestamp is outside the safe scheduling range.');
  return result;
}
