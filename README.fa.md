<h1 dir="rtl" align="right">TaghcheExtractor</h1>

[![Build](https://github.com/alisadeghiaghili/TaghcheExtractor/actions/workflows/build.yml/badge.svg)](https://github.com/alisadeghiaghili/TaghcheExtractor/actions/workflows/build.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python 3.13](https://img.shields.io/badge/python-3.13-blue.svg)](requirements.txt)
[![Version 2.2.1](https://img.shields.io/badge/version-2.2.1-blue.svg)](CHANGELOG.md)

[English](README.md) | **فارسی** | [Deutsch](README.de.md)

<p dir="rtl" align="right">TaghcheExtractor یک ابزار کوچک رومیزی برای ویندوز است؛ برای کسانی که در <bdi dir="ltr">taaghche.com</bdi> کتاب می‌خوانند و می‌خواهند یک نسخه آفلاین و مناسب‌چاپ از کتابی که از قبل باز دارند در اختیار داشته باشند. این برنامه کتاب را صفحه‌به‌صفحه در یک پنجره واقعی Firefox که با Selenium<sup id="fnref-selenium"><a href="#fn-selenium">۱</a></sup> رانده می‌شود می‌گردد، هر صفحه را به‌صورت یک تصویر خاکستریِ تمیز ذخیره می‌کند، شماره صفحه خوانا را روی آن می‌زند و همه را در یک فایل <code>result.pdf</code> جمع می‌کند.</p>

<p dir="rtl" align="right">اهمیتش از آنجا است که صفحات همان‌طور که رندر می‌شوند گرفته می‌شوند — بدون دیالوگ پرینت و بدون کار دستی صفحه‌به‌صفحه — و از آنجا که اجرای طولانی ذاتاً طولانی است (بین صفحه‌ها فاصله‌های مؤدبانه گذاشته می‌شود)، اجرای نصفه‌مانده قابل <bdi dir="ltr">ازسرگیری</bdi><sup id="fnref-resume"><a href="#fn-resume">۲</a></sup> است: اگر اجرا کرش کند یا لغو شود، با زدن دوباره Capture از اولین صفحه جامانده ادامه پیدا می‌کند.</p>

<h2 dir="rtl" align="right">ویژگی‌ها</h2>

<ul dir="rtl" align="right">
<li>تصویر صفحات خاکستری با وضوح <bdi dir="ltr">300 DPI</bdi> و شماره صفحه وسط‌چین در پایین هر صفحه.</li>
<li>ساخت PDF با یک کلیک از همه صفحات (<bdi dir="ltr">img2pdf</bdi>، بدون افت کیفیت و با مصرف حافظه کم).</li>
<li>رابط گرافیکی واکنش‌گرا: گرفتن صفحات روی یک رشته جدا اجرا می‌شود، با نوار پیشرفت، زمان تقریبی باقیمانده اندازه‌گیری‌شده، و دکمه Cancel که حتی وسط فاصله‌ها کار می‌کند.</li>
<li>اجرای قابل ازسرگیری: صفحاتی که قبلاً گرفته شده‌اند خودکار رد می‌شوند.</li>
<li>پوشه خروجی، حاشیه‌های سفید (چهار طرف) و اندازه پنجره قابل تنظیم‌اند؛ تنظیمات بین اجراها حفظ می‌شوند.</li>
<li>فاصله‌های مؤدبانه بین صفحه‌ها (۰ تا ۵ ثانیه تصادفی، به‌علاوه ۱۵ ثانیه مکث هر ۲۵ صفحه) از قبل تعبیه شده‌اند تا به سایت فشار نیاید.</li>
</ul>

<h2 dir="rtl" align="right">شروع سریع</h2>

<p dir="rtl" align="right">به پایتون ۳.۱۰ یا بالاتر روی ویندوز (توسعه و تست CI روی ۳.۱۳) و Firefox نیاز دارید.</p>

```bat
git clone https://github.com/alisadeghiaghili/TaghcheExtractor.git
cd TaghcheExtractor
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

<p dir="rtl" align="right">پنجره برنامه — با رابط کاربری فارسی و راست‌چین — باز می‌شود. به‌عنوان جایگزین می‌توانید فایل <code>TaghcheExtractor-windows-x64.zip</code> پیوست‌شده به <a href="https://github.com/alisadeghiaghili/TaghcheExtractor/releases/latest">آخرین ریلیز</a> (یا artifact ساخته‌شده در CI برای آخرین کامیت <bdi dir="ltr">main</bdi>) را دانلود کنید: یک zip شامل exe مستقل به‌همراه یک پوشه Firefox قابل‌حمل. آن را هر جا باز کنید و <code>TaghcheExtractor.exe</code> را اجرا کنید (به <a href="#توسعه-و-بیلد">توسعه و بیلد</a> نگاه کنید). فایل تنها <code>TaghcheExtractor.exe</code> هم به‌عنوان asset جدا پیوست شده است؛ برای ماشینی که Firefox از قبل نصب دارد (یا پوشه <code>firefox</code> کنار exe هست) مناسب است و geckodriver را همچنان در خود دارد.</p>

<h2 dir="rtl" align="right">طرز استفاده</h2>

<ol dir="rtl" align="right">
<li>پوشهٔ خروجی را در گروه «محل ذخیرهٔ فایل‌ها» تنظیم کنید. حاشیه‌های سفید اضافه و پهنای/بلندی پنجره در گروه جمع‌شدهٔ «تنظیمات پیشرفته» هستند و فقط در صورت نیاز بازشان کنید.</li>
<li>دکمهٔ «شروع دریافت» را بزنید. Firefox باز می‌شود و به <bdi dir="ltr">taaghche.com</bdi> می‌رود؛ کتاب موردنظرتان را در نمای مطالعه باز کنید. ابزار تا ۶۰ ثانیه منتظر می‌ماند تا شمارنده صفحه (<code>#totalPages</code>) ظاهر شود و بعد شروع می‌کند.</li>
<li>نوار پیشرفت و زمان تقریبی باقیمانده را ببینید. با دکمهٔ «لغو» می‌توانید متوقف کنید؛ Firefox تمیز بسته می‌شود و هرچه تا آن لحظه گرفته شده روی دیسک می‌ماند.</li>
<li>وقتی تمام شد، پوشهٔ خروجی شامل <code>0.png … N.png</code> (خاکستری، <bdi dir="ltr">300 DPI</bdi>) و <code>result.pdf</code> است؛ در پنجرهٔ پایان هم دکمهٔ «باز کردن پوشهٔ خروجی» وجود دارد.</li>
<li>اگر اجرا نصفه ماند، دوباره «شروع دریافت» را با همان پوشهٔ خروجی بزنید: صفحات موجود رد می‌شوند و اجرا از اولین صفحه جامانده ادامه می‌یابد.</li>
</ol>

<h2 dir="rtl" align="right">نحوه کار</h2>

<p dir="rtl" align="right">رشته رابط گرافیکی هرگز مستقیم با مرورگر کار نمی‌کند. <code>MainWindow</code> یک <code>CaptureConfig</code> را به <code>CaptureWorker</code> (یک <bdi dir="ltr">QThread</bdi><sup id="fnref-qthread"><a href="#fn-qthread">۳</a></sup>) می‌سپارد که <code>TaaghcheScraper</code> را اجرا می‌کند:</p>

<ul dir="rtl" align="right">
<li><code>scraper.py</code> با انتظار صریح برای عنصرها، کانواس کتاب را با <code>toDataURL</code> می‌خواند و کلیک روی صفحه بعد را در صورت کهنه یا مسدود شدن عنصر، دوباره تلاش می‌کند.</li>
<li><code>imaging.py</code> حاشیه‌های پیکربندی‌شده را می‌برد، حاشیه سفید اضافه می‌کند، شماره صفحه را می‌زند و خاکستری می‌کند.</li>
<li><code>pdf_builder.py</code> <code>result.pdf</code> را از تصاویر ذخیره‌شده صفحه‌ها می‌سازد.</li>
</ul>

<p dir="rtl" align="right">پیشرفت، وضعیت و لغو از طریق سیگنال‌های Qt و یک پرچم لغو که دوره‌ای چک می‌شود به GUI برمی‌گردند — بدون حالت مشترکِ قابل تغییر بین رشته‌ها.</p>

<details dir="rtl" align="right">
<summary>جزئیات فنی برای بررسی دقیق‌تر</summary>

<ul dir="rtl" align="right">
<li><bdi dir="ltr">همگام‌سازی:</bdi> هر تعامل با سایت از <code>WebDriverWait</code> با زمان پایان مشخص استفاده می‌کند (۶۰ ثانیه برای شمارنده اولیه صفحه، ۳۰ ثانیه برای هر عنصر). تنها خواب‌های باقی‌مانده، فاصله‌های مؤدبانه ضدتشخیص هستند که هر ۰٫۲۵ ثانیه برای لغو چک می‌شوند.</li>
<li><bdi dir="ltr">معنای ازسرگیری:</bdi> صفحه‌ای رد می‌شود که <code>{n}.png</code> آن وجود داشته و خالی نباشد. اجرا همچنان صفحه‌به‌صفحه پیمایش می‌کند (سایت ضمانتی برای پرش مستقیم صفحه ندارد)، پس ازسرگیری زمان گرفتن تصویر را ذخیره می‌کند، نه زمان پیمایش را.</li>
<li><bdi dir="ltr">ریاضی حاشیه‌ها:</bdi> کادر برش برابر است با <code>(max(0, o.left − a.left), max(0, o.top − a.top), w − o.right + a.right, h − o.bottom + a.bottom)</code> و سپس حاشیه‌های اضافه به‌صورت حاشیه سفید دور برش قرار می‌گیرند.</li>
<li><bdi dir="ltr">بایت‌های کانواس:</bdi> پیشوند <code>data:image/png;base64,</code> بیست‌ودو کاراکتر است؛ نسخه‌های قبلی بیست‌ویک استفاده می‌کردند و فقط چون پایتون <code>base64</code> کاراکترهای غیر الفبایی را نادیده می‌گیرد کار می‌کرد.</li>
<li><bdi dir="ltr">PDF:</bdi> <code>img2pdf</code> فایل‌های PNG را بدون رمزگشایی داخل PDF می‌گذارد، پس حافظه برای کتاب‌های صدها صفحه‌ای ثابت می‌ماند؛ Pillow گزینه جایگزین است.</li>
</ul>

</details>

<h2 dir="rtl" align="right">پیش‌نیازها و محدودیت‌ها</h2>

<ul dir="rtl" align="right">
<li>ویندوز <bdi dir="ltr">x64</bdi>. فایل اجرایی خودِ <bdi dir="ltr">geckodriver</bdi><sup id="fnref-geckodriver"><a href="#fn-geckodriver">۴</a></sup> را در خود دارد (نسخه ۰٫۳۷٫۱ پین‌شده در پوشه <code>vendor/</code> مخزن) و artifact ساخته‌شده در CI پوشه Firefox قابل‌حمل را هم کنارش می‌گذارد، پس بسته حتی روی ماشینی بدون Firefox اجرا می‌شود. exe تنها روی ماشینی بدون Firefox به‌جای خطای خام Selenium دستورالعمل روشنی می‌دهد: Firefox را نصب کنید، یا یک نسخه قابل‌حمل را در پوشه‌ای به نام <code>firefox</code> کنار فایل اجرایی بگذارید.</li>
<li>گرفتن صفحات به مارک‌آپ فعلی <bdi dir="ltr">taaghche.com</bdi> (<code>#canvas0</code>، <code>#totalPages</code>، <code>#___nextPageMobile</code>) وابسته است. تغییر طراحی سایت می‌تواند آن را بشکند؛ خطاها صریح اعلام می‌شوند و بی‌صدا شکست نمی‌خورند.</li>
<li>فاصله‌های بین صفحه‌ها عمدی‌اند. کتاب طولانی طبق طراحی وقت‌گیر است؛ برای سرعت، آن‌ها را حذف نکنید.</li>
<li>فقط کانواس مطالعه گرفته می‌شود؛ جلد، منوها و لایه‌های رویی بخشی از خروجی نیستند.</li>
</ul>

<h2 dir="rtl" align="right">ساختار پروژه</h2>

```text
main.py                      entry point: logging, crash handler, Qt bootstrap
taghche_extractor/
  gui.py                     settings form + QThread capture worker
  scraper.py                 Selenium engine: waits, retries, resume, cancel
  imaging.py                 margin crop/pad, page number, grayscale
  pdf_builder.py             img2pdf assembly with Pillow fallback
tests/test_smoke.py          offline smoke tests (imaging + PDF)
TaghcheExtractor.spec        portable PyInstaller build definition
requirements.txt             pinned dependencies
```

<h2 dir="rtl" align="right" id="توسعه-و-بیلد">توسعه و بیلد</h2>

<p dir="rtl" align="right">تست‌های آفلاین را اجرا کنید (بدون مرورگر):</p>

```bat
python tests\test_smoke.py
```

<p dir="rtl" align="right">فایل اجرایی ویندوز را با PyInstaller<sup id="fnref-pyinstaller"><a href="#fn-pyinstaller">۵</a></sup> بسازید:</p>

```bat
pyinstaller TaghcheExtractor.spec --noconfirm
```

<p dir="rtl" align="right">فایل spec درایور را از کش Selenium کاربر فعلی پیدا می‌کند، پس بیلد روی هر ماشینی کار می‌کند. GitHub Actions همین exe را با هر push می‌سازد و به‌صورت artifact آپلود می‌کند (به نشان بیلد بالا نگاه کنید).</p>

<h2 dir="rtl" align="right">لایسنس</h2>

<p dir="rtl" align="right">انتشار تحت <a href="LICENSE">لایسنس MIT</a>.</p>

<h2 dir="rtl" align="right">نویسنده</h2>

<p dir="rtl" align="right"><a href="https://zil.ink/thedatascientist">سید علی صادقی عقیلی</a></p>

---

<p id="fn-selenium" dir="rtl" align="right"><strong>۱.</strong> <bdi dir="ltr">Selenium (WebDriver)</bdi> — ابزاری برای کنترل یک مرورگر واقعی با کد؛ این برنامه با آن Firefox را باز می‌کند، صفحات کتاب را می‌خواند و بین‌آن‌ها جابه‌جا می‌شود. <a href="#fnref-selenium" aria-label="بازگشت به متن">↩</a></p>

<p id="fn-resume" dir="rtl" align="right"><strong>۲.</strong> <bdi dir="ltr">ازسرگیری (Resume)</bdi> — ادامه دادن یک اجرای نصفه‌مانده: صفحه‌هایی که تصویرشان از قبل روی دیسک هست رد می‌شوند، پس با زدن دوبارهٔ «شروع دریافت» از همان‌جا ادامه پیدا می‌کند که اجرای قبلی متوقف شده بود. <a href="#fnref-resume" aria-label="بازگشت به متن">↩</a></p>

<p id="fn-qthread" dir="rtl" align="right"><strong>۳.</strong> <bdi dir="ltr">QThread</bdi> — کلاس رشته کاریِ Qt؛ گرفتن صفحات روی رشته‌ای جدا اجرا می‌شود تا پنجره به‌جای فریز شدن، واکنش‌گرا و قابل لغو بماند. <a href="#fnref-qthread" aria-label="بازگشت به متن">↩</a></p>

<p id="fn-geckodriver" dir="rtl" align="right"><strong>۴.</strong> <bdi dir="ltr">geckodriver</bdi> — برنامه مترجم کوچک بین Selenium و Firefox؛ می‌تواند همراه فایل اجرایی باندل شود یا در زمان اجرا به‌صورت خودکار پیدا/دانلود شود. <a href="#fnref-geckodriver" aria-label="بازگشت به متن">↩</a></p>

<p id="fn-pyinstaller" dir="rtl" align="right"><strong>۵.</strong> <bdi dir="ltr">PyInstaller</bdi> — ابزاری که برنامه پایتون، وابستگی‌هایش و درایور باندل‌شده را در یک <code>.exe</code> ویندوز تک‌فایل جمع می‌کند. <a href="#fnref-pyinstaller" aria-label="بازگشت به متن">↩</a></p>
