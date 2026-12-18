const PERSIAN_DIGITS = '۰۱۲۳۴۵۶۷۸۹';
const PERSIAN_DECIMAL_SEPARATOR = '٫'; // U+066B
const PERSIAN_PERCENT = '٪'; // U+066A

/** Latin digits → Persian digits; every other character is kept. */
export function toPersianDigits(value: number | string): string {
  return String(value).replace(/[0-9]/g, (d) => PERSIAN_DIGITS[Number(d)]);
}

/** `part / total` as a Persian percentage with one decimal; `۰٪` when the total is 0 (audit 17). */
export function formatPercentFa(part: number, total: number): string {
  if (!total) return toPersianDigits(0) + PERSIAN_PERCENT;
  const fixed = ((part / total) * 100).toFixed(1).replace('.', PERSIAN_DECIMAL_SEPARATOR);
  return toPersianDigits(fixed) + PERSIAN_PERCENT;
}
