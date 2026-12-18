import { splitOrderIds } from '../../../utils/orderIds';

/** Customer text with order IDs highlighted, as React text only: never HTML (spec 07, 20). */
export default function OrderText({ text }: { text: string }) {
  return (
    <>
      {splitOrderIds(text).map((s, i) =>
        s.isOrderId ? (
          <mark key={i}>
            <bdi>{s.text}</bdi>
          </mark>
        ) : (
          s.text
        ),
      )}
    </>
  );
}
