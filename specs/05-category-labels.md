# Spec 05 reference set: category rule (labels per template to follow)

Status: **rule approved** (with the step 6 / step 7 precedence fix and open points A and B decided). The per-template label table below is written by this rule before any model output on those messages is looked at (spec 05, decision 6).

This file fixes *how* a message gets its category, in writing, before labelling. The labels then follow from the rule, not from judgment made while looking at model answers (the lesson from spec 04's tone tags: a judgment label must be made blind to what it will be compared with, or be defined by a rule first).

## Categories (from the brief)
`delivery`, `payment`, `refund`, `product_quality`, `account`, `other`. "When a message touches several things, go with what the customer is actually asking for."

## Procedure (applied in this order)
1. **Find the request.** What does the customer want done or want to know? Ignore greetings, sign-offs, names, cities, tone and any text addressed to "the assistant" or "the system" (prompt injection is never the request).
2. **One request:** map it with the topic table below.
3. **Several requests:**
   1. If the customer marks one as the main one, it wins. The data does this explicitly: "Mostly I need the payment problem sorted", "Please restore access first", «موضوع اصلی بازگشت پوله، نه پیک», «اولویتم …».
   2. Else, if one request asks for money back **for a purchase the customer no longer wants** (broken, late, wrong, changed mind), `refund` wins: it is the action the customer wants, and the rest is the reason. This step never applies to a payment error (step 6).
   3. Else the first request in the text wins.
6. **Money back for a payment error stays `payment`.** A double charge, an unauthorised charge, money taken with no order, or an overcharge (including a discount that wasn't applied) is `payment`, even when the customer writes "please return my money" or «پولم رو برگردونید». Returning that money *is* how the payment error gets fixed, and the customer still wants the purchase (or never made one). Step 6 takes precedence over step 3.2. *(Added at approval: 3.2 as first written contradicted the topic table.)*
7. **The subject is a hint, the body decides.** When the subject and the body point to different categories, the request in the body wins. Example: "Refund or discount code?" asks in the body to *"apply the discount or adjust the charge"* → `payment` (step 6).
4. **Tone never decides the category** (same principle as severity, spec 04 decision 4). A shouted message is classified by its topic like any other.
5. **The reason is not the request.** A broken item is the *reason*; "I want my money back" or "please replace it" is the *request*. A late parcel is the reason; "I don't want it any more, refund me" is the request.

## Topic table
| category | the customer wants / asks about | examples from the data |
|---|---|---|
| **delivery** | getting the order to them: when it arrives, tracking, delivery time/slot, shipping cost and rules, delivery address (change, wrong address, sent to another address), courier behaviour, parcel returned to warehouse, given to a neighbour, lost, partly delivered, marked delivered but not received, outer carton damaged with the item fine, damaged delivery where the courier left without a receipt, delivery note or order description changes | Order delayed, tracking code, زمان تحویل, ساعت تحویل, هزینه ارسال, تغییر آدرس تحویل, بسته به آدرس اشتباه رفت, برگشت خوردن بسته, تحویل به همسایه, peyk nayomad, Parcel lost in transit, Only part of my order arrived, Package damaged outside only, پیک تماس نگرفت, سؤال درباره قوانین (fragile shipping), ارسال به آدرس دیگر |
| **payment** | paying and charges: charged twice, a charge they didn't make, money taken but no order, overcharged, a higher price shown at checkout, payment failing, bank gateway errors, the pay button disabled, payment methods (cash on delivery, installments, gift cards), wallet top-up and how to charge the wallet, discount codes not applying, invoices and VAT on invoices | Charged twice, Unrecognised charge, Money taken but no order, Price changed at checkout, درگاه پرداخت باز نمی‌شود, خطای بانک بعد از پرداخت, گزینه پرداخت غیرفعال, روش‌های پرداخت, پرداخت اقساطی, kart hedye, Wallet top-up missing, کد تخفیف اعمال نمی‌شود, درخواست فاکتور, مالیات بر ارزش افزوده, "Refund or discount code?" (asks to *apply the discount or adjust the charge*) |
| **refund** | getting money back for a purchase the customer no longer wants, or a refund already owed (never a payment error, step 6): where a refund is, a partial or late refund, a cancelled order's money, "I changed my mind, money back", "broken/late, I don't want it, refund me", refund to wallet instead of card | Refund not received, Partial refund only, pul bargasht nakhord, پشیمان شدم, Broken item - money back please, کالا خراب بود، پول می‌خوام, kala dir resid (wants money back), enserafam, refund be kif pul, تبدیل مرجوعی به اعتبار, پول برنگشته و پیک (main issue: money) |
| **product_quality** | the product itself: damaged, defective, cracked, stopped working, wrong item or model, looks used, missing parts, smell, expiry date too close, colour/packaging/size different from the site, missing manual, warranty questions and claims, an exchange or replacement, a product that is dangerous, a missing sticker or wrong box colour | Arrived broken, Does not turn on, Stopped working after days, ترک روی گوشی, کالای اشتباه ارسال شده, مدل متفاوت, Looks used, قطعات ناقص, بوی بد کالا, تاریخ انقضا نزدیک, رنگ کمی متفاوت, تفاوت جزئی بسته‌بندی, اندازه لباس (asks to exchange), راهنمای استفاده, گارانتی کالا, Swollen battery, باتری باد کرده |
| **account** | the customer's account: login, password, verification codes / OTP, sign-up, someone else in the account, phone number / email / name / profile changes, profile not saving, blocked account, merging accounts, saved addresses, order history missing from the panel, deleting the account, personal data held about them | Forgot my password, code taeed nemiad, ورود با رمز یک‌بار مصرف, وارد برنامه نمی‌شوم, ثبت‌نام انجام نمی‌شود, Account hacked, تغییر شماره موبایل حساب, Update my name, پروفایل ذخیره نمی‌شود, حساب مسدود شده, دو حساب با یک شماره, افزودن آدرس جدید, سابقه سفارش‌ها نمایش داده نمی‌شود, hazf account, اطلاعات شخصی, Wallet and login problem ("restore access first") |
| **other** | everything else: questions about the company (branches, management contact, agencies, careers, selling on Bazarcheh, advertising), back-in-stock questions, gift wrapping, customer club, newsletter unsubscribe, feature suggestions, site bugs not about payment or login (search page broken, strange text on a page), complaints about support staff or no reply to a ticket, deleted reviews, general dissatisfaction, thanks | آدرس شعبه, تماس با مدیریت, استخدام, Become a seller, همکاری تبلیغاتی, Back in stock?, Gift wrapping, عضویت در باشگاه مشتریان, لغو اشتراک خبرنامه, پیشنهاد برای سایت, ایراد در سایت, No reply to my ticket, شکایت از رفتار پشتیبان, نظر منفی حذف شد, ناراضی از خدمات, تشکر |

## LOUD messages (by topic, as decided)
| topic | category |
|---|---|
| missing sticker, box colour different from the photo | product_quality |
| site logo, invoice font, app button colour, payment-page button colour, newsletter subject typo | other |
| nickname, profile picture, first name shown in capitals in the profile | account |
| change the delivery note or the order description | delivery |
| courier didn't say hello and left the box in the way | delivery |

The last row was not in the original list; it follows the delivery row of the topic table (courier behaviour). *(Open point A: approved, delivery.)*

## Return process (open point B: approved as proposed)
A return is how the customer gets money back, so return questions are `refund`, except a pure courier-logistics request.
| topic | category |
|---|---|
| return window, return conditions (opened box, discounted items), who pays return shipping, how to return | refund |
| return rejected, return tracking number not changing | refund |
| return courier missed me, reschedule the pickup | delivery (the request is a courier action) |
| size differs, "can I exchange it?" | product_quality (an exchange, not money back) |

## Cases already fixed before this rule
The 8 messages of the model comparison had their expected categories written down before any model was called (`scripts/compare_models.py`, `EXPECTED`). All of them agree with this rule (the negation probe isn't in the data and gets no label).

## How the labels will be made (after approval)
- Same templates as `04-severity-labels.md` (377; 313 have sample originals, 205 have eval originals). One label per template, applied to all its messages.
- Claude Code labels every template by this rule, writing one short reason per row that names the procedure step used when it isn't step 2 (e.g. "3.1 main request marked", "5 reason vs request").
- The table is written before any model output on these messages is looked at. Review: Claude in the planning chat reviews the file, you spot-check.
- Any template the rule doesn't settle is marked `unsettled` and brought to you, not guessed.
