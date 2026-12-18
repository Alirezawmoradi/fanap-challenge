// GENERATED from backend/app/drafts.py: WARNING_TEXT, formatted like warning(code) as "<code>: <text>"
// (spec 06, decision 18). Every draft warning the API can return. Regenerate instead of editing by hand:
// python -I scripts/gen_draft_warnings_fixture.py
export const DRAFT_WARNINGS = {
  empty_message: "empty_message: پیام مشتری خالی است، پس پیش‌نویسی ساخته نشد.",
  llm_not_configured: "llm_not_configured: سرویس هوش مصنوعی تنظیم نشده است. لطفاً پاسخ را خودتان بنویسید.",
  llm_rate_limited: "llm_rate_limited: سهمیه سرویس هوش مصنوعی فعلاً پر شده است. کمی بعد دوباره امتحان کنید یا پاسخ را خودتان بنویسید.",
  llm_auth: "llm_auth: کلید سرویس هوش مصنوعی پذیرفته نشد. لطفاً به مدیر فنی خبر دهید و پاسخ را خودتان بنویسید.",
  llm_timeout: "llm_timeout: سرویس هوش مصنوعی به‌موقع پاسخ نداد. دوباره امتحان کنید یا پاسخ را خودتان بنویسید.",
  llm_error: "llm_error: سرویس هوش مصنوعی در دسترس نیست. دوباره امتحان کنید یا پاسخ را خودتان بنویسید.",
  llm_invalid_output: "llm_invalid_output: پاسخ سرویس هوش مصنوعی خالی یا ناقص بود. دوباره امتحان کنید یا پاسخ را خودتان بنویسید.",
  internal_error: "internal_error: هنگام ساخت پیش‌نویس خطای داخلی رخ داد. لطفاً پاسخ را خودتان بنویسید.",
  contains_html: "contains_html: پیش‌نویس شامل کد HTML بود و نمایش داده نشد. لطفاً پاسخ را خودتان بنویسید.",
  contains_link: "contains_link: پیش‌نویس شامل لینک یا ایمیل بود و نمایش داده نشد. لطفاً پاسخ را خودتان بنویسید.",
  contains_digits: "contains_digits: پیش‌نویس شامل عدد بود و نمایش داده نشد. لطفاً پاسخ را خودتان بنویسید.",
  contains_amount: "contains_amount: پیش‌نویس شامل مبلغ بود و نمایش داده نشد. لطفاً پاسخ را خودتان بنویسید.",
  contains_date: "contains_date: پیش‌نویس شامل تاریخ یا زمان بود و نمایش داده نشد. لطفاً پاسخ را خودتان بنویسید.",
  contains_money_promise: "contains_money_promise: پیش‌نویس وعده بازگشت پول یا پرداخت می‌داد و نمایش داده نشد. لطفاً پاسخ را خودتان بنویسید.",
  contains_compensation: "contains_compensation: پیش‌نویس وعده جبران یا امتیاز (مثل اعتبار، تخفیف یا ارسال رایگان) می‌داد و نمایش داده نشد. لطفاً پاسخ را خودتان بنویسید.",
  wrong_language: "wrong_language: پیش‌نویس به زبان مشتری نبود و نمایش داده نشد. لطفاً پاسخ را خودتان بنویسید.",
} as const;

export type DraftWarningCode = keyof typeof DRAFT_WARNINGS;
