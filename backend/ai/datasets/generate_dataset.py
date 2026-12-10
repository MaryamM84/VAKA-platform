"""Deterministic synthetic VAKA M8 fixtures; uses the two catalog snapshots.
Run from any directory with Python 3.12+; no network or third-party packages.
"""
import csv
import hashlib
import json
import math
import random
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
SEED = 406
RNG = random.Random(SEED)
TZ = timezone(timedelta(hours=3, minutes=30))
AS_OF = datetime(2026, 12, 14, 7, tzinfo=TZ)

def read(name):
    return json.loads((HERE / name).read_text(encoding='utf-8-sig'))

def write(name, data):
    (HERE / name).write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

# Three independently authored task scenarios per leaf. Order is deliberately fixed
# by category name below, not by UUID or incoming API ordering.
SCENARIOS = {
'آموزش استفاده از نرم‌افزار': ['آموزش ساخت جدول در Excel','آموزش تنظیم حاشیه صفحه در Word','آموزش ساخت اسلاید در PowerPoint'],
'آموزش و رفع اشکال': ['توضیح مفهوم مشتق با مثال تمرینی','تمرین مکالمه زبان انگلیسی','رفع اشکال مفاهیم پایه پایتون'],
'اسکن و مرتب‌سازی منابع درسی': ['اسکن صفحات جزوه شخصی','مرتب‌سازی فایل‌های PDF درسی','دسته‌بندی اسکن‌های کتاب مجاز'],
'تایپ جزوه': ['تایپ جزوه دست‌نویس تاریخ','تایپ متن یادداشت کلاس','انتقال یادداشت‌های فارسی به Word'],
'جست‌وجوی منابع آموزشی': ['پیدا کردن منابع آزاد یادگیری آمار','فهرست منابع معتبر آموزش زبان','گردآوری لینک آموزش برنامه‌نویسی'],
'صفحه‌آرایی گزارش و ارائه': ['تنظیم ظاهر گزارش آماده','قالب‌بندی فهرست و شماره صفحات','مرتب‌سازی اسلایدهای از قبل نوشته‌شده'],
'ایستادن در صف': ['انتظار در صف خرید بلیت مجاز','ایستادن در صف دریافت فرم عمومی','انتظار نوبت تحویل کالای عادی'],
'پیگیری امور عمومی': ['پرس‌وجو درباره ساعت فعالیت مرکز عمومی','پیگیری وضعیت درخواست عمومی غیرحساس','استعلام حضوری مدارک عمومی لازم'],
'چاپ و کپی مدارک غیرحساس': ['چاپ برگه اطلاع‌رسانی','کپی جزوه با اجازه صاحب آن','چاپ چند فرم عمومی'],
'دریافت فرم‌ها و بروشورها': ['گرفتن بروشور نمایشگاه','دریافت فرم عمومی ثبت‌نام','جمع‌آوری نقشه و راهنمای مرکز فرهنگی'],
'دریافت نوبت حضوری': ['گرفتن نوبت مجاز مرکز فرهنگی','هماهنگی نوبت مراجعه به کتابخانه','گرفتن نوبت خدمات عمومی بدون داده حساس'],
'بسته‌بندی وسایل': ['بسته‌بندی ظروف سبک و شکستنی','قرار دادن کتاب‌ها در کارتن','برچسب‌گذاری جعبه وسایل شخصی'],
'جابه‌جایی وسایل کوچک': ['انتقال چند کارتن سبک بین اتاق‌ها','جابه‌جایی صندلی سبک','انتقال جعبه لوازم تحریر'],
'حمل کتاب و اقلام سبک': ['حمل چند کتاب به کتابخانه','انتقال بسته نوشت‌افزار','حمل چند دفتر و پوشه سبک'],
'کمک در جابه‌جایی سبک': ['کمک به انتقال چند جعبه سبک','جابه‌جایی وسایل کوچک غرفه','کمک به مرتب کردن کارتن‌های سبک در اتاق'],
'تایپ و ویرایش متن': ['غلط‌گیری متن معرفی محصول','تایپ نامه غیرحساس','ویرایش نگارشی متن وبلاگ'],
'طراحی پاورپوینت': ['طراحی ظاهر اسلایدهای کارگاه','ساخت قالب بصری ارائه با متن آماده','بازطراحی اسلاید معرفی کسب‌وکار'],
'ورود اطلاعات': ['انتقال فهرست کالا به Excel','ثبت داده غیرحساس در Google Sheets','تایپ فهرست عمومی اقلام'],
'ویرایش تصاویر': ['تغییر اندازه تصاویر محصول','برش عکس مجاز برای بروشور','تنظیم ساده رنگ عکس در Photoshop'],
'خرید پوشاک و لوازم شخصی': ['تهیه جوراب طبق فهرست','خرید شال با رنگ مشخص','تهیه لوازم شخصی معمولی'],
'خرید روزانه و سوپرمارکتی': ['خرید چند قلم خوراکی بسته‌بندی','تهیه شوینده و اقلام منزل','خرید میوه و نان طبق فهرست'],
'خرید گل و هدیه': ['تهیه دسته گل تولد','انتخاب هدیه کوچک طبق بودجه','خرید گلدان هدیه برای دوست'],
'خرید لوازم‌التحریر و کتاب': ['خرید دفتر و خودکار','تهیه کتاب از کتاب‌فروشی','خرید مقوا و وسایل کاردستی'],
'خرید ملزومات مراسم': ['خرید بادکنک و روبان','تهیه ظروف پذیرایی بسته‌بندی','خرید شمع و اقلام تزئینی ساده'],
'ارسال بسته غیرحساس': ['رساندن جعبه کتاب به مقصد','ارسال بسته پوشاک معمولی','تحویل کارتن کوچک غیرحساس'],
'تحویل هدیه': ['رساندن کادوی تولد به گیرنده','تحویل دسته گل آماده','رساندن بسته هدیه به دفتر'],
'دریافت سفارش از فروشگاه': ['گرفتن سفارش آماده کتاب','دریافت بسته آماده فروشگاه پوشاک','گرفتن کالای آماده و تحویل آن'],
'دریافت مرسوله': ['دریافت بسته پستی با اجازه مالک','تحویل گرفتن مرسوله غیرحساس','گرفتن بسته خرید اینترنتی مجاز'],
'دریافت و بازگرداندن امانت': ['بازگرداندن کتاب امانی','تحویل گرفتن بازی رومیزی امانی','بازگرداندن وسایل سبک امانی'],
'بسته‌بندی سفارش‌ها': ['بسته‌بندی سفارش‌های لوازم تزئینی','بسته‌بندی محصولات شکستنی سبک','آماده‌کردن جعبه سفارش کتاب'],
'پخش تراکت و تبلیغات محلی': ['توزیع بروشور مجاز در محل رویداد','قرار دادن تراکت با اجازه فروشگاه','توزیع اطلاعیه عمومی در محل مجاز'],
'ثبت اطلاعات محصولات': ['ثبت مشخصات محصولات در کاتالوگ','ورود قیمت‌های ارائه‌شده در Excel','تکمیل فهرست رنگ و اندازه محصولات'],
'چیدمان محصولات': ['چیدن محصولات سبک روی قفسه','مرتب کردن قفسه نوشت‌افزار','چیدمان کالاهای کوچک برای ویترین'],
'شمارش و مرتب‌سازی موجودی': ['شمارش دفترها و خودکارها','ثبت تعداد کارتن‌های سبک انبار','مرتب‌سازی موجودی اقلام تزئینی'],
'عکاسی ساده از محصولات': ['عکس گرفتن از زیورآلات مجاز','عکاسی ساده از کتاب‌های فروشگاه','عکس محصول با نور طبیعی'],
'آماده‌سازی هدایا': ['کادو کردن چند هدیه تولد','بستن روبان روی جعبه هدیه','آماده‌سازی بسته یادبود مهمانان'],
'بسته‌بندی اقلام پذیرایی': ['مرتب کردن بسته‌های پذیرایی آماده','قرار دادن اقلام بسته‌بندی در سبد','آماده‌سازی بسته خوراکی پلمب‌شده'],
'تزئین ساده محیط': ['بادکنک‌آرایی روی میز','گل‌آرایی ساده میز جشن','چیدن دکور سبک روی سطح زمین'],
'چیدمان میز و صندلی': ['چیدن صندلی‌های سبک جلسه','مرتب کردن میزهای سبک کارگاه','چیدمان میز پذیرایی کوچک'],
'کمک در آماده‌سازی مراسم': ['آماده‌کردن میز ثبت‌نام جشن','مرتب‌سازی اقلام یک دورهمی','چیدن گل و وسایل سبک مراسم'],
'آبیاری گیاهان': ['آب دادن به گلدان‌های آپارتمان','آبیاری گلدان‌های دفتر','آبیاری گیاهان طبق برنامه مالک'],
'رسیدگی سبک به گلدان‌ها': ['پاک کردن برگ‌های گلدان','مرتب کردن گلدان‌های کوچک','تمیز کردن زیرگلدانی‌ها'],
'غذا دادن به حیوان خانگی': ['دادن آب و غذای گربه طبق دستور','آماده کردن ظرف غذای سگ آرام','تغذیه حیوان خانگی طبق برنامه مالک'],
'گرداندن حیوان خانگی': ['قدم زدن با سگ آرام و قابل کنترل','گرداندن سگ کوچک با قلاده مالک','پیاده‌روی کوتاه حیوان با هماهنگی مالک'],
'مرتب کردن باغچه': ['جمع کردن برگ‌های خشک باغچه','مرتب کردن گلدان‌های حیاط','جمع‌آوری شاخه‌های کوچک بدون ابزار خطرناک'],
'شست‌وشو و مرتب‌سازی ظروف': ['شستن چند ظرف پس از دورهمی','مرتب کردن ظروف کابینت','شست‌وشوی ظروف سبک آشپزخانه'],
'شست‌وشوی خودرو در محل': ['شست‌وشوی سطح بیرونی خودرو در محل','پاک کردن شیشه و بدنه خودرو','تمیزکاری سطحی خودرو بدون رانندگی'],
'مرتب‌سازی کمد و وسایل': ['دسته‌بندی لباس‌های کمد','مرتب کردن جعبه وسایل شخصی','نظم‌دهی قفسه وسایل سبک'],
'مرتب‌سازی منزل': ['مرتب کردن کتاب‌ها و وسایل اتاق','نظم دادن به فضای نشیمن','جمع‌آوری وسایل سبک با حضور مالک'],
'نظافت سبک محیط کار': ['پاک کردن میزهای دفتر','تمیزکاری سطحی قفسه‌های دفتر','نظافت سبک فضای کار مشترک'],
'سایر خرده‌کارها': ['مرتب کردن مجموعه تمبر شخصی','چسباندن برچسب روی کارت‌های یادبود','شمردن مهره‌های بازی رومیزی','آماده کردن پاکت‌های دعوت ساده','دسته‌بندی کارت‌های بازی','مرتب کردن مجموعه کارت‌پستال'],
}
# Persona groups: explicitly authored acceptance areas, not generated from a ranking
# formula. The first field is the primary catalog root, the second is adjacent work
# which a persona is willing to do even when outside registered preferences.
ADJACENT = {
'آموزشی و دانشجویی': ['تایپ و ویرایش متن','طراحی پاورپوینت','خرید لوازم‌التحریر و کتاب'],
'امور اداری و روزمره': ['دریافت مرسوله','ارسال بسته غیرحساس','دریافت و بازگرداندن امانت'],
'حمل و جابه‌جایی سبک': ['بسته‌بندی سفارش‌ها','چیدمان میز و صندلی','مرتب‌سازی کمد و وسایل'],
'خدمات دیجیتال سبک': ['صفحه‌آرایی گزارش و ارائه','تایپ جزوه','ثبت اطلاعات محصولات','عکاسی ساده از محصولات'],
'خرید و تهیه اقلام': ['تحویل هدیه','دریافت سفارش از فروشگاه','آماده‌سازی هدایا'],
'دریافت و تحویل بسته': ['خرید روزانه و سوپرمارکتی','خرید گل و هدیه','حمل کتاب و اقلام سبک'],
'سایر خرده‌کارها': ['مرتب‌سازی کمد و وسایل','آماده‌سازی هدایا','اسکن و مرتب‌سازی منابع درسی'],
'کمک به کسب‌وکارها': ['ورود اطلاعات','بسته‌بندی وسایل','نظافت سبک محیط کار'],
'مراسم و مناسبت‌ها': ['خرید ملزومات مراسم','تحویل هدیه','شست‌وشو و مرتب‌سازی ظروف'],
'مراقبت از حیوانات و گیاهان': ['خرید روزانه و سوپرمارکتی','خرید گل و هدیه','مرتب‌سازی منزل'],
'نظافت و مرتب‌سازی': ['بسته‌بندی وسایل','چیدمان محصولات','مرتب کردن باغچه'],
}
# Optional skills for the specific authored scenario, where the actual catalog has one.
SCENARIO_SKILLS = {
'آموزش استفاده از نرم‌افزار': ['Microsoft Excel','Microsoft Word','Microsoft PowerPoint'],
'آموزش و رفع اشکال': ['تدریس ریاضی','تدریس زبان انگلیسی','تدریس برنامه‌نویسی'],
'اسکن و مرتب‌سازی منابع درسی': ['ویرایش و پردازش PDF']*3,
'تایپ جزوه': ['تایپ ده‌انگشتی','تایپ ده‌انگشتی','Microsoft Word'],
'جست‌وجوی منابع آموزشی': ['جست‌وجوی منابع علمی و پژوهشی']*3,
'صفحه‌آرایی گزارش و ارائه': ['صفحه‌آرایی','Microsoft Word','Microsoft PowerPoint'],
'بسته‌بندی وسایل': ['بسته‌بندی اقلام شکستنی',None,None],
'تایپ و ویرایش متن': ['ویرایش متن','تایپ ده‌انگشتی','ویرایش متن'],
'طراحی پاورپوینت': ['Microsoft PowerPoint','طراحی گرافیک','Microsoft PowerPoint'],
'ورود اطلاعات': ['Microsoft Excel','Google Sheets','تایپ ده‌انگشتی'],
'ویرایش تصاویر': ['ویرایش تصویر','Canva','Adobe Photoshop'],
'بسته‌بندی سفارش‌ها': [None,'بسته‌بندی اقلام شکستنی',None],
'ثبت اطلاعات محصولات': ['مدیریت کاتالوگ محصول','Microsoft Excel','مدیریت کاتالوگ محصول'],
'چیدمان محصولات': ['چیدمان فروشگاهی']*3,
'شمارش و مرتب‌سازی موجودی': ['انبارداری','انبارداری','انبارداری'],
'عکاسی ساده از محصولات': ['عکاسی محصول','عکاسی محصول','نورپردازی عکاسی'],
'آماده‌سازی هدایا': ['کادوآرایی']*3,
'تزئین ساده محیط': ['بادکنک‌آرایی','گل‌آرایی','طراحی دکور مراسم'],
'کمک در آماده‌سازی مراسم': [None,None,'گل‌آرایی'],
'آبیاری گیاهان': ['نگهداری گیاهان آپارتمانی']*3,
'رسیدگی سبک به گلدان‌ها': ['نگهداری گیاهان آپارتمانی']*3,
'غذا دادن به حیوان خانگی': ['مراقبت از حیوانات خانگی']*3,
'گرداندن حیوان خانگی': ['شناخت رفتار سگ‌ها','مراقبت از حیوانات خانگی','مراقبت از حیوانات خانگی'],
'مرتب کردن باغچه': ['باغبانی']*3,
'شست‌وشوی خودرو در محل': ['شست‌وشو و نظافت خودرو']*3,
}
CITY = {'تهران': (35.72, 51.39), 'کرج': (35.84, 50.97), 'اصفهان': (32.65, 51.67)}
CITIES = list(CITY)


def point(city, spread=.055):
    lat, lon = CITY[city]
    return [round(lat+RNG.uniform(-spread, spread),6), round(lon+RNG.uniform(-spread,spread),6)]


def distance(a, b):
    p1,p2 = math.radians(a[0]),math.radians(b[0]); dp=p2-p1
    dl=math.radians(b[1]-a[1]); h=math.sin(dp/2)**2+math.cos(p1)*math.cos(p2)*math.sin(dl/2)**2
    return 6371*2*math.asin(math.sqrt(min(1,h)))


def clock(day,hour):
    return (AS_OF.replace(hour=hour,minute=0)+timedelta(days=day)).isoformat()


def eligibility(w,t):
    if t['status']!='OPEN' or t['deleted_at'] is not None: return 'not_open'
    if datetime.fromisoformat(t['proposal_deadline_at'])<=AS_OF: return 'expired_proposal'
    if w['user_id']==t['employer_user_id']: return 'own_task'
    if t['location'] is None or w['service_area'] is None: return 'missing_location'
    a,b=w['service_area'],t['location']
    if a['city']!=b['city'] or (not a['covers_entire_city'] and distance(a['coordinates'],b['coordinates'])>a['radius_km']): return 'out_of_area'
    st,en=map(datetime.fromisoformat,(t['execution_window_start_at'],t['execution_window_end_at']))
    weekday=(st.weekday()+2)%7
    for slot in w['availability']:
        if slot['weekday']!=weekday: continue
        s=datetime.combine(st.date(),datetime.strptime(slot['start_time'],'%H:%M').time(),TZ)
        e=datetime.combine(st.date(),datetime.strptime(slot['end_time'],'%H:%M').time(),TZ)
        if (min(en,e)-max(st,s)).total_seconds()>=60*t['estimated_duration_minutes']: return None
    return 'unavailable'


def main():
    cats=read('categories.json'); skills=read('skills.json')
    by_name={c['name']:c for c in cats}; by_id={c['category_id']:c for c in cats}
    roots=[c for c in cats if c['parent_category_id'] is None]
    roots.sort(key=lambda c:list(ADJACENT).index(c['name']))
    skills_by_cat=defaultdict(list)
    for s in sorted(skills,key=lambda s:s['skill_id']): skills_by_cat[s['category_id']].append(s)
    assert len(by_name)==61 and len(skills)==82 and set(SCENARIOS)=={c['name'] for c in cats if c['parent_category_id'] or c['name']=='سایر خرده‌کارها'}
    tasks=[]; task_context={}
    for leaf_i, (leaf_name, titles) in enumerate(SCENARIOS.items()):
        c=by_name[leaf_name]; cid=c['category_id']; root=c['parent_category_id'] or cid
        for city_i,city in enumerate(CITIES):
            count=6 if leaf_name=='سایر خرده‌کارها' else 2
            for j in range(count):
                k=(city_i+j)%len(titles); title=titles[k]
                # Explicit task contexts support preference labels beyond category matching.
                contact='guided' if (j+city_i)%2==0 else 'independent'
                dur=[30,45,60,90,120,150][(leaf_i+j*2+city_i)%6]
                day=(leaf_i+j+city_i)%2
                start=[9,12,15][(leaf_i+j+city_i)%3]; end=min(20,start+max(3,math.ceil(dur/60)))
                exact=skills_by_cat[cid]
                # Skill requirements are optional; do not invent missing catalog skills.
                # For software tasks choose the tool stated in the title when possible.
                skill_name=SCENARIO_SKILLS.get(leaf_name,[None]*len(titles))[k]
                matched=[s for s in exact if s['name']==skill_name]
                if skill_name and not matched: raise ValueError(f'Catalog skill missing: {leaf_name} / {skill_name}')
                req=[matched[0]['skill_id']] if matched else []
                tid=f'T{len(tasks)+1:04d}'
                desc=title+'؛ '+c['description']+' '+('هماهنگی حضوری یا گفت‌وگو با سفارش‌دهنده در طول کار لازم است.' if contact=='guided' else 'فهرست و دستور کار از قبل آماده است؛ انجام مستقل ترجیح دارد.')
                tasks.append(dict(task_id=tid,employer_user_id=f'E{len(tasks)%45+1:03d}',category_id=cid,parent_category_id=c['parent_category_id'],title=title,description=desc,status='OPEN',urgency=['NORMAL','LOW','HIGH','NORMAL'][len(tasks)%4],estimated_duration_minutes=dur,wage_budget_amount=dur*RNG.randint(22,45)*1000,currency_code='IRR',required_skill_ids=req,location={'city':city,'coordinates':point(city)},execution_window_start_at=clock(day,start),execution_window_end_at=clock(day,end),proposal_deadline_at=clock(day,8),deleted_at=None))
                task_context[tid]=contact
    workers=[]; histories=[]; rubrics={}
    groups=['cold_start']*10+['low_experience']*10+['experienced']*15+['high_experience']*10+['mixed_outcomes']*5
    # 50 profiles, 4–5 per root, cities rotated. Experience cohorts distributed independently.
    for i in range(50):
        root=roots[i%11]; rid=root['category_id']; primary=root['name']; city=CITIES[(i//11+i)%3]
        local=[c for c in cats if c['parent_category_id']==rid] or [root]
        local.sort(key=lambda c:list(SCENARIOS).index(c['name']))
        variant=i//11
        own=[c['name'] for c in local if variant%3==0 or len(local)<3 or (local.index(c)+variant)%4!=0]
        adj=ADJACENT[primary]; extra=adj[:2] if variant%2==0 else adj[1:]
        allowed=own+extra
        # Every profile has an authored acceptance rubric; some preferences are deliberately
        # not registered as category selections, approximating implicit interests.
        preference=['any','independent','any','guided','any'][variant]
        max_dur=[150,120,180,120,180][variant]
        cohort=groups[(i*17)%50]
        n={'cold_start':0,'low_experience':RNG.randint(2,7),'experienced':RNG.randint(12,24),'high_experience':RNG.randint(35,60),'mixed_outcomes':RNG.randint(15,30)}[cohort]
        worker_id=f'W{i+1:03d}'; user_id=f'U{i+1:03d}'
        registered=[rid]+([by_name[extra[0]]['category_id']] if variant in (0,2,4) else [])
        if variant==3: registered=[by_name[x]['category_id'] for x in own[:2]]
        candidate_ids=set(registered)|{by_name[x]['category_id'] for x in allowed}
        skill_pool=[s for s in skills if s['category_id'] in candidate_ids or s['category_id']==rid]
        skill_pool=sorted(skill_pool,key=lambda s:s['skill_id']); chosen=RNG.sample(skill_pool,min(len(skill_pool),8+variant))
        times=[(8,19),(8,17),(10,20),(9,18),(8,20)][variant]
        if i in (12,34): times=(15,20)
        profile=dict(worker_id=worker_id,user_id=user_id,verification_status='APPROVED',profile_status='ACTIVE',experience_group=cohort,preferred_category_ids=registered,work_interests=[SCENARIOS[x][(i+j)%len(SCENARIOS[x])] for j,x in enumerate(allowed)],bio='علاقه به '+ '، '.join(own[:3])+'. '+('کار مستقل با دستور روشن را ترجیح می‌دهم.' if preference=='independent' else 'کار همراه با هماهنگی را ترجیح می‌دهم.' if preference=='guided' else 'در هر دو شیوه همکاری انعطاف دارم.')+f' ترجیح من کارهای حداکثر {max_dur} دقیقه است.',skills=[{'skill_id':s['skill_id'],'proficiency_level':('BEGINNER' if n<8 else 'ADVANCED' if n>30 else 'INTERMEDIATE'),'experience_years':0 if n==0 else min(5,1+n//12)} for s in chosen],service_area={'city':city,'coordinates':point(city,.012),'radius_km': [12,16,10,14,18][variant], 'covers_entire_city':i%9==0},availability_timezone='Asia/Tehran',availability=[{'weekday':d,'start_time':f'{times[0]:02d}:00','end_time':f'{times[1]:02d}:00'} for d in (2,3)])
        # Histories precede the fixed evaluation snapshot, including unsuccessful outcomes.
        history_pool=allowed if i%7 else own+ADJACENT[roots[(i+3)%11]['name']]
        completed=[]; cancelled=0
        for h in range(n):
            leaf=RNG.choice(history_pool); cat=by_name[leaf]; success=RNG.random()>= (.35 if cohort=='mixed_outcomes' else .08)
            rating=RNG.choice([2,3,4,4,5]) if cohort=='mixed_outcomes' and success else RNG.choice([4,4,5,5,5]) if success else None
            when=AS_OF-timedelta(days=1+h*3+i%3)
            duration=RNG.choice([30,45,60,90,120,150]); title=RNG.choice(SCENARIOS[leaf])
            histories.append(dict(history_id=f'H{len(histories)+1:05d}',worker_id=worker_id,category_id=cat['category_id'],title=title,description=title+'؛ '+cat['description'],status='COMPLETED' if success else 'CANCELLED',rating=rating,estimated_duration_minutes=duration,final_wage_amount=duration*RNG.randint(22,45)*1000 if success else None,currency_code='IRR',finished_at=when.isoformat()))
            if success: completed.append(rating)
            else: cancelled+=1
        profile['history_summary']={'total_tasks':n,'completed_tasks_count':len(completed),'cancelled_tasks_count':cancelled,'average_rating':round(sum(completed)/len(completed),2) if completed else None}
        workers.append(profile)
        rubrics[worker_id]=(set(allowed),preference,max_dur)
    # Include any unused catalog skill IDs on a plausible, related profile, keeping
    # UUID distinctions even where skill display names repeat.
    used={s['skill_id'] for w in workers for s in w['skills']}
    for skill in sorted(skills,key=lambda s:s['skill_id']):
        if skill['skill_id'] in used: continue
        cat=by_id[skill['category_id']]
        candidates=[w for w in workers if cat['name'] in rubrics[w['worker_id']][0] or cat['category_id'] in w['preferred_category_ids']]
        if not candidates: continue
        w=min(candidates,key=lambda w:(len(w['skills']),w['worker_id']))
        n=w['history_summary']['total_tasks']
        w['skills'].append({'skill_id':skill['skill_id'],'proficiency_level':'BEGINNER' if n<8 else 'INTERMEDIATE','experience_years':0 if not n else 1})
    # Dedicated eligibility stress fixtures cloned with isolated changes. No real records.
    for i in range(12):
        w=workers[i]; base=next(t for t in tasks if t['location']['city']==w['service_area']['city'] and by_id[t['category_id']]['name'] in rubrics[w['worker_id']][0] and eligibility(w,t) is None)
        t=json.loads(json.dumps(base)); t['task_id']=f'T{len(tasks)+1:04d}'
        condition=i%6
        if condition==0: t['status']='ASSIGNED'
        elif condition==1: t['proposal_deadline_at']=(AS_OF-timedelta(minutes=1)).isoformat()
        elif condition==2: t['employer_user_id']=w['user_id']
        elif condition==3: t['location']=None
        elif condition==4: t['status']='CANCELLED'
        else: t['deleted_at']=(AS_OF-timedelta(minutes=1)).isoformat()
        tasks.append(t); task_context[t['task_id']]=task_context[base['task_id']]
    # Label oracle uses scenario acceptance judgments, not baseline weights or embeddings.
    # Eligibility is separated so downstream evaluation can assess illegal recommendations.
    labels=[]; audit=[]
    for w in workers:
        allowed,contact,max_dur=rubrics[w['worker_id']]; pos=[]; neg=[]; excluded=[]
        for t in tasks:
            tid=t['task_id']; reason=eligibility(w,t)
            if reason: excluded.append({'task_id':tid,'reason':reason}); label='ineligible'
            else:
                leaf=by_id[t['category_id']]['name']
                if leaf not in allowed: reason='outside_persona_interest'
                elif contact!='any' and task_context[tid]!=contact: reason='interaction_preference_mismatch'
                elif t['estimated_duration_minutes']>max_dur: reason='preferred_duration_exceeded'
                else: reason='persona_accepts_scenario'
                if reason=='persona_accepts_scenario': pos.append(tid); label='relevant'
                else: neg.append(tid); label='not_relevant'
            # full annotation review table, kept separate from ranker inputs
            audit.append([w['worker_id'],tid,label,reason])
        labels.append({'worker_id':w['worker_id'],'relevant_task_ids':pos,'non_relevant_task_ids':neg,'ineligible_tasks':excluded})
    # Deterministic worker-level split (not a claim of independent real-world validation).
    dev=[w['worker_id'] for i,w in enumerate(workers) if i%5==0]
    test=[w['worker_id'] for w in workers if w['worker_id'] not in dev]
    write('workers.json',workers); write('tasks.json',tasks); write('work_history.json',histories); write('relevance_labels.json',labels)
    with (HERE/'label_review.csv').open('w',encoding='utf-8-sig',newline='') as f:
        cw=csv.writer(f); cw.writerow(['worker_id','task_id','label','reason','reviewer_override','reviewer_notes']); cw.writerows([row+['',''] for row in audit])
    stats={'workers':len(workers),'tasks':len(tasks),'history_records':len(histories),'completed_history':sum(h['status']=='COMPLETED' for h in histories),'cancelled_history':sum(h['status']=='CANCELLED' for h in histories),'pairs':len(audit),'relevant':sum(len(l['relevant_task_ids']) for l in labels),'eligible_non_relevant':sum(len(l['non_relevant_task_ids']) for l in labels),'ineligible':sum(len(l['ineligible_tasks']) for l in labels),'workers_with_at_least_5_relevant':sum(len(l['relevant_task_ids'])>=5 for l in labels),'workers_with_zero_relevant':sum(not l['relevant_task_ids'] for l in labels),'experience_groups':dict(Counter(w['experience_group'] for w in workers)),'task_category_coverage':len({t['category_id'] for t in tasks}),'worker_skill_id_coverage':len({s['skill_id'] for w in workers for s in w['skills']}),'tasks_with_required_skills':sum(bool(t['required_skill_ids']) for t in tasks),'task_status_counts':dict(Counter(t['status'] for t in tasks)),'exclusion_reasons':dict(Counter(x['reason'] for l in labels for x in l['ineligible_tasks']))}
    write('metadata.json',{'dataset_id':'vaka-m8-synthetic-v2','seed':SEED,'as_of':AS_OF.isoformat(),'currency_code':'IRR','timezone':'Asia/Tehran','coordinate_order':['latitude','longitude'],'catalog_sources':{'categories':'/api/task-categories/','skills':'/api/skills/'},'catalog_sha256':{n:hashlib.sha256((HERE/n).read_bytes()).hexdigest() for n in ('categories.json','skills.json')},'synthetic':True,'label_method':'authored persona/scenario rubric applied deterministically; not human-reviewed or independent real-world ground truth','split':{'development_worker_ids':dev,'evaluation_worker_ids':test},'counts':stats})
    print(json.dumps(stats,ensure_ascii=False,indent=2))

if __name__=='__main__': main()
