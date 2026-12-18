import type { HTMLAttributes } from 'react';
import { cx } from '../../../utils/cx';
import styles from './Banner.module.css';

export type BannerTone = 'info' | 'warning' | 'error';

export interface BannerProps extends HTMLAttributes<HTMLDivElement> {
  tone?: BannerTone;
}

export default function Banner({ tone = 'info', className, ...rest }: BannerProps) {
  return <div className={cx(styles.banner, styles[tone], className)} {...rest} />;
}
