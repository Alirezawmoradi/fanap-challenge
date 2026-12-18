import styles from './Spinner.module.css';

/** Decorative: the caller shows the text that says what is happening. */
export default function Spinner() {
  return <span className={styles.spinner} aria-hidden="true" />;
}
