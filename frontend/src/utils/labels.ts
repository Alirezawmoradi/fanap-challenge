import { fa } from '../constants/fa';
import type { Category, CategorySource } from '../types/api';

export const categoryLabel = (category: Category): string => fa.categories.labels[category] ?? category;

/** «مدل» for llm / cache / seed, «قواعد کلیدواژه» for rules (spec 07, decision 13). */
export const sourceLabel = (source: CategorySource): string =>
  source === 'rules' ? fa.categorySource.rules : fa.categorySource.model;

/** Known channels in Persian; anything else as received. */
export const channelLabel = (channel: string): string => fa.channels[channel] ?? channel;
