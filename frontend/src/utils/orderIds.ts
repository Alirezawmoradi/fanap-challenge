export interface TextSegment {
  text: string;
  isOrderId: boolean;
}

// Same rule as backend/app/orders.py: BZ (any case), one of six dashes (hyphen, U+2010, U+2011,
// en dash, em dash, minus), Latin/Persian/Arabic-Indic digits, no Latin letter or digit before BZ.
const ORDER_ID = /(?<![A-Za-z0-9])BZ[-\u2010\u2011\u2013\u2014\u2212][0-9\u06F0-\u06F9\u0660-\u0669]+/giu;

/** Splits text into plain and order-ID segments for highlighting with React elements, never HTML
 *  (spec 07, decision 20). The segments always join back to the input. */
export function splitOrderIds(text: string): TextSegment[] {
  const segments: TextSegment[] = [];
  let last = 0;
  for (const match of text.matchAll(ORDER_ID)) {
    const start = match.index ?? 0;
    if (start > last) segments.push({ text: text.slice(last, start), isOrderId: false });
    segments.push({ text: match[0], isOrderId: true });
    last = start + match[0].length;
  }
  if (last < text.length) segments.push({ text: text.slice(last), isOrderId: false });
  return segments;
}
