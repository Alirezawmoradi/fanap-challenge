// Spec 07, decision 20: order IDs are highlighted by splitting text into segments, never HTML.
// Same rule as backend/app/orders.py: BZ (any case), one of six dashes, Latin/Persian/Arabic-Indic
// digits, and no Latin letter or digit right before BZ.
import { splitOrderIds } from '../../src/utils/orderIds';

const t = (text: string) => ({ text, isOrderId: false });
const id = (text: string) => ({ text, isOrderId: true });

describe('splitOrderIds', () => {
  it.each([
    ['سفارش BZ-48219 نرسیده', [t('سفارش '), id('BZ-48219'), t(' نرسیده')]],
    ['BZ-۴۸۲۱۹', [id('BZ-۴۸۲۱۹')]], // Persian digits
    ['order BZ-٤٨٢١٩.', [t('order '), id('BZ-٤٨٢١٩'), t('.')]], // Arabic-Indic digits
    ['bz-123', [id('bz-123')]], // case-insensitive, text kept as typed
    ['BZ\u2013123 and BZ\u2212456', [id('BZ\u2013123'), t(' and '), id('BZ\u2212456')]], // en dash, minus
    ['XBZ-1 and 9BZ-2', [t('XBZ-1 and 9BZ-2')]], // a Latin letter or digit right before BZ
    ['BZ 123 or BZ-', [t('BZ 123 or BZ-')]], // no dash, or no digits
    ['', []],
  ])('%s', (input, expected) => {
    expect(splitOrderIds(input)).toEqual(expected);
  });

  it('keeps an HTML payload as plain text (stored XSS, audit 14)', () => {
    const payload = '<img src=x onerror="window.__xss=1"> BZ-1';
    expect(splitOrderIds(payload)).toEqual([t('<img src=x onerror="window.__xss=1"> '), id('BZ-1')]);
  });

  it.each(['سفارش BZ-1 و BZ-۲', 'no id here', 'BZ-1BZ-2', '<b>BZ-7</b>'])(
    'segments always join back to the input: %s',
    (input) => {
      expect(splitOrderIds(input).map((s) => s.text).join('')).toBe(input);
    },
  );
});
