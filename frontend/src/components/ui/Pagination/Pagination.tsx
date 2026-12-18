import Button from '../Button';
import styles from './Pagination.module.css';

export interface PaginationProps {
  /** 1-based current page. */
  page: number;
  pageCount: number;
  onPageChange: (page: number) => void;
  /** Accessible name of the <nav>. */
  label: string;
  previousLabel: string;
  nextLabel: string;
  /** Already formatted by the caller, e.g. "page 2 of 14". */
  pageText: string;
  /** Already formatted by the caller, e.g. "showing 26 to 50 of 332". */
  rangeText: string;
}

/** Previous / next page controls (spec 07, decision 25). Generic: every text comes in as a prop. */
export default function Pagination({
  page,
  pageCount,
  onPageChange,
  label,
  previousLabel,
  nextLabel,
  pageText,
  rangeText,
}: PaginationProps) {
  return (
    <nav className={styles.nav} aria-label={label}>
      <Button variant="outline" className={styles.button} disabled={page <= 1} onClick={() => onPageChange(page - 1)}>
        {previousLabel}
      </Button>
      {/* Changes only on a click, so announcing it politely never interrupts. */}
      <p className={styles.status} aria-live="polite">
        <span>{pageText}</span>
        <span className={styles.range}>{rangeText}</span>
      </p>
      <Button
        variant="outline"
        className={styles.button}
        disabled={page >= pageCount}
        onClick={() => onPageChange(page + 1)}
      >
        {nextLabel}
      </Button>
    </nav>
  );
}
