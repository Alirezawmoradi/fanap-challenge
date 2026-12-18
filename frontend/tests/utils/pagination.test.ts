// Spec 07, decision 25 [lists]: the messages table's paging maths, a pure function.
// start is the 0-based index of the first row on the page, end the index after the last one.
import { paginate } from '../../src/utils/pagination';

describe('paginate', () => {
  it.each([
    // [total, requested page, size] -> page, pageCount, start, end
    [332, 1, 25, { page: 1, pageCount: 14, start: 0, end: 25 }],
    [332, 2, 25, { page: 2, pageCount: 14, start: 25, end: 50 }],
    [332, 14, 25, { page: 14, pageCount: 14, start: 325, end: 332 }],
    [50, 2, 25, { page: 2, pageCount: 2, start: 25, end: 50 }], // an exact multiple has no empty last page
    [25, 1, 25, { page: 1, pageCount: 1, start: 0, end: 25 }],
    [1, 1, 25, { page: 1, pageCount: 1, start: 0, end: 1 }],
  ])('%i rows, page %i of size %i', (total, page, size, expected) => {
    expect(paginate(total, page, size)).toEqual(expected);
  });

  it('clamps a page past the end to the last page, and one below 1 to the first', () => {
    expect(paginate(332, 15, 25)).toEqual({ page: 14, pageCount: 14, start: 325, end: 332 });
    expect(paginate(332, 0, 25)).toEqual({ page: 1, pageCount: 14, start: 0, end: 25 });
  });

  it('0 rows is one empty page', () => {
    expect(paginate(0, 1, 25)).toEqual({ page: 1, pageCount: 1, start: 0, end: 0 });
  });
});
