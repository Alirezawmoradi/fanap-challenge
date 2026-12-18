import type { HTMLAttributes } from 'react';
import { cx } from '../../../utils/cx';
import styles from './Badge.module.css';

/** overdue / near: state (strong); brand: neutral strong; neutral / info: muted model signals. */
export type BadgeTone = 'neutral' | 'info' | 'brand' | 'overdue' | 'near';

export interface BadgeProps extends HTMLAttributes<HTMLSpanElement> {
  tone?: BadgeTone;
}

export default function Badge({ tone = 'neutral', className, ...rest }: BadgeProps) {
  return <span className={cx(styles.badge, styles[tone], className)} {...rest} />;
}
