import type { ReactNode } from 'react';
import { cx } from '../../../utils/cx';
import styles from './Collapsible.module.css';

export interface CollapsibleProps {
  summary: ReactNode;
  children: ReactNode;
  className?: string;
}

/** Native <details>: keyboard and screen-reader support for free. Closed by default. */
export default function Collapsible({ summary, children, className }: CollapsibleProps) {
  return (
    <details className={cx(styles.details, className)}>
      <summary className={styles.summary}>{summary}</summary>
      <div className={styles.body}>{children}</div>
    </details>
  );
}
