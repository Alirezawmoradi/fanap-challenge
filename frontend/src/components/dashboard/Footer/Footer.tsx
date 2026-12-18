import { fa } from '../../../constants/fa';
import styles from './Footer.module.css';

export default function Footer() {
  return <footer className={styles.footer}>{fa.app.credit}</footer>;
}
