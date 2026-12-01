# مانیتورینگ مرکزی Docker Compose

نسخهٔ پکیج: **1.0.0** — آماده‌شده در **۲۰۲۶-۱۱-۲۹**

این پکیج، مانیتورینگ متریک و لاگ چند سرور Ubuntu را یکجا راه‌اندازی می‌کند. برای هر hostname یک داشبورد مستقل ساخته می‌شود و همهٔ پروژه‌های Compose همان Docker Engine را پوشش می‌دهد. هر بخش یک `compose.yaml` کامل دارد؛ نصب جدید به بستهٔ قبلی یا فایل overlay نیاز ندارد.

| بخش | سرویس‌ها | وظیفه |
| --- | --- | --- |
| `server`؛ یک سرور مرکزی | Prometheus، Grafana، Loki | ذخیرهٔ متریک و لاگ و نمایش داشبوردها |
| `agent`؛ روی هر میزبان Docker | Telegraf، Alloy | جمع‌آوری وضعیت و مصرف منابع کانتینرها و ارسال لاگ |

Prometheus متریک را از Agentها **می‌خواند**؛ Alloy لاگ را به Loki مرکزی **می‌فرستد**. تفکیک داده به ترتیب hostname، پروژهٔ Compose، سرویس و کانتینر است. cAdvisor، InfluxDB و Promtail در این پکیج استفاده نمی‌شوند.

## قابلیت‌ها و دامنه

- تعداد کل کانتینرهای موجود Compose، تعداد Running و شمارش وضعیت‌های Exited، Restarting، Paused، Created، Dead و Removing.
- جدول وضعیت کانتینرها، CPU و RAM و نمودار مجموع مصرف Replicaهای هر سرویس.
- نمایش stdout/stderr کانتینرها در همان داشبورد، انتخاب کانتینر، انتخاب stream و جست‌وجوی متن.
- داشبورد فهرست سرورها و داشبورد مستقل با URL ثابت برای هر hostname.
- اضافه یا حذف کردن سرور بدون restart سرویس‌های مرکزی؛ کشف خودکار پروژه‌ها و کانتینرهای جدید روی سرورهای ثبت‌شده.
- نگهداری پیش‌فرض متریک و لاگ به مدت ۱۵ روز، با volumeهای پایدار.

«تعداد کل» به معنی کانتینرهای واقعاً موجود در Docker است، نه تعداد سرویس‌های تعریف‌شده در فایل YAML. Running وضعیت اجرای کانتینر است و معادل سالم بودن برنامه یا Healthcheck نیست. این نسخه مصرف دیسک فایل‌سیستم میزبان، حجم فایل‌های هر کانتینر، لاگ داخل فایل‌های اختصاصی برنامه یا Alerting را پیاده‌سازی نمی‌کند.

## محتویات پکیج

| مسیر | کاربرد |
| --- | --- |
| `server/compose.yaml` | اجرای سه سرویس مرکزی |
| `server/init.py` | ساخت `.env` و رمز تصادفی Grafana برای نصب جدید |
| `server/hosts.py` و `server/hosts.json` | مدیریت hostname/IP سرورها |
| `server/prometheus/` | جمع‌آوری، recording ruleها و targetهای تولیدشده |
| `server/loki/config.yaml` | ذخیره‌سازی، پذیرش لاگ و retention در Loki |
| `server/grafana/` | provisioning دیتاسورس‌ها و داشبوردها |
| `server/templates/host-dashboard.json` | قالب اصلی همهٔ داشبوردهای میزبان |
| `agent/compose.yaml` و `agent/init.py` | اجرای Telegraf و Alloy و تنظیم هویت میزبان |
| `agent/telegraf/` و `agent/alloy/` | پیکربندی جمع‌آوری متریک و لاگ |
| `upgrade.py` | تبدیل نصب قبلی به پکیج یکپارچه در همان مسیر، با پشتیبان فایل‌ها |
| `tests/` و `VALIDATION.md` | آزمون‌ها، نتیجهٔ بررسی‌ها و حدود آن‌ها |

## پیش‌نیازها و شبکه

روی مرکز و همهٔ Agentها:

- Ubuntu، Docker Engine، Docker Compose v2 و Python **3.8 یا بالاتر**.
- ابزارهای `unzip` و `curl` برای دستورهای استخراج و بررسی ارتباط این راهنما.
- دسترسی کاربر اجراکننده به Docker و مجوز نوشتن در پوشهٔ نصب.
- دسترسی به imageها یا رجیستری داخلی‌ای که همان نسخه‌ها در آن موجود است.
- ساعت همگام با NTP/chrony؛ ساعت Agent و Loki در اعتبار timestampها مؤثر است.
- hostname یکتا برای هر Agent؛ نام پروژه‌های Compose نیز روی یک Docker Engine متمایز باشد. تکرار نام پروژه روی دو سرور ایرادی ندارد.
- فضای پایدار کافی روی مرکز؛ مصرف دیسک تابع حجم لاگ، تعداد کانتینرها و نرخ نمونه‌برداری است و صرفاً با تعیین ۱۵ روز محدودیت حجمی ایجاد نمی‌شود.

| مبدأ | مقصد | پورت TCP | کاربرد |
| --- | --- | --- | --- |
| سرور مرکزی | IP داخلی هر Agent | `9273` | خواندن متریک Telegraf |
| هر Agent | IP داخلی مرکز | `3100` | ارسال لاگ به Loki |
| مرورگر مدیریت | IP داخلی مرکز | `3000` | Grafana |

Prometheus روی شبکهٔ میزبان منتشر نمی‌شود و Grafana از شبکهٔ داخلی Compose به آن وصل است. Docker socket فقط به جمع‌کننده‌های همان میزبان mount می‌شود. پورت وب Alloy نیز روی شبکهٔ میزبان منتشر نمی‌شود.

این پیکربندی برای شبکهٔ داخلی مورداعتماد و HTTP است. API مستقل Loki احراز هویت ندارد؛ دسترسی پورت 3100 را به مبدأهای مجاز محدود کنید. رمز Grafana از API مستقل Loki محافظت نمی‌کند. محدودیت فایروال را با درنظرگرفتن مسیر پورت‌های منتشرشدهٔ Docker اعمال کنید؛ صرف فعال بودن UFW را ملاک بسته بودن پورت قرار ندهید. پکیج هیچ قانون فایروالی را خودکار تغییر نمی‌دهد.

در مثال‌ها، مرکز `172.24.11.48`، Agent نمونه `172.24.11.21` و hostname نمونه `dev` است. IP Agent و hostname را با مقدار واقعی هر سرور جایگزین کنید.

## ۱. نصب جدید Server

روی سرور مرکزی:

```bash
unzip docker-monitoring-stack.zip
cd docker-monitoring-stack/server

python3 init.py --bind-ip 172.24.11.48
docker compose config --quiet
docker compose up -d
docker compose ps
```

`init.py` فایل `.env` را با مجوز `0600` می‌سازد. رمز تصادفی Grafana در مقدار `GRAFANA_ADMIN_PASSWORD` همان فایل است. اگر `.env` قبلاً وجود داشته باشد، آن را تغییر نمی‌دهد. برای نصب فعلی از بخش «ارتقا» استفاده کنید.

- Grafana: `http://172.24.11.48:3000`
- فهرست سرورها: `http://172.24.11.48:3000/d/docker-servers`
- نام کاربری اولیه: `admin`
- رمز اولیه: مقدار `GRAFANA_ADMIN_PASSWORD` در `server/.env`

Datasourceهای `Prometheus` و `Loki` و داشبورد فهرست سرورها خودکار provision می‌شوند. پیش از ثبت اولین Agent، فهرست سرورها خالی است. مقدار رمز محیطی Grafana برای مقداردهی اولیهٔ دیتابیس است؛ تغییر آن پس از ایجاد دیتابیس، روش تغییر رمز کاربر موجود نیست.

Loki ممکن است برای آماده شدن چند ده ثانیه زمان بخواهد:

```bash
curl --fail http://172.24.11.48:3100/ready
```

پاسخ آماده بودن `ready` است. دریافت همین پاسخ از یک Agent، مسیر شبکهٔ Agent به Loki را نیز بررسی می‌کند؛ به‌تنهایی اثبات دریافت لاگ نیست.

## ۲. نصب Agent روی هر سرور برنامه

بسته را روی همان میزبان Docker استخراج کنید. فقط پوشهٔ `agent` برای اجرای Agent لازم است:

```bash
unzip docker-monitoring-stack.zip
cd docker-monitoring-stack/agent

python3 init.py --central-ip 172.24.11.48 --bind-ip 172.24.11.21
docker compose config --quiet
docker compose up -d
docker compose ps
```

اسکریپت hostname واقعی Ubuntu، مسیر socket و GID آن را می‌خواند. متغیر `MONITOR_HOST` هویت مشترک متریک و لاگ است؛ hostname کانتینر Alloy یا Telegraf برای تفکیک سرورها استفاده نمی‌شود. URL پیش‌فرض ارسال لاگ به‌صورت خودکار ساخته می‌شود:

```text
http://172.24.11.48:3100/loki/api/v1/push
```

اگر آدرس یا پورت Loki متفاوت است، هنگام نصب جدید صریحاً تعیین کنید:

```bash
python3 init.py --central-ip 172.24.11.48 --bind-ip 172.24.11.21 \
  --loki-url http://172.24.11.48:3101
```

برای socket غیرپیش‌فرض از `--docker-socket /actual/path/docker.sock` استفاده کنید. Rootless Docker و user namespace remapping در آزمون این پکیج اجرا نشده‌اند و ممکن است به تنظیم مجوزهای متناسب با همان daemon نیاز داشته باشند.

برای همهٔ پروژه‌های Compose یک Docker Engine، یک Agent کافی است و Compose سرویس‌های برنامه نیاز به تغییر ندارد. اگر روی یک ماشین چند daemon مستقل دارید، هرکدام به socket، instance و هویت متمایز نیاز دارد.

Telegraf با گروه socket اجرا می‌شود. Alloy با `473:473` اجرا می‌شود و GID مربوط به Docker را با `group_add` می‌گیرد؛ این تنظیم هم مجوز نوشتن volume خودش و هم دسترسی socket را فراهم می‌کند. mount با `read_only`، API خود Docker را فقط‌خواندنی نمی‌کند؛ هر دو سرویس باید مورداعتماد باشند.

## ۳. ثبت Agent و ساخت داشبورد مستقل

`init.py` فرمان ثبت را با hostname واقعی چاپ می‌کند. همان نام باید در مرکز ثبت شود. روی سرور مرکزی از پوشهٔ `server`:

```bash
python3 hosts.py add dev 172.24.11.21
python3 hosts.py list
```

این فرمان فهرست میزبان‌ها، targetهای Prometheus و داشبورد اختصاصی همان hostname را به‌روز می‌کند. نیازی به restart نیست. پس از حدود ۳۰ تا ۶۰ ثانیه، از صفحهٔ **Docker | Servers** یا پوشهٔ **Docker Servers** وارد داشبورد **Docker / dev** شوید.

برای نصب روی خود میزبان مرکزی هم یک Agent جداگانه لازم است. در آن حالت IP مبدأیی که Telegraf از Prometheus می‌بیند ممکن است IP شبکهٔ bridge باشد؛ `CENTRAL_CIDR` را با IP واقعی اتصال هماهنگ کنید.

## ۴. استفاده از داشبورد و لاگ

هر داشبورد شامل ۱۳ پنل متریک و یک پنل **Container logs** است. hostname در همهٔ کوئری‌های آن ثابت است. این جداسازی برای نمایش است و محدودیت امنیتی دسترسی کاربران Grafana به داده‌های سرورهای دیگر ایجاد نمی‌کند.

| فیلتر | اثر |
| --- | --- |
| Compose project | انتخاب یک یا چند پروژه؛ متریک و لاگ |
| Service | انتخاب یک یا چند سرویس در پروژه‌های انتخابی؛ متریک و لاگ |
| Log container | انتخاب کانتینرها؛ فقط پنل لاگ |
| Log stream | `stdout`، `stderr` یا `All`؛ فقط پنل لاگ |
| Search logs (literal) | جست‌وجوی متن حساس به بزرگی/کوچکی حروف؛ خالی یعنی بدون فیلتر متن |
| بازهٔ زمانی Grafana | تاریخچهٔ مورد جست‌وجو و نمایش |

برای بررسی اولیه، همهٔ فیلترها را `All`، جست‌وجو را خالی و بازه را `Last 1 hour` بگذارید. سپس یک کانتینر را انتخاب کنید. انتخاب `auth` و `file` شامل لاگ Redis نمی‌شود. سرویس ساکت ممکن است در بازهٔ کوتاه لاگی نداشته باشد.

در Grafana Explore، datasource **Loki** را انتخاب و با نمونهٔ زیر بررسی کنید:

```logql
{docker_host="dev"}
```

برای یک سرویس مشخص:

```logql
{docker_host="dev", project="dev-infrastructure", service="redis"}
```

پنل حداکثر ۱۰۰۰ خط جدیدتر مطابق فیلتر را در هر پرس‌وجو نشان می‌دهد؛ برای مرور دقیق‌تر، بازه را محدود کنید یا از Explore استفاده کنید. برای جست‌وجوی بک‌اسلش، دو بک‌اسلش وارد کنید؛ مثلاً برای یافتن `C:\tmp\logs`، مقدار `C:\\tmp\\logs` را بنویسید. جست‌وجو regex نیست؛ کوتیشن‌ها به‌صورت خودکار با formatter نوع `doublequote` مدیریت می‌شوند.

فهرست کانتینرهای لاگ از Loki و بازهٔ زمانی انتخابی می‌آید؛ کانتینر بدون لاگ ممکن است در آن فهرست نباشد. لاگ ارسال‌شده بعد از توقف یا حذف کانتینر، تا پایان نگهداری باقی می‌ماند. اگر پروژه یا سرویس حذف‌شده دیگر در فهرست متریک‌ها نیست، آن دو فیلتر را `All` بگذارید و کانتینر را از فیلتر لاگ انتخاب کنید.

CPU با تعریف ۱۰۰٪ برابر یک هسته است و می‌تواند از ۱۰۰٪ بیشتر شود. RAM برحسب بایت و با واحدهای مناسب Grafana نمایش داده می‌شود؛ Telegraf cache غیرفعال فایل‌ها را از مصرف Linux کم می‌کند. هر Replica در شمارش جداست و نمودار سرویس مجموع Replicaها را نشان می‌دهد. کانتینر متوقف‌شده در جدول می‌ماند، اما مصرف جاری ناموجود با `—` نمایش داده می‌شود.

## مدیریت سرورها و پروژه‌ها

روی مرکز از پوشهٔ `server`:

```bash
# فهرست hostnameها، endpointها و URL داشبوردها
python3 hosts.py list

# پس از نصب Agent روی سرور جدید
python3 hosts.py add app-02 172.24.11.22

# تغییر IP با حفظ URL داشبورد و هویت تاریخی
python3 hosts.py update app-02 172.24.11.32

# حذف target و داشبورد فعال
python3 hosts.py remove app-02
```

پروژه یا کانتینر جدید روی سرور ثبت‌شده به ثبت جداگانه نیاز ندارد. کشف کانتینرهای لاگ هر ۵ ثانیه و جمع‌آوری متریک هر ۱۵ ثانیه انجام می‌شود. حذف/بازسازی کانتینر و منقضی‌شدن نمونه‌های قبلی ممکن است حدود ۷۵ ثانیه در داشبورد تأخیر داشته باشد.

حذف hostname از مرکز، Agent دوردست را متوقف نمی‌کند و تاریخچه را فوراً پاک نمی‌کند. برای توقف پایش همان میزبان، در پوشهٔ Agent آن سرور `docker compose stop` را اجرا کنید؛ سرویس‌های برنامه در Composeهای دیگر باقی می‌مانند.

اگر پورت متریک متفاوت است، `AGENT_PORT` را در `.env` Agent عوض و Agent را با `docker compose up -d` بازسازی کنید؛ سپس در مرکز:

```bash
python3 hosts.py update app-02 172.24.11.32 --port 9274
```

hostname هنگام init ثبت می‌شود و تغییر hostname سیستم‌عامل آن را خودکار تغییر نمی‌دهد. برای تغییر هویت، `MONITOR_HOST` را در `.env` Agent اصلاح، دو سرویس Agent را بازسازی، نام قبلی را در مرکز حذف و نام جدید را ثبت کنید. hostname جدید یک هویت تاریخی جدید است.

## ارتقای نصب فعلیِ تأییدشده

این بخش برای بسته‌های قبلی همین پروژه (`central`/`agent`، با یا بدون `compose.logs.yaml`) است. پکیج جدید را **در پوشه‌ای جدا** استخراج کنید؛ ZIP را مستقیم روی نصب فعال باز نکنید. روی نصب قدیمی دوباره `init.py` اجرا نکنید.

اسکریپت ارتقا سرویس Docker را اجرا یا متوقف نمی‌کند. فایل‌ها را آماده می‌کند، `.env` و موجودی را حفظ می‌کند، قالب داشبورد را به‌روز می‌کند و قبل از تغییر فایل موجود، نسخهٔ پشتیبان در `.monitoring-backups/<timestamp>/` می‌گیرد. این پشتیبان مربوط به فایل‌های پیکربندی است، نه داده‌های داخل volumeها.

روی **سرور مرکزی**، از ریشهٔ پکیج جدید؛ مسیر `/root/central` را با مسیر نصب فعلی جایگزین کنید:

```bash
python3 upgrade.py server /root/central --dry-run
python3 upgrade.py server /root/central

cd /root/central
docker compose config --quiet
docker compose up -d
docker compose restart grafana
```

`--dry-run` اختیاری است و فهرست تغییرات را نشان می‌دهد. restart کوتاه Grafana برای خواندن datasourceهای provision شده انجام می‌شود. hostnameها، رمز موجود، پنل‌های متریک قالب و UID داشبوردها حفظ می‌شوند. فایل‌های تولیدشدهٔ داشبورد از قالب دوباره ساخته می‌شوند.

روی **هر Agent**، از ریشهٔ پکیج جدید:

```bash
python3 upgrade.py agent /root/agent --dry-run
python3 upgrade.py agent /root/agent

cd /root/agent
docker compose config --quiet
docker compose up -d
```

URL موجود Loki حفظ می‌شود. اگر Agent قبلی فقط متریک داشت، URL پیش‌فرض از `CENTRAL_CIDR` تک-IP ساخته می‌شود؛ برای آدرس متفاوت یا CIDR چند-IP، صریح بدهید:

```bash
python3 upgrade.py agent /root/agent --loki-url http://172.24.11.48:3100
```

پس از ارتقا، `.env` فایل کامل `compose.yaml` را انتخاب می‌کند. `compose.logs.yaml` قدیمی در دیسک می‌ماند ولی دیگر بارگذاری نمی‌شود؛ آن را دوباره با `-f` اضافه نکنید. نام پروژه‌های Compose همچنان `docker-monitoring-central` و `docker-monitoring-agent` است و نام volumeها عوض نمی‌شود. اگر قبلاً `-p` یا `COMPOSE_PROJECT_NAME` سفارشی استفاده کرده‌اید، همان مقدار را در تمام اجراها حفظ کنید.

فایل‌های مدیریت‌شده‌ای که خارج از نسخه‌های شناخته‌شده شخصی‌سازی شده‌اند، بدون بررسی overwrite نمی‌شوند: اسکریپت نام فایل ناسازگار را اعلام می‌کند و پیش از تغییر پیکربندی متوقف می‌شود. در آن حالت تفاوت را با فایل متناظر `server` یا `agent` ادغام کنید؛ محدودیت‌های منابع، تنظیمات شبکه و تغییرات شخصی خود را نگه دارید. موجودی `hosts.json` و targetهای قبلی جایگزین نمی‌شوند. حجم‌های داده را حذف نکنید و از `docker compose down -v` برای ارتقا استفاده نکنید.

## تنظیمات و نگهداری

| فایل | موارد قابل تنظیم |
| --- | --- |
| `server/.env` | IP/پورت Grafana، IP/پورت Loki، retention لاگ |
| `server/compose.yaml` | retention متریک Prometheus؛ پیش‌فرض `15d` |
| `server/loki/config.yaml` | ذخیره‌سازی، سقف پذیرش سن و محدودیت‌های Loki |
| `agent/.env` | hostname، IP/پورت متریک، IP مجاز مرکز، socket و URL Loki |
| `agent/alloy/config.alloy` | انتخاب کانتینرها، فیلتر سن و ارسال لاگ |
| `server/templates/host-dashboard.json` | تغییرات مشترک همهٔ داشبوردهای میزبان |

تغییر `.env` را با `docker compose up -d` در همان پوشه اعمال کنید؛ `restart` به‌تنهایی environment کانتینر موجود را عوض نمی‌کند. متغیرهای exportشده در shell می‌توانند مقدار `.env` را override کنند.

پس از ویرایش قالب داشبورد، در مرکز:

```bash
python3 hosts.py render
```

۱۵ تا ۳۰ ثانیه بعد صفحهٔ Grafana را Reload کنید. فایل‌های `grafana/dashboards/hosts/` خروجی تولیدشده‌اند؛ ویرایش اصلی را در template نگه دارید. برای تغییر provisioning دیتاسورس‌ها، Grafana را restart کنید.

Loki با `LOKI_RETENTION_PERIOD=360h` تنظیم شده است. همین متغیر در این پکیج بیشترین سن قابل‌پذیرش ورودی را هم تعیین می‌کند؛ این دو مفهوم مستقل‌اند. فیلتر `age_guard` در Alloy، لاگ قدیمی‌تر از `360h` را پیش از ارسال کنار می‌گذارد. اگر مدت را تغییر می‌دهید، فیلتر Agentها را هم هماهنگ کنید. پاک‌سازی Loki دوره‌ای است و از جمله تأخیر حذف دو ساعته دارد؛ پر شدن دیسک باعث پاک‌سازی خودکار اضافی بر اساس حجم نمی‌شود.

### داده‌های پایدار و پشتیبان

| نام volume پیش‌فرض | داده |
| --- | --- |
| `docker-monitoring-central_prometheus-data` | تاریخچهٔ متریک و WAL |
| `docker-monitoring-central_grafana-data` | دیتابیس و تنظیمات Grafana |
| `docker-monitoring-central_loki-data` | لاگ، index، WAL و اطلاعات compactor |
| `docker-monitoring-agent_alloy-data` | موقعیت خواندن لاگ و وضعیت محلی Alloy |

از `.env`ها، `hosts.json`، template و تنظیمات شخصی و داده‌های volumeها پشتیبان بگیرید. برای دیتابیس‌ها و TSDB از روش سازگار با سرویس یا توقف کنترل‌شده هنگام کپی استفاده کنید. حذف volume باعث از دست رفتن همان داده می‌شود؛ پکیج ZIP شامل رمز، موجودی واقعی شما یا داده‌های runtime نیست.

## حدود جمع‌آوری و رفتار هنگام قطعی

- کانتینر باید labelهای `com.docker.compose.project` و `com.docker.compose.service` داشته باشد. کانتینرهای standalone بدون این labelها انتخاب نمی‌شوند.
- `monitoring.exclude: "true"` یک سرویس را از متریک و لاگ کنار می‌گذارد. `logs.exclude: "true"` فقط جمع‌آوری لاگ را متوقف می‌کند. سرویس‌های خود مانیتورینگ با label اول کنار گذاشته شده‌اند. این labelها دادهٔ قبلی را پاک نمی‌کنند.
- لاگ باید با `docker logs` قابل خواندن باشد و روی stdout/stderr نوشته شود. parsing اختصاصی JSON، ترکیب stack trace چندخطی، redaction و فایل‌خوانی برنامه در این نسخه تنظیم نشده است.
- کانتینر متوقف‌شده پیش از شروع Alloy یا job بسیار کوتاهی که بین دو کشف حذف شود ممکن است جمع‌آوری نشود. پس از کشف کانتینر، تاریخچهٔ باقی‌ماندهٔ Docker نیز خوانده می‌شود و فیلتر سن روی آن اعمال می‌شود.
- فیلتر سن هنگام پردازش اعمال می‌شود؛ اختلاف ساعت یا ماندن طولانی در صف می‌تواند ورودی نزدیک مرز پذیرش را همچنان نامعتبر کند. در آن شرایط فیلتر را کمی کوتاه‌تر از سقف مرکزی تنظیم کنید.
- موقعیت خواندن Alloy پایدار است، اما صف ارسال این پکیج حافظه‌ای است؛ حفظ positions تضمین تحویل بدون اتلاف یا دقیقاً یک‌بار نیست. خرابی، قطعی طولانی یا rotation می‌تواند داده را از دسترس خارج کند.
- خطاهای قابل‌تلاش‌مجدد ارسال، مانند 429، با backoff تکرار می‌شوند. خطاهای اعتبارسنجی 400 مانند timestamp نامعتبر، با retry اصلاح نمی‌شوند.
- در مدل Pull متریک، بازهٔ قطع مرکز یا شبکه بعداً کامل بازپخش نمی‌شود. قطع یک Agent، دادهٔ آن hostname را Unavailable می‌کند و بقیهٔ سرورها ادامه می‌دهند.
- Loki این پکیج تک‌سروره و مبتنی بر دیسک محلی است؛ HA، object storage و ارسال هشدار تنظیم نشده‌اند. ظرفیت را با حجم واقعی لاگ چند روز اندازه بگیرید.

## عیب‌یابی

اول وضعیت و لاگ همان بخش را بررسی کنید.

روی مرکز:

```bash
docker compose ps
python3 hosts.py list
docker compose logs --since=10m --tail=100 prometheus grafana loki
curl --fail http://172.24.11.21:9273/metrics
```

روی Agent:

```bash
docker compose ps
docker compose logs --since=10m --tail=100 telegraf alloy
curl --fail http://172.24.11.48:3100/ready
docker logs --since=1h --tail=20 YOUR_APPLICATION_CONTAINER
```

| نشانه | بررسی و اقدام |
| --- | --- |
| متریک HTTP 403 | `CENTRAL_CIDR` باید IP مبدأ واقعی Prometheus باشد؛ NAT یا bridge می‌تواند آن را تغییر دهد. |
| Connection refused / timeout | IP، bind، پورت منتشرشده، فایروال و مسیر شبکه را بررسی کنید. |
| Alloy: `mkdir /var/lib/alloy/remotecfg: permission denied` | `user: "473:473"`، گروه مکمل Docker و مالکیت volume را بررسی کنید. ترکیب قدیمی root با حذف همهٔ capabilityها اصلاح شده است. |
| دسترسی Docker socket رد می‌شود | مسیر `DOCKER_SOCKET`، GID واقعی و تنظیمات دسترسی daemon را بررسی کنید. |
| Loki: `timestamp too old` | ساعت‌ها، فیلتر `age_guard` و سقف پذیرش Loki را مقایسه کنید؛ timestamp را به زمان جاری بازنویسی نکنید. |
| Loki: `ingestion rate limit exceeded` | ورود تاریخچهٔ اولیه یا مجموع نرخ Agentها را بررسی کنید. اگر ادامه‌دار است، ظرفیت مرکز و `ingestion_rate_mb` / `ingestion_burst_size_mb` را متناسب با بار تنظیم کنید. |
| Grafana: `unexpected $end, expecting STRING or ip` | انتهای کوئری باید `\|= ${log_search:doublequote}` باشد؛ قالب قدیمی `:json` برای متن خالی اصلاح شده است. |
| پنل علامت هشدار صورتی دارد | روی همان علامت، نه آیکون `i`، کلیک کنید؛ متن خطا و Inspect → Query را بررسی کنید. |
| بدون خطا ولی No data | بازه را بزرگ‌تر، فیلترها را All و جست‌وجو را خالی کنید؛ با `{docker_host="dev"}` در Explore وجود داده را بررسی کنید. |
| یک سرویس دیده نمی‌شود | labelهای Compose، `monitoring.exclude` / `logs.exclude`، hostname یکسان در Agent و مرکز و خروجی واقعی برنامه را بررسی کنید. |

اعتبارسنجی فایل Alloy با همان image و mountها:

```bash
docker compose run --rm --no-deps alloy validate /etc/alloy/config.alloy
```

بررسی مجوزها روی Agent:

```bash
docker compose run --rm --no-deps --entrypoint /bin/sh alloy -c 'id; stat -c "%u:%g %a %n" /var/lib/alloy /var/run/docker.sock'
```

## نسخه‌ها و آزمون‌ها

| جزء | image ثابت |
| --- | --- |
| Prometheus | `prom/prometheus:v3.13.5` |
| Grafana | `grafana/grafana:13.3.2` |
| Telegraf | `telegraf:1.40.3` |
| Loki | `grafana/loki:3.7.10` |
| Alloy | `grafana/alloy:v1.22.0` |

نسخه‌ها برای حفظ ترکیب تأییدشده ارتقا داده نشده‌اند. مسیر متریک و لاگ و داشبورد پس از اصلاحات در نصب شما تأیید شده است. جزئیات آزمون نسخهٔ یکپارچه و محدودیت محیط اجرای آزمون در `VALIDATION.md` آمده است.

از ریشهٔ پکیج:

```bash
python3 -m unittest discover -s tests -v
```

## منابع رسمی

- https://prometheus.io/docs/guides/file-sd/
- https://prometheus.io/docs/prometheus/latest/storage/
- https://docs.influxdata.com/telegraf/v1/input-plugins/docker/
- https://docs.influxdata.com/telegraf/v1/output-plugins/prometheus_client/
- https://grafana.com/docs/grafana/latest/administration/provisioning/
- https://grafana.com/docs/alloy/latest/reference/components/loki/loki.source.docker/
- https://grafana.com/docs/alloy/latest/reference/components/loki/loki.process/
- https://grafana.com/docs/loki/latest/operations/storage/retention/
