// Spec 07, decisions 8, 9, 24: Persian digits in visible text; percentages with one decimal.
import { formatPercentFa, toPersianDigits } from '../../src/utils/digits';

describe('toPersianDigits', () => {
  it.each([
    [0, '۰'],
    [7, '۷'],
    [1234567890, '۱۲۳۴۵۶۷۸۹۰'],
    [-5, '-۵'],
    ['10:30', '۱۰:۳۰'],
    ['1405/08/04', '۱۴۰۵/۰۸/۰۴'],
    ['۱۲ و 3', '۱۲ و ۳'], // Persian digits stay, Latin ones convert
    ['', ''],
  ])('%s -> %s', (input, expected) => {
    expect(toPersianDigits(input)).toBe(expected);
  });
});

describe('formatPercentFa', () => {
  it.each([
    [4, 10, '۴۰٫۰٪'],
    [1, 3, '۳۳٫۳٪'],
    [2, 3, '۶۶٫۷٪'],
    [0, 10, '۰٫۰٪'],
    [10, 10, '۱۰۰٫۰٪'],
    [0, 0, '۰٪'], // audit 17: total 0 is not NaN
  ])('%i of %i -> %s', (part, total, expected) => {
    expect(formatPercentFa(part, total)).toBe(expected);
  });
});
