// Every Persian string of the UI lives here (spec 07, architecture rules). Grows step by step.

export const fa = {
  unknown: 'نامشخص',
  duration: {
    hours: (h: string) => `${h} ساعت`,
    minutes: (m: string) => `${m} دقیقه`,
    and: ' و ',
    leftSuffix: ' کاری مانده',
    overdueSuffix: ' کاری از مهلت گذشته',
    dueNow: 'مهلت همین حالا تمام شد',
  },
} as const;
