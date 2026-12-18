import type { ButtonHTMLAttributes } from 'react';
import { cx } from '../../../utils/cx';
import styles from './Button.module.css';

export type ButtonVariant = 'primary' | 'outline' | 'onBrand' | 'ghost';

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant;
}

/** Pill button for actions (spec 07, 28e). A native <button>, type="button" unless given. */
export default function Button({ variant = 'primary', type = 'button', className, ...rest }: ButtonProps) {
  return <button type={type} className={cx(styles.button, styles[variant], className)} {...rest} />;
}
