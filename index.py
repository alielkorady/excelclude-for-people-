import re
import time
from flask import Flask, request, redirect
import pandas as pd

app = Flask(__name__)

# 1. ضع هنا رابط الشيت الذي نسخته بعد جعل الوصول العام "لأي شخص لديه الرابط"
SHEET_URL = 'https://docs.google.com/spreadsheets/d/1SrITRUYXa6fx9bCebEphbRBcObNPabDaP-_pY2ogzaQ/edit?usp=sharing'

# الرابط الحقيقي للميتينج (مخفي داخل الكود)
MEETING_LINK = "https://meet.google.com/npd-afyp-rku"

# كاش بسيط عشان منعملش قراءة للشيت في كل request (Vercel functions cold-start كل شوية برضه،
# بس ده هيقلل القراءات لو نفس الـ function instance اتنادى أكتر من مرة في فترة قريبة)
_cache = {"emails": None, "ts": 0}
CACHE_SECONDS = 60

# حماية بسيطة من محاولات التخمين المتكررة (in-memory، هتتصفر مع كل cold start لكن أفضل من لا شيء)
_attempts = {}
MAX_ATTEMPTS = 5
WINDOW_SECONDS = 60


def get_export_url(sheet_url):
    match = re.search(r'/d/([a-zA-Z0-9-_]+)', sheet_url)
    if not match:
        raise ValueError("Invalid Google Sheet URL")
    sheet_id = match.group(1)
    return f'https://docs.google.com/spreadsheets/d/{sheet_id}/export?format=csv'


def get_authorized_emails():
    now = time.time()
    if _cache["emails"] is not None and (now - _cache["ts"]) < CACHE_SECONDS:
        return _cache["emails"]

    export_url = get_export_url(SHEET_URL)
    df = pd.read_csv(export_url)
    email_list = [str(email).strip().lower() for email in df.iloc[:, 0].dropna()]

    _cache["emails"] = email_list
    _cache["ts"] = now
    return email_list


def is_rate_limited(ip):
    now = time.time()
    attempts = _attempts.get(ip, [])
    attempts = [t for t in attempts if now - t < WINDOW_SECONDS]
    _attempts[ip] = attempts
    return len(attempts) >= MAX_ATTEMPTS


def record_attempt(ip):
    _attempts.setdefault(ip, []).append(time.time())


def is_email_authorized(user_email):
    try:
        email_list = get_authorized_emails()
        return user_email.strip().lower() in email_list
    except Exception as e:
        print(f"حدث خطأ أثناء قراءة الملف من درايف: {e}")
        return False


@app.route('/', methods=['GET', 'POST'])
def index():
    if request.method == 'POST':
        user_ip = request.headers.get('x-forwarded-for', request.remote_addr)

        if is_rate_limited(user_ip):
            return """
            <div dir="rtl" style="text-align:center; margin-top:50px; font-family: sans-serif;">
                <h1 style="color:red;">محاولات كثيرة جداً</h1>
                <p>الرجاء المحاولة مرة أخرى بعد دقيقة.</p>
                <a href="/">العودة</a>
            </div>
            """, 429

        user_email = request.form.get('email', '')
        record_attempt(user_ip)

        if is_email_authorized(user_email):
            return redirect(MEETING_LINK)
        else:
            return """
            <div dir="rtl" style="text-align:center; margin-top:50px; font-family: sans-serif;">
                <h1 style="color:red;">عذراً، هذا الإيميل غير مسجل في قائمة الحضور.</h1>
                <p>يرجى التواصل مع الدعم الفني إذا كنت تعتقد أن هذا خطأ.</p>
                <a href="/">العودة للمحاولة مرة أخرى</a>
            </div>
            """

    return '''
        <div dir="rtl" style="max-width: 400px; margin: 100px auto; text-align: center; font-family: sans-serif; padding: 20px; border: 1px solid #ccc; border-radius: 8px;">
            <h2>بوابة الدخول للاجتماع</h2>
            <p style="color: #666; font-size: 14px;">الرجاء إدخال البريد الإلكتروني المسجل لدينا لتتمكن من دخول الاجتماع</p>
            <form method="post">
                <input type="email" name="email" placeholder="أدخل بريدك الإلكتروني" required
                       style="padding: 10px; width: 90%; margin-bottom: 15px; text-align: center; border: 1px solid #ccc; border-radius: 4px;">
                <br>
                <input type="submit" value="تحقق والدخول"
                       style="padding: 10px 20px; background-color: #007bff; color: white; border: none; border-radius: 4px; cursor: pointer; width: 95%; font-size: 16px;">
            </form>
        </div>
    '''


# ملحوظة: مفيش app.run() هنا، لأن Vercel هو اللي بيشغل الـ app عن طريق الـ WSGI handler تلقائياً
