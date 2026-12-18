// Spec 07, decision 9 (countdown text) and 28d (colour state by threshold).
import { breachLevel, describeMinutesLeft } from '../../src/utils/duration';

describe('describeMinutesLeft', () => {
  it.each([
    [120, '۲ ساعت کاری مانده'],
    [80, '۱ ساعت و ۲۰ دقیقه کاری مانده'],
    [61, '۱ ساعت و ۱ دقیقه کاری مانده'],
    [60, '۱ ساعت کاری مانده'],
    [59, '۵۹ دقیقه کاری مانده'],
    [1, '۱ دقیقه کاری مانده'],
    [0, 'مهلت همین حالا تمام شد'],
    [-1, '۱ دقیقه کاری از مهلت گذشته'],
    [-60, '۱ ساعت کاری از مهلت گذشته'],
    [-185, '۳ ساعت و ۵ دقیقه کاری از مهلت گذشته'],
    [-2370, '۳۹ ساعت و ۳۰ دقیقه کاری از مهلت گذشته'], // largest overdue in the sample: hours, never days
  ])('%i -> %s', (minutes, expected) => {
    expect(describeMinutesLeft(minutes)).toBe(expected);
  });
});

describe('breachLevel', () => {
  it.each([
    [-2370, 'overdue'],
    [-1, 'overdue'],
    [0, 'overdue'], // exactly 120 minutes waited counts as overdue
    [1, 'near'],
    [30, 'near'], // NEAR_BREACH_MINUTES
    [31, 'normal'],
    [120, 'normal'],
  ])('%i -> %s', (minutes, expected) => {
    expect(breachLevel(minutes)).toBe(expected);
  });
});
