import type { HTMLAttributes } from 'react';
import { cx } from '../../../utils/cx';
import styles from './Panel.module.css';

export interface PanelProps extends HTMLAttributes<HTMLElement> {
  as?: 'section' | 'aside' | 'div' | 'article';
  raised?: boolean;
}

/** A work surface: 14px radius on the cream canvas (spec 07, 28e). */
export default function Panel({ as: Tag = 'section', raised = false, className, ...rest }: PanelProps) {
  return <Tag className={cx(styles.panel, raised && styles.raised, className)} {...rest} />;
}
