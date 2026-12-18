export interface PageSlice {
  /** The page shown, 1-based, clamped to 1..pageCount. */
  page: number;
  /** At least 1: zero rows are one empty page. */
  pageCount: number;
  /** 0-based index of the first row on the page. */
  start: number;
  /** Index after the last row on the page (exclusive). */
  end: number;
}

/** Which rows a page shows (spec 07, decision 25). Pure: no React, no text. */
export function paginate(total: number, page: number, pageSize: number): PageSlice {
  const pageCount = Math.max(1, Math.ceil(total / pageSize));
  const current = Math.min(Math.max(1, page), pageCount);
  const start = (current - 1) * pageSize;
  return {
    page: current,
    pageCount,
    start,
    end: Math.min(start + pageSize, total),
  };
}
