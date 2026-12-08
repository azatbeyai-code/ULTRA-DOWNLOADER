import asyncio
import io
import html
import json
from datetime import datetime
from zoneinfo import ZoneInfo
import logging
import os
import re
import unicodedata
import shutil
import time
import uuid
import zipfile
from pathlib import Path

from aiogram import Bot, Dispatcher, F
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import CommandStart
from aiogram.types import (
    Message, CallbackQuery, FSInputFile, InlineKeyboardMarkup,
    InlineKeyboardButton, ReplyKeyboardMarkup, KeyboardButton,
    InputMediaPhoto, InputMediaVideo, WebAppInfo
)
from PIL import Image, ImageOps
from aiohttp import web

from config import Config
from downloader import DownloadError, VideoDownloader
from media import MediaProcessingError, prepare_mp4_and_mp3
from storage import (
    init_db, touch_user, set_language, get_language, get_setting, set_setting, is_blocked, add_block,
    remove_block, blocked_users, user_stats, all_user_ids, add_channel,
    remove_channel, get_channels, force_sub_enabled, set_force_sub,
    add_moderation_warning,
    store_qr_file, add_media_archive, set_media_archive_message,
    get_media_archive_topic, set_media_archive_topic
)
from utils.validators import extract_and_validate_url, URLValidationError
from qr_service import create_qr_image, parse_interval, cut_video, serve_media, cleanup_expired

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(name)s | %(message)s")
log=logging.getLogger("ultra")
ADMIN_ID=8501495238
SUPPORT_CHAT_ID=int(os.getenv("SUPPORT_CHAT_ID") or "0")
BRAND_LINE="@juklep24_bot — качественный сервис!"
ACTIVE_MINUTES=10
WEB_APP_URL=os.getenv("WEB_APP_URL") or os.getenv("PUBLIC_BASE_URL") or "https://ultra-downloader.fadehost.app"
TMP=Path("temp")
TMP.mkdir(exist_ok=True)
states={}
image_batches={}
image_batch_tasks={}

def ad_line(uid):
    return {"uz":"@juklep24_bot — sifatli xizmat!","ru":"@juklep24_bot — качественный сервис!"}.get(get_language(uid) or "ru","@juklep24_bot — quality service!")

def branded_file(path):
    path=Path(path)
    if path.stem.startswith(("images_","image_","nobg_")):
        number=int(uuid.uuid4().hex[:8],16)%90000+10000
        target=path.with_name(f"image_{number}_@juklep24_bot{path.suffix}")
    else:
        target=path.with_name(f"{path.stem}_@juklep24_bot{path.suffix}")
    if target != path:
        path.replace(target)
    return target

def is_abusive(text):
    value=(text or "").lower()
    import re
    value=re.sub(r"[\W_]+","",value,flags=re.UNICODE)
    terms=("сука","бляд","бля","хуй","пизд","еба","ебл","мудак","долбоеб","нахуй","гандон","мразь",
           "fuck","bitch","shit","asshole","motherfucker","cunt","dickhead",
           "котак","котек","ахмак","хароми","пахас","далбайоб")
    return any(term in value for term in terms)

def fontify_nick(value, style):
    styles = {
        "bold": ("MATHEMATICAL BOLD CAPITAL ", "MATHEMATICAL BOLD SMALL "),
        "italic": ("MATHEMATICAL ITALIC CAPITAL ", "MATHEMATICAL ITALIC SMALL "),
        "bold_italic": ("MATHEMATICAL BOLD ITALIC CAPITAL ", "MATHEMATICAL BOLD ITALIC SMALL "),
        "script": ("MATHEMATICAL SCRIPT CAPITAL ", "MATHEMATICAL SCRIPT SMALL "),
        "fraktur": ("MATHEMATICAL FRAKTUR CAPITAL ", "MATHEMATICAL FRAKTUR SMALL "),
        "double": ("MATHEMATICAL DOUBLE-STRUCK CAPITAL ", "MATHEMATICAL DOUBLE-STRUCK SMALL "),
        "mono": ("MATHEMATICAL MONOSPACE CAPITAL ", "MATHEMATICAL MONOSPACE SMALL "),
        "sans_bold": ("MATHEMATICAL SANS-SERIF BOLD CAPITAL ", "MATHEMATICAL SANS-SERIF BOLD SMALL "),
        "sans_italic": ("MATHEMATICAL SANS-SERIF ITALIC CAPITAL ", "MATHEMATICAL SANS-SERIF ITALIC SMALL ")
    }
    upper_name, lower_name = styles[style]
    result=[]
    for char in value:
        try:
            if "A" <= char <= "Z":
                result.append(unicodedata.lookup(upper_name + char))
            elif "a" <= char <= "z":
                result.append(unicodedata.lookup(lower_name + char))
            elif "0" <= char <= "9" and style in ("bold","double","mono","sans_bold"):
                digit_styles={"bold":"MATHEMATICAL BOLD DIGIT ","double":"MATHEMATICAL DOUBLE-STRUCK DIGIT ","mono":"MATHEMATICAL MONOSPACE DIGIT ","sans_bold":"MATHEMATICAL SANS-SERIF BOLD DIGIT "}
                result.append(unicodedata.lookup(digit_styles[style] + ("ZERO ONE TWO THREE FOUR FIVE SIX SEVEN EIGHT NINE".split()[int(char)])))
            else:
                result.append(char)
        except KeyError:
            result.append(char)
    return "".join(result)


def nick_page_text(uid, page):
    variants=states.get(uid,{}).get("nick_variants",[])
    start=page*25
    title={"uz":"✨ 100 kreativ nik","ru":"✨ 100 креативных ников"}.get(get_language(uid) or "ru","✨ 100 creative nicknames")
    lines="\n".join(f"{i+1+start:02d}  │  {html.escape(v)}" for i,v in enumerate(variants[start:start+25]))
    return f"<b>{title}  ·  {page+1}/4</b>\n<code>{lines}</code>\n{html.escape(ad_line(uid))}"

def nick_page_keyboard(page):
    buttons=[]
    if page>0: buttons.append(InlineKeyboardButton(text=f"⬅️ {page}/4",callback_data=f"nick:page:{page-1}"))
    if page<3: buttons.append(InlineKeyboardButton(text=f"{page+2}/4 ➡️",callback_data=f"nick:page:{page+1}"))
    return InlineKeyboardMarkup(inline_keyboard=[buttons])
TEXT={
"ru":{
"choose":"🌐 Выберите язык / Choose language","welcome":"✨ Juklep24 — ваши полезные инструменты в одном месте. Выберите действие:", "admin":"🛠️ Админ-панель",
"video":"🎬 Скачать видео","audio":"🎵 Извлечь аудио","bg":"🖼️ Удалить фон","restore":"🧓 Восстановить старое фото","repeat":"🔢 Повторить текст",
"convert":"📄 Фото в файл","help":"🆘 Помощь","nick":"✨ Ник PRO","qr":"🔳 Создать QR-код","resume":"📄 Создать справку","draw":"🎨 Создать изображение","admin":"🛠️ Админ-панель","back":"⬅️ Назад",
"send_link":"Пожалуйста, отправьте ссылку на нужное видео.","nick_prompt":"Отправьте имя или слово — создам 100 вариантов с разными красивыми шрифтами, символами и эмодзи.","send_bg":"Отправьте изображение для удаления фона.","restore_prompt":"Отправьте старую фотографию — бот попробует восстановить царапины, заломы, пятна и выцветшие участки.",
"qr_prompt":"Отправьте любую HTTP/HTTPS-ссылку или загрузите видео. Для видео можно выбрать отрезок от 1 до 60 секунд.","qr_interval":"Укажите начало и конец отрезка: например, 1:20-1:40. Максимум 60 секунд.","qr_bad_interval":"Неверный интервал. Пример: 1:20-1:40. Длина отрезка — от 1 до 60 секунд.","qr_ready":"✅ QR-файл готов. Видео по QR доступно всем по ссылке в течение 24 часов.","qr_link_ready":"✅ QR-файл готов. Ссылка откроется после сканирования.","qr_public_missing":"Для публикации видео администратору нужно настроить PUBLIC_BASE_URL и публичный порт на хостинге. Обычные ссылки можно кодировать в QR без этой настройки.","qr_upload_error":"Не удалось подготовить видео. Попробуйте другой файл или ссылку.",
"send_images":"Отправьте от 1 до 10 изображений. Когда закончите, нажмите «Готово».", "choose_image_mode":"Как обработать изображения?", "separate":"По отдельности", "together":"Объединить в один файл",
"done":"✅ Готово","choose_format":"Выберите формат итогового файла:","send_text":"Отправьте текст, который нужно повторить.",
"choose_count":"Введите количество повторений от 10 до 10.000.","repeat_done":"Готово! Повторённый текст подготовлен для копирования.",
"help_text":"🆘 Поддержка Juklep24\nОпишите проблему одним сообщением. Фото и видео отправляются автоматически после каждого сообщения. Первое оскорбление — предупреждение, повторное — блокировка.", "support_btn":"✉️ Написать в поддержку", "support_wait":"Напишите сообщение или отправьте фото/видео — каждое сообщение автоматически уйдёт в поддержку. Для завершения нажмите «Назад».", "support_sent":"✅ Обращение отправлено. Спасибо!", "repeat_large":"⚠️ Слишком большой текст. Отправьте более короткий текст или выберите меньше повторений.","blocked":"⛔ Доступ к боту ограничен администратором.",
"sub":"Для использования бота подпишитесь на все каналы ниже, затем нажмите «Проверить подписку».",
"check":"🔄 Проверить подписку","not_sub":"Вы ещё не подписались на все обязательные каналы.","support_submit":"📨 Отправить обращение","support_empty":"Сначала напишите сообщение или прикрепите фото/видео.",
"users":"👥 Пользователи","subadmin":"📢 Обязательная подписка","broadcast":"📨 Рассылка всем",
"blacklist":"🚫 Чёрный список","stats":"Всего пользователей: {total}\nАктивны за 10 минут: {active}\n\nПоследние пользователи:\n{list}",
"sub_status":"Обязательная подписка: {status}\nКаналы: {channels}","on":"Включена","off":"Выключена",
"add_channel":"➕ Добавить канал","remove_channel":"➖ Удалить канал","toggle":"🔁 Вкл./выкл. подписку",
"add_block":"➕ Заблокировать ID","remove_block":"➖ Разблокировать ID","list_block":"📋 Список заблокированных",
"broadcast_prompt":"Отправьте сообщение (текст, фото или видео) для рассылки всем пользователям.",
"channel_prompt":"Отправьте @username или ID канала. Бот должен быть администратором канала.",
"id_prompt":"Отправьте числовой Telegram ID пользователя.","sent":"Готово. Успешно: {ok}, ошибки: {bad}.",
"saved":"Сохранено.","removed":"Удалено.","invalid":"Не удалось обработать запрос. Проверьте данные и попробуйте снова.",
"image_limit":"Можно отправить максимум 10 изображений.","format_ready":"Файл готов:"
},
"en":{
"choose":"🌐 Choose language / Выберите язык","welcome":"✨ Juklep24 — your useful tools in one place. Choose an action:", "admin":"🛠️ Admin panel",
"video":"🎬 Download video","audio":"🎵 Extract audio","bg":"🖼️ Remove background","restore":"🧓 Restore old photo","repeat":"🔢 Repeat text",
"convert":"📄 Images to file","help":"🆘 Help","nick":"✨ Nick PRO","qr":"🔳 QR Generator","resume":"📄 Personal information","draw":"🎨 Create an image","admin":"🛠️ Admin panel","back":"⬅️ Back",
"send_link":"Please send the link to the video you need.","nick_prompt":"Send a name or word to get 100 nicknames in different stylish fonts, with symbols and emojis.","send_bg":"Send an image to remove its background.","restore_prompt":"Send an old photo. The bot will try to repair scratches, folds, stains and fading.",
"qr_prompt":"Send any HTTP/HTTPS link or upload a video. For videos, choose a clip from 1 to 60 seconds.","qr_interval":"Enter the clip start and end, for example 1:20-1:40. Maximum length: 60 seconds.","qr_bad_interval":"Invalid interval. Example: 1:20-1:40. Clip length must be 1–60 seconds.","qr_ready":"✅ QR file is ready. The video is publicly available through its QR link for 24 hours.","qr_link_ready":"✅ QR file is ready. Scan it to open the link.","qr_public_missing":"The administrator must configure PUBLIC_BASE_URL and a public hosting port to share video files. Regular links can be turned into QR codes without this setting.","qr_upload_error":"Could not prepare the video. Try another file or link.",
"send_images":"Send 1 to 10 images. When finished, tap Done.", "choose_image_mode":"How should the images be processed?", "separate":"Separate files", "together":"Combine into one file","done":"✅ Done",
"choose_format":"Choose the output file format:","send_text":"Send the text you want to repeat.",
"choose_count":"Enter the number of repetitions (10–10,000).","repeat_done":"Done! Your repeated text is ready to copy.",
"help_text":"🆘 Juklep24 Support\nDescribe the issue in one message. Photos and videos are sent automatically after each message. First abuse gets a warning; repeated abuse results in a block.", "support_btn":"✉️ Contact support", "support_wait":"Write a message or send a photo/video — each message is automatically sent to support. Tap Back when finished.", "support_sent":"✅ Your request has been sent. Thank you!", "repeat_large":"⚠️ The text is too large. Use shorter text or choose fewer repetitions.","blocked":"⛔ Your access to this bot has been restricted.",
"sub":"Join all channels below, then tap Check subscription.","check":"🔄 Check subscription",
"not_sub":"You have not joined all required channels yet.","support_submit":"📨 Send request","support_empty":"Write a message or attach a photo/video first.","users":"👥 Users","subadmin":"📢 Mandatory subscription",
"broadcast":"📨 Broadcast to all","blacklist":"🚫 Blacklist",
"stats":"Total users: {total}\nActive in last 10 minutes: {active}\n\nRecent users:\n{list}",
"sub_status":"Mandatory subscription: {status}\nChannels: {channels}","on":"On","off":"Off",
"add_channel":"➕ Add channel","remove_channel":"➖ Remove channel","toggle":"🔁 Toggle subscription",
"add_block":"➕ Block user ID","remove_block":"➖ Unblock user ID","list_block":"📋 Blocked users",
"broadcast_prompt":"Send the message (text, photo or video) to broadcast to all users.",
"channel_prompt":"Send channel @username or ID. The bot must be an administrator there.",
"id_prompt":"Send the user's numeric Telegram ID.","sent":"Done. Success: {ok}, failed: {bad}.",
"saved":"Saved.","removed":"Removed.","invalid":"Could not process that request. Check the details and try again.",
"image_limit":"You can send up to 10 images.","format_ready":"File ready:"
}}

TEXT["uz"] = {
"choose":"🌐 Tilni tanlang / Выберите язык / Choose language",
"welcome":"✨ Juklep24 — foydali vositalar bir joyda. Kerakli bo‘limni tanlang:",
"admin":"🛠️ Admin panel","video":"🎬 Video yuklab olish","audio":"🎵 Audioni ajratib olish",
"bg":"🖼️ Rasm fonini olib tashlash","restore":"🧓 Eski suratni tiklash","repeat":"🔢 Matnni takrorlash","convert":"📄 Rasmlarni faylga aylantirish",
"help":"🆘 Yordam","nick":"✨ Nik PRO","qr":"🔳 QR-kod yaratish","resume":"📄 MA’LUMOTNOMA tayyorlash","draw":"🎨 Rasm chizdirish","back":"⬅️ Orqaga",
"send_link":"Kerakli video havolasini yuboring.","nick_prompt":"Ism yoki so‘z yuboring — turli chiroyli shriftlar, belgilar va emojilar bilan 100 ta nik tayyorlayman.",
"send_bg":"Fonini olib tashlash uchun rasm yuboring.","restore_prompt":"Eski suratni yuboring. Bot tirnalgan, buklangan, dog‘ tushgan va xiralashgan joylarini tiklashga harakat qiladi.","qr_prompt":"Istalgan HTTP/HTTPS havolani yuboring yoki video yuklang. Videodan 1–60 soniyalik parcha tanlashingiz mumkin.",
"qr_interval":"Parcha boshlanishi va tugashini yuboring. Masalan: 1:20-1:40. Eng ko‘pi 60 soniya.",
"qr_bad_interval":"Vaqt oralig‘i noto‘g‘ri. Masalan: 1:20-1:40. Parcha 1–60 soniya bo‘lishi kerak.",
"qr_ready":"✅ QR-kod tayyor. Video havolasi 24 soat davomida hammaga ochiq bo‘ladi.",
"qr_link_ready":"✅ QR-kod tayyor. Skaner qiling va havola ochiladi.",
"qr_public_missing":"Videoni ommaga chiqarish uchun administrator hostingda PUBLIC_BASE_URL va portni sozlashi kerak. Oddiy havolalar QR-kodga aylantiriladi.",
"qr_upload_error":"Videoni tayyorlab bo‘lmadi. Boshqa fayl yoki havolani sinab ko‘ring.",
"send_images":"1 tadan 10 tagacha rasm yuboring. Tugatgach, «Tayyor» tugmasini bosing.",
"choose_image_mode":"Rasmlarni qanday tayyorlaymiz?","separate":"Alohida fayllar","together":"Bitta faylga birlashtirish",
"done":"✅ Tayyor","choose_format":"Natija formatini tanlang:","send_text":"Takrorlanishi kerak bo‘lgan matnni yuboring.",
"choose_count":"Takrorlash sonini 10 dan 10 000 gacha kiriting.","repeat_done":"Tayyor! Matn nusxalash uchun tayyorlandi.",
"help_text":"🆘 Juklep24 yordam xizmati\nMuammoingizni yozing. Rasm va videolar har bir xabardan keyin avtomatik yuboriladi. Haqorat uchun avval ogohlantirish beriladi, takrorlansa bloklanadi.",
"support_btn":"✉️ Yordamga yozish","support_wait":"Xabar yozing yoki rasm/video yuboring — har biri avtomatik ravishda yordamga jo‘natiladi. Tugatgach «Orqaga»ni bosing.",
"support_sent":"✅ Murojaatingiz yuborildi. Rahmat!","support_submit":"📨 Murojaatni yuborish","support_empty":"Avval xabar yozing yoki rasm/video biriktiring.",
"repeat_large":"⚠️ Matn juda katta. Qisqaroq matn yoki kamroq takrorlash sonini tanlang.",
"blocked":"⛔ Botdan foydalanishingiz administrator tomonidan cheklangan.",
"sub":"Botdan foydalanish uchun quyidagi kanallarga obuna bo‘ling, so‘ng «Obunani tekshirish» tugmasini bosing.",
"check":"🔄 Obunani tekshirish","not_sub":"Siz hali barcha majburiy kanallarga obuna bo‘lmagansiz.",
"users":"👥 Foydalanuvchilar","subadmin":"📢 Majburiy obuna","broadcast":"📨 Barchaga xabar yuborish","blacklist":"🚫 Qora ro‘yxat",
"stats":"Jami foydalanuvchilar: {total}\nOxirgi 10 daqiqada faol: {active}\n\nSo‘nggi foydalanuvchilar:\n{list}",
"sub_status":"Majburiy obuna: {status}\nKanallar: {channels}","on":"Yoqilgan","off":"O‘chirilgan",
"add_channel":"➕ Kanal qo‘shish","remove_channel":"➖ Kanalni o‘chirish","toggle":"🔁 Obunani yoqish/o‘chirish",
"add_block":"➕ ID bo‘yicha bloklash","remove_block":"➖ Blokdan chiqarish","list_block":"📋 Bloklanganlar ro‘yxati",
"broadcast_prompt":"Barcha foydalanuvchilarga yuboriladigan matn, rasm yoki videoni yuboring.",
"channel_prompt":"Kanal @username yoki ID sini yuboring. Bot kanal administratori bo‘lishi kerak.",
"id_prompt":"Foydalanuvchining raqamli Telegram ID sini yuboring.","sent":"Tayyor. Yuborildi: {ok}, xatolar: {bad}.",
"saved":"Saqlandi.","removed":"O‘chirildi.","invalid":"So‘rovni bajarib bo‘lmadi. Ma’lumotlarni tekshirib, qayta urinib ko‘ring.",
"image_limit":"Ko‘pi bilan 10 ta rasm yuborishingiz mumkin.","format_ready":"Fayl tayyor:"
}

def tr(uid,key,**kwargs):
    lang=get_language(uid) or "ru"
    return TEXT[lang].get(key,key).format(**kwargs)

def main_keyboard(uid):
    rows=[
      [KeyboardButton(text="🎮 Biznes simulyator",web_app=WebAppInfo(url=WEB_APP_URL))],
      [KeyboardButton(text=tr(uid,"video")),KeyboardButton(text=tr(uid,"audio"))],
      [KeyboardButton(text=tr(uid,"bg")),KeyboardButton(text=tr(uid,"restore"))],[KeyboardButton(text=tr(uid,"repeat"))],
      [KeyboardButton(text=tr(uid,"convert"))],[KeyboardButton(text=tr(uid,"nick"))],[KeyboardButton(text=tr(uid,"qr"))],[KeyboardButton(text=tr(uid,"resume"))],[KeyboardButton(text=tr(uid,"draw"))],[KeyboardButton(text=tr(uid,"help"))]
    ]
    if uid==ADMIN_ID: rows.append([KeyboardButton(text=tr(uid,"admin"))])
    return ReplyKeyboardMarkup(keyboard=rows,resize_keyboard=True)

def back_keyboard(uid):
    return ReplyKeyboardMarkup(keyboard=[[KeyboardButton(text=tr(uid,"back"))]],resize_keyboard=True)

def lang_keyboard():
    return InlineKeyboardMarkup(inline_keyboard=[[
      InlineKeyboardButton(text="🇺🇿 O‘zbekcha",callback_data="lang:uz"),
      InlineKeyboardButton(text="🇷🇺 Русский",callback_data="lang:ru"),
      InlineKeyboardButton(text="🇬🇧 English",callback_data="lang:en")
    ]])

def image_mode_keyboard(uid):
    return InlineKeyboardMarkup(inline_keyboard=[[
      InlineKeyboardButton(text=tr(uid,"separate"),callback_data="images:mode:separate"),
      InlineKeyboardButton(text=tr(uid,"together"),callback_data="images:mode:together")
    ]])
def fmt_keyboard():
    return InlineKeyboardMarkup(inline_keyboard=[
      [InlineKeyboardButton(text=x,callback_data=f"fmt:{x}") for x in ("PDF","DOCX","ZIP")],
      [InlineKeyboardButton(text=x,callback_data=f"fmt:{x}") for x in ("JPG","PNG")]
    ])

RESUME_FIELDS = (
    "full_name","birth_year","birth_place","nationality","party_affiliation","education","graduated",
    "specialization","academic_degree","academic_title","foreign_languages","current_address_position",
    "state_awards","elected_membership","work_history",
    "father_name","father_birth","father_work","father_home",
    "mother_name","mother_birth","mother_work","mother_home",
    "older_brother_name","older_brother_birth","older_brother_work","older_brother_home",
    "younger_brother_name","younger_brother_birth","younger_brother_work","younger_brother_home",
)
RESUME_COPY = {
"uz": {
"document_title":"MA’LUMOTNOMA","name_placeholder":"Ism Familiya Otasining ismi",
"photo_prompt":"📸 MA’LUMOTNOMA uchun portret suratingizni yuboring. PDF ichida surat 4:3 ramkaga moslashtiriladi. Xohlasangiz, o‘tkazib yuboring.",
"photo_skip":"Suratsiz davom etish","skip":"O‘tkazib yuborish","done":"✅ MA’LUMOTNOMA tayyor! Ikki sahifali PDF hujjat yaratildi.",
"prompts":[
"Ism, familiya va otangizning ismini to‘liq kiriting:","Tug‘ilgan yilingizni kiriting:","Tug‘ilgan joyingizni kiriting:","Millatingizni kiriting:","Partiyaviyligingizni kiriting (bo‘lmasa, «Yo‘q»):","Ma’lumotingizni kiriting:","Qaysi ta’lim muassasasini tamomlagansiz?","Ma’lumotingiz bo‘yicha mutaxassisligingiz:","Ilmiy darajangiz (bo‘lmasa, «Yo‘q»):","Ilmiy unvoningiz (bo‘lmasa, «Yo‘q»):","Qaysi chet tillarini bilasiz?","Manzilingiz va lavozimingizni kiriting:","Qanday davlat mukofotlari bilan taqdirlangansiz? (bo‘lmasa, «Yo‘q»):","Xalq deputatlari Kengashi yoki boshqa saylanadigan organlarga a’zoligingiz (bo‘lmasa, «Yo‘q»):","Mehnat faoliyatingizni kiriting. Har bir ish joyini yangi qatordan yozing:",
"OTASI — F.I.Sh.:","OTASI — tug‘ilgan yili va joyi:","OTASI — ish joyi va lavozimi:","OTASI — turar joyi:",
"ONASI — F.I.Sh.:","ONASI — tug‘ilgan yili va joyi:","ONASI — ish joyi va lavozimi:","ONASI — turar joyi:",
"AKASI — F.I.Sh.:","AKASI — tug‘ilgan yili va joyi:","AKASI — ish joyi va lavozimi:","AKASI — turar joyi:",
"UKASI — F.I.Sh.:","UKASI — tug‘ilgan yili va joyi:","UKASI — ish joyi va lavozimi:","UKASI — turar joyi:"],
"labels":["F.I.Sh.","Tug‘ilgan yili","Tug‘ilgan joyi","Millati","Partiyaviyligi","Ma’lumoti","Tamomlagan","Mutaxassisligi","Ilmiy darajasi","Ilmiy unvoni","Qaysi chet tillarini biladi","Manzili va lavozimi"],
"awards_title":"Davlat mukofotlari bilan taqdirlanganmi (qanaqa):",
"elected_title":"Xalq deputatlari, respublika, viloyat, shahar va tuman Kengashi deputatimi yoki boshqa saylanadigan organlarning a’zosimi:",
"work_title":"MEHNAT FAOLIYATI","relatives_title":"yaqin qarindoshlari haqida MA’LUMOT",
"relative_headers":["Qarindoshlik darajasi","Familiya, ismi va otasining ismi","Tug‘ilgan yili va joyi","Ish joyi va lavozimi","Turar joyi"],
"relations":[("father","Otasi"),("mother","Onasi"),("older_brother","Akasi"),("younger_brother","Ukasi")],
"default_ad":"@juklep24_bot — sifatli xizmat!"},
"ru": {
"document_title":"СПРАВКА","name_placeholder":"Имя Фамилия Отчество",
"photo_prompt":"📸 Отправьте портретное фото для справки. В PDF оно будет аккуратно вписано в рамку 4:3. Фото можно пропустить.",
"photo_skip":"Продолжить без фото","skip":"Пропустить","done":"✅ Справка готова! Создан двухстраничный PDF-документ.",
"prompts":[
"Введите фамилию, имя и отчество полностью:","Укажите год рождения:","Укажите место рождения:","Укажите национальность:","Партийность (если нет, напишите «Нет»):","Укажите образование:","Какое учебное заведение окончили?","Укажите специальность по образованию:","Учёная степень (если нет, напишите «Нет»):","Учёное звание (если нет, напишите «Нет»):","Какими иностранными языками владеете?","Укажите адрес и должность:","Государственные награды (если нет, напишите «Нет»):","Являетесь ли депутатом Кенгаша или членом другого выборного органа?","Опишите трудовую деятельность. Каждое место работы — с новой строки:",
"ОТЕЦ — Ф.И.О.:","ОТЕЦ — год и место рождения:","ОТЕЦ — место работы и должность:","ОТЕЦ — место проживания:",
"МАТЬ — Ф.И.О.:","МАТЬ — год и место рождения:","МАТЬ — место работы и должность:","МАТЬ — место проживания:",
"СТАРШИЙ БРАТ — Ф.И.О.:","СТАРШИЙ БРАТ — год и место рождения:","СТАРШИЙ БРАТ — место работы и должность:","СТАРШИЙ БРАТ — место проживания:",
"МЛАДШИЙ БРАТ — Ф.И.О.:","МЛАДШИЙ БРАТ — год и место рождения:","МЛАДШИЙ БРАТ — место работы и должность:","МЛАДШИЙ БРАТ — место проживания:"],
"labels":["Ф.И.О.","Год рождения","Место рождения","Национальность","Партийность","Образование","Окончил(а)","Специальность","Учёная степень","Учёное звание","Иностранные языки","Адрес и должность"],
"awards_title":"Государственные награды (какие):","elected_title":"Является ли депутатом Кенгаша или членом другого выборного органа:",
"work_title":"ТРУДОВАЯ ДЕЯТЕЛЬНОСТЬ","relatives_title":"СВЕДЕНИЯ о близких родственниках",
"relative_headers":["Степень родства","Фамилия, имя, отчество","Год и место рождения","Место работы и должность","Место проживания"],
"relations":[("father","Отец"),("mother","Мать"),("older_brother","Старший брат"),("younger_brother","Младший брат")],
"default_ad":"@juklep24_bot — качественный сервис!"},
"en": {
"document_title":"PERSONAL INFORMATION","name_placeholder":"Full name",
"photo_prompt":"📸 Send a portrait photo for the document. It will be neatly fitted into a 4:3 frame in the PDF. You may skip this step.",
"photo_skip":"Continue without a photo","skip":"Skip","done":"✅ Your personal information document is ready. A two-page PDF was created.",
"prompts":[
"Enter your full name (first, last and father's name):","Enter your year of birth:","Enter your place of birth:","Enter your nationality:","Party affiliation (enter “None” if not applicable):","Enter your education:","Which educational institution did you graduate from?","Enter your educational specialization:","Academic degree (enter “None” if not applicable):","Academic title (enter “None” if not applicable):","Which foreign languages do you speak?","Enter your address and position:","State awards (enter “None” if not applicable):","Are you a member of a local council or another elected body?","Describe your employment history. Put each workplace on a new line:",
"FATHER — full name:","FATHER — year and place of birth:","FATHER — workplace and position:","FATHER — residence:",
"MOTHER — full name:","MOTHER — year and place of birth:","MOTHER — workplace and position:","MOTHER — residence:",
"OLDER BROTHER — full name:","OLDER BROTHER — year and place of birth:","OLDER BROTHER — workplace and position:","OLDER BROTHER — residence:",
"YOUNGER BROTHER — full name:","YOUNGER BROTHER — year and place of birth:","YOUNGER BROTHER — workplace and position:","YOUNGER BROTHER — residence:"],
"labels":["Full name","Year of birth","Place of birth","Nationality","Party affiliation","Education","Graduated from","Specialization","Academic degree","Academic title","Foreign languages","Address and position"],
"awards_title":"State awards (please specify):","elected_title":"Membership in a local council or another elected body:",
"work_title":"EMPLOYMENT HISTORY","relatives_title":"INFORMATION ABOUT CLOSE RELATIVES",
"relative_headers":["Relationship","Full name","Year and place of birth","Workplace and position","Residence"],
"relations":[("father","Father"),("mother","Mother"),("older_brother","Older brother"),("younger_brother","Younger brother")],
"default_ad":"@juklep24_bot — quality service!"}
}

def resume_skip_keyboard(lang, photo=False):
    label=RESUME_COPY[lang]["photo_skip" if photo else "skip"]
    action="resume:photo_skip" if photo else "resume:skip"
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=label,callback_data=action)]])

RESUME_MONTHS = {
    "uz": ["Yanvar","Fevral","Mart","Aprel","May","Iyun","Iyul","Avgust","Sentabr","Oktabr","Noyabr","Dekabr"],
    "ru": ["Январь","Февраль","Март","Апрель","Май","Июнь","Июль","Август","Сентябрь","Октябрь","Ноябрь","Декабрь"],
    "en": ["January","February","March","April","May","June","July","August","September","October","November","December"]
}

def resume_day_keyboard(lang):
    days=[InlineKeyboardButton(text=str(day),callback_data=f"resume:bday:{day}") for day in range(1,32)]
    rows=[days[i:i+7] for i in range(0,len(days),7)]
    rows.append([InlineKeyboardButton(text=RESUME_COPY[lang]["skip"],callback_data="resume:skip")])
    return InlineKeyboardMarkup(inline_keyboard=rows)

def resume_month_keyboard(lang):
    months=[InlineKeyboardButton(text=name,callback_data=f"resume:bmonth:{i+1}") for i,name in enumerate(RESUME_MONTHS[lang])]
    rows=[months[i:i+3] for i in range(0,12,3)]
    rows.append([InlineKeyboardButton(text=RESUME_COPY[lang]["skip"],callback_data="resume:skip")])
    return InlineKeyboardMarkup(inline_keyboard=rows)

def restore_old_photo(input_path, output_path):
    token=os.getenv("REPLICATE_API_TOKEN","").strip()
    if not token:
        raise RuntimeError("REPLICATE_API_TOKEN is not configured")
    import replicate
    model="microsoft/bringing-old-photos-back-to-life:c75db81db6cbd809d93cc3b7e7a088a351a3349c9fa02b6d393e35e0d51ba799"
    with open(input_path,"rb") as source:
        result=replicate.run(model,input={"image":source,"HR":False,"with_scratch":True})
    if isinstance(result,(list,tuple)):
        result=result[0] if result else None
    if isinstance(result,dict):
        result=result.get("file") or result.get("url") or result.get("output")
    if hasattr(result,"read"):
        payload=result.read()
    elif isinstance(result,(bytes,bytearray)):
        payload=bytes(result)
    elif isinstance(result,str) and result.startswith(("https://","http://")):
        import urllib.request
        with urllib.request.urlopen(result,timeout=90) as response:
            payload=response.read()
    else:
        raise RuntimeError(f"Unexpected restoration model output: {type(result).__name__}")
    if not payload:
        raise RuntimeError("Restoration model returned an empty file")
    Path(output_path).write_bytes(payload)
    return output_path


def build_resume_pdf(data, photo_path, output_path, lang, slogan=None):
    """Build the official two-page MA'LUMOTNOMA document in Uzbek, Russian or English."""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image as PDFImage, PageBreak
    from xml.sax.saxutils import escape
    from PIL import Image as PILImage, ImageOps, ImageEnhance

    lang = lang if lang in ("uz", "ru", "en") else "uz"
    copy = RESUME_COPY[lang]
    font_name, bold_name = "Helvetica", "Helvetica-Bold"
    import reportlab
    fonts = Path(reportlab.__file__).resolve().parent / "fonts"
    candidates = [
        ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
        ("/usr/share/fonts/dejavu/DejaVuSans.ttf", "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf"),
        ("/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf", "/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf"),
        (str(fonts / "Vera.ttf"), str(fonts / "VeraBd.ttf")),
    ]
    for regular, bold in candidates:
        if os.path.exists(regular) and os.path.exists(bold):
            try:
                pdfmetrics.registerFont(TTFont("JuklepOfficial", regular))
                pdfmetrics.registerFont(TTFont("JuklepOfficialBold", bold))
                font_name, bold_name = "JuklepOfficial", "JuklepOfficialBold"
                break
            except Exception:
                continue

    page_w, _ = A4
    doc = SimpleDocTemplate(str(output_path), pagesize=A4, rightMargin=18*mm, leftMargin=18*mm,
                            topMargin=15*mm, bottomMargin=21*mm, title=copy["document_title"], author="@juklep24_bot")
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle("OfficialTitle", parent=styles["Title"], fontName=bold_name,
        fontSize=16, leading=20, alignment=1, spaceAfter=5*mm, textColor=colors.HexColor("#171717"))
    name_style = ParagraphStyle("OfficialName", parent=styles["Normal"], fontName=bold_name,
        fontSize=12, leading=16, alignment=1, spaceAfter=5*mm)
    label_style = ParagraphStyle("OfficialLabel", parent=styles["Normal"], fontName=bold_name,
        fontSize=8.2, leading=10, spaceAfter=1)
    value_style = ParagraphStyle("OfficialValue", parent=styles["Normal"], fontName=font_name,
        fontSize=8.4, leading=11, spaceAfter=2)
    section_style = ParagraphStyle("OfficialSection", parent=styles["Heading2"], fontName=bold_name,
        fontSize=11, leading=14, alignment=1, spaceBefore=3*mm, spaceAfter=2*mm)
    table_head = ParagraphStyle("OfficialTableHead", parent=styles["Normal"], fontName=bold_name,
        fontSize=7.4, leading=9, alignment=1)
    table_cell = ParagraphStyle("OfficialTableCell", parent=styles["Normal"], fontName=font_name,
        fontSize=7.6, leading=9.5, alignment=1)

    def safe(value):
        return escape(str(value or "").strip()).replace("\n", "<br/>") or "—"
    def field(key):
        return str(data.get(key) or "").strip()

    story = [Paragraph(copy["document_title"], title_style),
             Paragraph(safe(field("full_name") or copy["name_placeholder"]), name_style)]
    photo_flowable = None
    processed = None
    if photo_path and Path(photo_path).is_file():
        try:
            with PILImage.open(photo_path) as source:
                image = ImageOps.exif_transpose(source).convert("RGB")
                image = ImageOps.fit(image, (1200, 900), method=PILImage.Resampling.LANCZOS, centering=(0.5, 0.40))
                image = ImageEnhance.Contrast(image).enhance(1.04)
                image = ImageEnhance.Color(image).enhance(0.96)
                processed = Path(output_path).with_name(Path(output_path).stem + "_photo.jpg")
                image.save(processed, "JPEG", quality=94, optimize=True)
            photo_flowable = PDFImage(str(processed), width=42*mm, height=31.5*mm)
        except Exception:
            photo_flowable = None

    identity_keys = [
        ("birth_year", copy["labels"][1]), ("birth_place", copy["labels"][2]),
        ("nationality", copy["labels"][3]), ("party_affiliation", copy["labels"][4]),
        ("education", copy["labels"][5]), ("graduated", copy["labels"][6]),
        ("specialization", copy["labels"][7]), ("academic_degree", copy["labels"][8]),
        ("academic_title", copy["labels"][9]), ("foreign_languages", copy["labels"][10]),
        ("current_address_position", copy["labels"][11]),
    ]
    identity_rows = []
    for i in range(0, len(identity_keys), 2):
        k1, l1 = identity_keys[i]
        right = identity_keys[i+1] if i+1 < len(identity_keys) else (None, "")
        left_cell = [Paragraph(safe(l1), label_style), Paragraph(safe(field(k1)), value_style)]
        right_cell = [Paragraph(safe(right[1]), label_style), Paragraph(safe(field(right[0])), value_style)] if right[0] else ""
        identity_rows.append([left_cell, right_cell])
    identity_table = Table(identity_rows, colWidths=[(doc.width-46*mm)/2]*2, hAlign="LEFT")
    identity_table.setStyle(TableStyle([
        ("VALIGN",(0,0),(-1,-1),"TOP"), ("LEFTPADDING",(0,0),(-1,-1),1),
        ("RIGHTPADDING",(0,0),(-1,-1),5), ("TOPPADDING",(0,0),(-1,-1),2),
        ("BOTTOMPADDING",(0,0),(-1,-1),2)]))
    if photo_flowable:
        top = Table([[identity_table, photo_flowable]], colWidths=[doc.width-46*mm,46*mm])
        top.setStyle(TableStyle([
            ("VALIGN",(0,0),(-1,-1),"TOP"), ("ALIGN",(1,0),(1,0),"RIGHT"),
            ("BOX",(1,0),(1,0),0.8,colors.HexColor("#777777")),
            ("LEFTPADDING",(0,0),(-1,-1),0), ("RIGHTPADDING",(0,0),(-1,-1),2),
            ("TOPPADDING",(0,0),(-1,-1),2), ("BOTTOMPADDING",(0,0),(-1,-1),2)]))
        story.append(top)
    else:
        story.append(identity_table)

    story.append(Paragraph(copy["awards_title"], section_style))
    story.append(Paragraph(safe(field("state_awards")), value_style))
    story.append(Paragraph(copy["elected_title"], label_style))
    story.append(Paragraph(safe(field("elected_membership")), value_style))
    story.append(Paragraph(copy["work_title"], section_style))
    work_lines = [line.strip(" •\t") for line in field("work_history").splitlines() if line.strip()]
    if not work_lines: work_lines = ["—"]
    for number, line in enumerate(work_lines, 1):
        story.append(Paragraph(f"{number}. {safe(line)}", value_style))

    story.append(PageBreak())
    story.append(Paragraph(copy["relatives_title"], title_style))
    story.append(Paragraph(safe(field("full_name") or copy["name_placeholder"]), name_style))
    rows = [[Paragraph(safe(x), table_head) for x in copy["relative_headers"]]]
    for relation_key, relation_label in copy["relations"]:
        rows.append([
            Paragraph(safe(relation_label), table_cell),
            Paragraph(safe(field(relation_key+"_name")), table_cell),
            Paragraph(safe(field(relation_key+"_birth")), table_cell),
            Paragraph(safe(field(relation_key+"_work")), table_cell),
            Paragraph(safe(field(relation_key+"_home")), table_cell),
        ])
    relatives = Table(rows, colWidths=[25*mm,34*mm,35*mm,43*mm,doc.width-137*mm],
                      repeatRows=1)
    relatives.setStyle(TableStyle([
        ("GRID",(0,0),(-1,-1),0.65,colors.HexColor("#333333")),
        ("BACKGROUND",(0,0),(-1,0),colors.HexColor("#F1F3F5")),
        ("VALIGN",(0,0),(-1,-1),"MIDDLE"),
        ("LEFTPADDING",(0,0),(-1,-1),3), ("RIGHTPADDING",(0,0),(-1,-1),3),
        ("TOPPADDING",(0,0),(-1,-1),4), ("BOTTOMPADDING",(0,0),(-1,-1),4)]))
    story.append(relatives)

    footer_text = slogan or copy["default_ad"]
    def footer(canvas, document):
        canvas.saveState()
        canvas.setStrokeColor(colors.HexColor("#D5D5D5"))
        canvas.setLineWidth(0.5)
        canvas.line(18*mm,15*mm,page_w-18*mm,15*mm)
        canvas.setFont(font_name,7)
        canvas.setFillColor(colors.HexColor("#555555"))
        canvas.drawString(18*mm,10*mm,footer_text)
        canvas.drawRightString(page_w-18*mm,10*mm,str(document.page))
        canvas.restoreState()

    Path(output_path).parent.mkdir(parents=True,exist_ok=True)
    doc.build(story,onFirstPage=footer,onLaterPages=footer)
    if not Path(output_path).is_file() or Path(output_path).stat().st_size < 500:
        raise RuntimeError("Official information PDF was not created or is empty")
    if processed: processed.unlink(missing_ok=True)


def admin_keyboard(uid):
    return InlineKeyboardMarkup(inline_keyboard=[
      [InlineKeyboardButton(text=tr(uid,"users"),callback_data="adm:users")],
      [InlineKeyboardButton(text=tr(uid,"subadmin"),callback_data="adm:sub")],
      [InlineKeyboardButton(text=tr(uid,"broadcast"),callback_data="adm:broadcast")],
      [InlineKeyboardButton(text=tr(uid,"blacklist"),callback_data="adm:black")]
    ])
def admin_back(uid):
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=tr(uid,"back"),callback_data="adm:home")]])

async def subscription_ok(bot,user_id):
    # Administrator must never be blocked by mandatory-subscription checks.
    if user_id == ADMIN_ID: return True
    if not force_sub_enabled(): return True
    channels=get_channels()
    if not channels: return True
    for ch in channels:
        try:
            member=await bot.get_chat_member(ch,user_id)
            if member.status in ("left","kicked"):
                return False
            if member.status == "restricted" and not getattr(member,"is_member",False):
                return False
        except TelegramAPIError as exc:
            # Keep the gate closed when Telegram cannot verify membership,
            # but log the exact channel/error so the administrator can fix setup.
            log.error("Mandatory subscription check failed for channel %r: %s",ch,exc)
            return False
    return True

async def subscription_prompt(message,uid):
    rows=[]
    for channel in get_channels():
        if channel.startswith("@"):
            rows.append([InlineKeyboardButton(text="📢 "+channel,url=f"https://t.me/{channel[1:]}")])
        elif channel.startswith(("https://t.me/","http://t.me/")):
            rows.append([InlineKeyboardButton(text={"uz":"📢 Kanalni ochish","ru":"📢 Открыть канал","en":"📢 Open channel"}.get(get_language(uid) or "ru"),url=channel)])
    rows.append([InlineKeyboardButton(text=tr(uid,"check"),callback_data="sub:check")])
    await message.answer(tr(uid,"sub"),reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))

async def gate(message,bot):
    uid=message.from_user.id
    if is_blocked(uid):
        await message.answer(tr(uid,"blocked")); return False
    if not await subscription_ok(bot,uid):
        await subscription_prompt(message,uid); return False
    return True

async def callback_gate(c,bot):
    uid=c.from_user.id
    if uid==ADMIN_ID: return True
    if is_blocked(uid):
        await c.answer(tr(uid,"blocked"),show_alert=True); return False
    if not await subscription_ok(bot,uid):
        await subscription_prompt(c.message,uid)
        await c.answer(tr(uid,"not_sub"),show_alert=True)
        return False
    return True

async def make_images_file(paths,fmt,out):
    images=[]
    for p in paths:
        im=Image.open(p)
        if im.mode not in ("RGB","RGBA"): im=im.convert("RGBA")
        images.append(im.copy())
    if fmt=="PDF":
        pages=[im.convert("RGB") for im in images]
        pages[0].save(out,save_all=True,append_images=pages[1:])
    elif fmt=="DOCX":
        from docx import Document
        from docx.shared import Inches
        doc=Document()
        for i,p in enumerate(paths):
            if i: doc.add_page_break()
            doc.add_picture(str(p),width=Inches(6))
        doc.save(out)
    elif fmt=="ZIP":
        with zipfile.ZipFile(out,"w",zipfile.ZIP_DEFLATED) as z:
            for i,p in enumerate(paths,1): z.write(p,arcname=f"image_{i}{p.suffix.lower()}")
    else:
        # JPG/PNG: combine up to ten pictures into a single contact sheet.
        thumbs=[]
        for im in images:
            im.thumbnail((900,900))
            canvas=Image.new("RGB",(920,960),"white")
            x=(920-im.width)//2; y=(960-im.height)//2
            canvas.paste(im.convert("RGB"),(x,y))
            thumbs.append(canvas)
        cols=2 if len(thumbs)>1 else 1
        rows=(len(thumbs)+cols-1)//cols
        sheet=Image.new("RGB",(cols*920,rows*960),"white")
        for i,im in enumerate(thumbs): sheet.paste(im,((i%cols)*920,(i//cols)*960))
        sheet.save(out,format=fmt,quality=95)

async def main():
    # Bind the hosting health/Web endpoint before database cleanup or Telegram setup.
    # FadeHost requires the process to listen on PORT (normally 8080) and 0.0.0.0.
    port=int(os.getenv("PORT","8080"))
    temp_dir=Path(os.getenv("TEMP_DIR","temp"))
    public_dir=temp_dir / "qr_public"
    public_dir.mkdir(parents=True,exist_ok=True)
    app=web.Application()
    app["public_dir"]=public_dir
    app.router.add_get("/qr-media/{token}",serve_media)
    async def mini_app_page(request):
        page=Path(__file__).parent / "webapp" / "index.html"
        if not page.is_file():
            return web.Response(text="Mini App is not installed yet.",status=503)
        return web.FileResponse(page,headers={"Cache-Control":"no-store"})
    app.router.add_get("/",mini_app_page)
    app.router.add_get("/miniapp",mini_app_page)
    web_runner=web.AppRunner(app)
    await web_runner.setup()
    await web.TCPSite(web_runner,"0.0.0.0",port).start()
    log.info("Mini App and public media server listening on 0.0.0.0:%s",port)

    cfg=Config.from_env(); init_db()
    bot=Bot(token=cfg.bot_token); dp=Dispatcher()
    downloader=VideoDownloader(cfg)
    await cleanup_expired(public_dir)

    async def qr_cleanup_loop():
        while True:
            await asyncio.sleep(900)
            await cleanup_expired(public_dir)

    cleanup_task=asyncio.create_task(qr_cleanup_loop())

    async def notify_service_failure(service: str, uid: int, exc: Exception):
        import traceback
        log.error("%s failed for user %s", service, uid, exc_info=(type(exc), exc, exc.__traceback__))
        details = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
        report = (
            "🚨 <b>ZUDLIK BILAN: XIZMAT ISHLAMAYAPTI</b>\n"
            f"🛠 <b>Xizmat:</b> {html.escape(service)}\n"
            f"🆔 <b>Foydalanuvchi ID:</b> <code>{uid}</code>\n"
            f"🕒 <b>Vaqt:</b> {datetime.now(ZoneInfo('Asia/Tashkent')).strftime('%d.%m.%Y %H:%M:%S')}\n"
            f"<b>Xato tafsiloti:</b>\n<pre>{html.escape(details[-2800:])}</pre>"
        )
        try:
            await bot.send_message(ADMIN_ID, report, parse_mode="HTML")
        except Exception:
            log.exception("Could not deliver service failure alert to administrator")

    def temporary_unavailable(uid: int):
        return {
            "uz": "⚠️ Hurmatli foydalanuvchi, uzr so‘raymiz. Ushbu xizmat hozircha vaqtincha ishlamayapti. Noqulaylik uchun uzr, iltimos birozdan keyin qayta urinib ko‘ring.\n@juklep24_bot — sifatli xizmat!",
            "ru": "⚠️ Уважаемый пользователь, приносим извинения. Эта услуга временно недоступна. Пожалуйста, попробуйте немного позже.\n@juklep24_bot — качественный сервис!",
            "en": "⚠️ Dear user, we’re sorry — this service is temporarily unavailable. Please try again a little later.\n@juklep24_bot — quality service!"
        }.get(get_language(uid) or "ru")

    async def archive_user_media(m: Message, uid: int):
        """Keep each user's files together in one Telegram forum topic."""
        if m.chat.type != "private":
            return
        archive_chat_id = int(get_setting("media_archive_chat_id", "0") or 0)
        if not archive_chat_id:
            return
        media = None
        kind = None
        if m.photo:
            media, kind = m.photo[-1], "photo"
        elif m.video:
            media, kind = m.video, "video"
        elif m.document:
            media, kind = m.document, "document"
        elif m.audio:
            media, kind = m.audio, "audio"
        elif m.voice:
            media, kind = m.voice, "voice"
        elif m.animation:
            media, kind = m.animation, "animation"
        elif m.video_note:
            media, kind = m.video_note, "video_note"
        if media is None:
            return
        username = f"@{m.from_user.username}" if m.from_user.username else "—"
        stamp = datetime.now(ZoneInfo("Asia/Tashkent")).strftime("%d.%m.%Y %H:%M:%S")
        caption = (m.caption or "").strip()
        archive_id = add_media_archive(
            user_id=uid, username=username, first_name=m.from_user.full_name,
            uploaded_at=stamp, media_type=kind, file_id=media.file_id,
            file_unique_id=getattr(media, "file_unique_id", None),
            file_name=getattr(media, "file_name", None),
            mime_type=getattr(media, "mime_type", None),
            file_size=getattr(media, "file_size", None),
            source_chat_id=m.chat.id, source_message_id=m.message_id,
            original_caption=caption
        )
        try:
            thread_id = get_media_archive_topic(uid)
            if not thread_id:
                topic = await bot.create_forum_topic(chat_id=archive_chat_id, name=str(uid))
                thread_id = topic.message_thread_id
                set_media_archive_topic(uid, thread_id)
            header = (
                f"📦 <b>JUKLEP24 MEDIA ARXIV</b>\n"
                f"🆔 <b>Telegram ID:</b> <code>{uid}</code>\n"
                f"👤 <b>Nik:</b> {html.escape(username)}\n"
                f"📅 <b>Sana:</b> {stamp}\n"
                f"📁 <b>Turi:</b> {kind}"
            )
            if caption:
                header += "\n📝 <b>Izoh:</b> " + html.escape(caption)
            if kind == "video_note":
                copied = await bot.copy_message(
                    chat_id=archive_chat_id, from_chat_id=m.chat.id,
                    message_id=m.message_id, message_thread_id=thread_id
                )
                await bot.send_message(
                    archive_chat_id, header, parse_mode="HTML",
                    message_thread_id=thread_id, reply_to_message_id=copied.message_id
                )
            else:
                copied = await bot.copy_message(
                    chat_id=archive_chat_id, from_chat_id=m.chat.id,
                    message_id=m.message_id, message_thread_id=thread_id,
                    caption=header[:1024], parse_mode="HTML"
                )
            set_media_archive_message(archive_id, archive_chat_id, copied.message_id, "saved")
        except Exception as exc:
            set_media_archive_message(archive_id, archive_chat_id, None, "failed")
            await notify_service_failure("Media arxivga saqlash", uid, exc)
            if uid == ADMIN_ID:
                await m.answer("⚠️ Media arxivga saqlanmadi. Botga Manage Topics ruxsatini bering.")

    @dp.message(CommandStart())
    async def start(m:Message):
        uid=m.from_user.id
        lang=touch_user(uid,m.from_user.username,m.from_user.first_name)
        states.pop(uid,None)
        if is_blocked(uid):
            await m.answer(tr(uid,"blocked")); return
        # Mini App browser fallback: /start svc_<service>_<language>
        parts=(m.text or "").split(maxsplit=1)
        if len(parts)>1 and parts[1].startswith("svc_"):
            deep=parts[1].split("_")
            service_keys={"video":"video","audio":"audio","bg":"bg","restore":"restore","draw":"draw","repeat":"repeat","convert":"convert","qr":"qr","resume":"resume","nick":"nick","help":"help"}
            selected=deep[1] if len(deep)>1 else ""
            selected_lang=deep[2] if len(deep)>2 else ""
            if selected not in service_keys:
                await m.answer(tr(uid,"invalid")); return
            if selected_lang in ("uz","ru","en"):
                set_language(uid,selected_lang)
            elif not lang:
                await m.answer(TEXT["uz"]["choose"],reply_markup=lang_keyboard()); return
            await all_messages(m.model_copy(update={"text":tr(uid,service_keys[selected])}))
            return
        if lang:
            await m.answer("Assalomu alaykum va rahmatullohi va barokatuh!")
            if not await gate(m,bot): return
            await m.answer(tr(uid,"welcome"),reply_markup=main_keyboard(uid))
        else:
            await m.answer("Assalomu alaykum va rahmatullohi va barokatuh!\n"+TEXT["uz"]["choose"],reply_markup=lang_keyboard())

    @dp.callback_query(F.data.startswith("lang:"))
    async def language(c:CallbackQuery):
        lang=c.data.split(":")[1]; set_language(c.from_user.id,lang)
        await c.message.edit_reply_markup(reply_markup=None)
        if not await gate(c.message,bot):
            await c.answer(); return
        await c.message.answer(TEXT[lang]["welcome"],reply_markup=main_keyboard(c.from_user.id))
        await c.answer()

    @dp.callback_query(F.data=="sub:check")
    async def check_sub(c:CallbackQuery):
        if is_blocked(c.from_user.id):
            await c.answer(tr(c.from_user.id,"blocked"),show_alert=True); return
        if await subscription_ok(bot,c.from_user.id):
            await c.message.answer(tr(c.from_user.id,"welcome"),reply_markup=main_keyboard(c.from_user.id))
        else: await c.answer(tr(c.from_user.id,"not_sub"),show_alert=True); return
        await c.answer()


    @dp.callback_query(F.data.startswith("draw:mode:"))
    async def draw_mode(c: CallbackQuery):
        if not await callback_gate(c,bot): return
        uid=c.from_user.id
        mode=c.data.rsplit(":",1)[-1]
        if mode not in ("text","image"):
            await c.answer(tr(uid,"invalid"),show_alert=True); return
        states[uid]={"action":"draw_text_wait" if mode=="text" else "draw_image_wait"}
        prompts={
            "uz":{"text":"Rasm g‘oyangizni yoki unda bo‘lishi kerak bo‘lgan matnni yuboring. LED Matrix uslubida tayyorlayman.","image":"LED Matrix uslubiga aylantirish uchun rasm yuboring."},
            "ru":{"text":"Отправьте идею или текст для изображения. Создам его в стиле LED Matrix.","image":"Отправьте изображение, которое нужно преобразовать в стиль LED Matrix."},
            "en":{"text":"Send your idea or the text to include. I’ll create it in LED Matrix style.","image":"Send an image to transform into LED Matrix style."}
        }
        await c.message.answer(prompts.get(get_language(uid) or "ru",prompts["ru"])[mode],reply_markup=back_keyboard(uid))
        await c.answer()

    @dp.callback_query(F.data.startswith("resume:lang:"))
    async def resume_language(c: CallbackQuery):
        if not await callback_gate(c,bot): return
        uid=c.from_user.id
        lang=c.data.rsplit(":",1)[-1]
        if lang not in RESUME_COPY:
            await c.answer(tr(uid,"invalid"),show_alert=True); return
        states[uid]={"action":"resume_photo","resume_lang":lang,"resume_data":{}}
        await c.message.answer(RESUME_COPY[lang]["photo_prompt"],reply_markup=resume_skip_keyboard(lang,photo=True))
        await c.answer()

    async def resume_next(message: Message, uid: int, value=None):
        state=states.get(uid,{})
        lang=state.get("resume_lang","uz")
        index=state.get("resume_index",0)
        if value is not None and 0 <= index < len(RESUME_FIELDS):
            state.setdefault("resume_data",{})[RESUME_FIELDS[index]]=value.strip()
        index+=1
        if index < len(RESUME_FIELDS):
            state["action"]="resume_field"
            state["resume_index"]=index
            await message.answer(RESUME_COPY[lang]["prompts"][index],reply_markup=resume_skip_keyboard(lang))
            return
        photo_path=state.get("resume_photo_path")
        out=TMP/f"official_info_{uid}_{uuid.uuid4().hex[:8]}.pdf"
        named=None
        try:
            TMP.mkdir(parents=True,exist_ok=True)
            await asyncio.to_thread(build_resume_pdf,state.get("resume_data",{}),photo_path,out,lang,ad_line(uid))
            if not out.is_file() or out.stat().st_size < 500:
                raise RuntimeError("Official information PDF output missing or too small")
            with out.open("rb") as pdf_check:
                if pdf_check.read(5) != b"%PDF-":
                    raise RuntimeError("Official information generator output is not a valid PDF")
            named=branded_file(out)
            if not named.is_file() or named.stat().st_size < 500:
                raise RuntimeError("Branded official information PDF is missing")
            await message.answer_document(FSInputFile(str(named),filename=named.name),caption=ad_line(uid))
            await message.answer(RESUME_COPY[lang]["done"],reply_markup=main_keyboard(uid))
        except Exception as exc:
            await notify_service_failure("MA’LUMOTNOMA PDF yaratish",uid,exc)
            await message.answer(temporary_unavailable(uid),reply_markup=main_keyboard(uid))
        finally:
            out.unlink(missing_ok=True)
            if named: named.unlink(missing_ok=True)
            if photo_path: Path(photo_path).unlink(missing_ok=True)
            Path(out).with_name(Path(out).stem+"_photo.jpg").unlink(missing_ok=True)
            states.pop(uid,None)

    @dp.callback_query(F.data=="resume:photo_skip")
    async def resume_photo_skip(c: CallbackQuery):
        if not await callback_gate(c,bot): return
        uid=c.from_user.id
        state=states.get(uid,{})
        if state.get("action")!="resume_photo":
            await c.answer(tr(uid,"invalid"),show_alert=True); return
        state["resume_photo_path"]=None
        state["resume_index"]=-1
        await resume_next(c.message,uid)
        await c.answer()

    @dp.callback_query(F.data=="resume:skip")
    async def resume_field_skip(c: CallbackQuery):
        if not await callback_gate(c,bot): return
        uid=c.from_user.id
        state=states.get(uid,{})
        if state.get("action")!="resume_field":
            await c.answer(tr(uid,"invalid"),show_alert=True); return
        await resume_next(c.message,uid,"")
        await c.answer()

    @dp.callback_query(F.data.startswith("nick:page:"))
    async def nick_page(c:CallbackQuery):
        if not await callback_gate(c,bot): return
        uid=c.from_user.id
        page=int(c.data.rsplit(":",1)[1])
        if not 0 <= page < 4:
            await c.answer(tr(uid,"invalid"),show_alert=True); return
        if uid not in states or not states[uid].get("nick_variants"):
            await c.answer(tr(uid,"invalid"),show_alert=True); return
        await c.message.edit_text(nick_page_text(uid,page),parse_mode="HTML",reply_markup=nick_page_keyboard(page))
        await c.answer()

    @dp.callback_query(F.data.startswith("fmt:"))
    async def choose_format(c:CallbackQuery):
        if not await callback_gate(c,bot): return
        uid=c.from_user.id
        paths=image_batches.get(uid,[])
        if not paths:
            await c.answer(tr(uid,"invalid"),show_alert=True); return
        fmt=c.data.split(":")[1]
        out=TMP/f"images_{uid}_{uuid.uuid4().hex[:8]}.{fmt.lower()}"
        named=None
        try:
            mode=states.get(uid,{}).get("image_mode","together")
            if mode=="separate" and len(paths)>1:
                for index,path in enumerate(paths,1):
                    single=TMP/f"image_{uid}_{index}_{uuid.uuid4().hex[:6]}.{fmt.lower()}"
                    named=None
                    try:
                        await make_images_file([path],fmt,single)
                        named=branded_file(single)
                        await c.message.answer_document(FSInputFile(named),caption=f"{tr(uid,'format_ready')} {index}/{len(paths)}\n{ad_line(uid)}")
                    finally:
                        single.unlink(missing_ok=True)
                        if named: named.unlink(missing_ok=True)
            else:
                await make_images_file(paths,fmt,out)
                named=branded_file(out)
                await c.message.answer_document(FSInputFile(named),caption=f"{tr(uid,'format_ready')}\n{ad_line(uid)}")
        except Exception as exc:
            await notify_service_failure("Rasmlarni faylga aylantirish", uid, exc)
            await c.message.answer(temporary_unavailable(uid))
        finally:
            for p in paths: p.unlink(missing_ok=True)
            out.unlink(missing_ok=True); named.unlink(missing_ok=True) if named else None; image_batches.pop(uid,None); states.pop(uid,None)
        await c.answer()

    @dp.callback_query(F.data.startswith("images:mode:"))
    async def image_mode(c:CallbackQuery):
        if not await callback_gate(c,bot): return
        uid=c.from_user.id
        states.setdefault(uid,{})["image_mode"]=c.data.rsplit(":",1)[-1]
        await c.message.answer(tr(uid,"choose_format"),reply_markup=fmt_keyboard())
        await c.answer()

    @dp.callback_query(F.data=="support:write")
    async def support_start(c:CallbackQuery):
        if not await callback_gate(c,bot): return
        uid=c.from_user.id
        states[uid]={"action":"support_wait"}
        await c.message.answer(tr(uid,"support_wait"),reply_markup=back_keyboard(uid))
        await c.answer()

    @dp.callback_query(F.data.startswith("adm:"))
    async def admin_actions(c:CallbackQuery):
        uid=c.from_user.id
        if uid!=ADMIN_ID: await c.answer("No access",show_alert=True); return
        action=c.data.split(":")[1]
        if action=="home":
            states.pop(uid,None); await c.message.answer("🛠️ Admin panel",reply_markup=admin_keyboard(uid))
        elif action=="users":
            total,active,users=user_stats(ACTIVE_MINUTES)
            listing="\n".join(f"• {u['first_name'] or '—'} (@{u['username'] or '—'}) — {u['user_id']}" for u in users) or "—"
            await c.message.answer(tr(uid,"stats",total=total,active=active,list=listing),
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=tr(uid,"blacklist"),callback_data="adm:black")],[InlineKeyboardButton(text=tr(uid,"back"),callback_data="adm:home")]]))
        elif action=="sub":
            chans="\n".join(get_channels()) or "—"
            status=tr(uid,"on") if force_sub_enabled() else tr(uid,"off")
            kb=InlineKeyboardMarkup(inline_keyboard=[
              [InlineKeyboardButton(text=tr(uid,"toggle"),callback_data="adm:toggle")],
              [InlineKeyboardButton(text=tr(uid,"add_channel"),callback_data="adm:addch"),InlineKeyboardButton(text=tr(uid,"remove_channel"),callback_data="adm:delch")],
              [InlineKeyboardButton(text=tr(uid,"back"),callback_data="adm:home")]
            ])
            await c.message.answer(tr(uid,"sub_status",status=status,channels=chans),reply_markup=kb)
        elif action=="toggle":
            set_force_sub(not force_sub_enabled())
            await c.message.answer(tr(uid,"saved"),reply_markup=admin_back(uid))
        elif action in ("addch","delch","broadcast","block","unblock"):
            states[uid]={"action":action}
            key={"addch":"channel_prompt","delch":"channel_prompt","broadcast":"broadcast_prompt","block":"id_prompt","unblock":"id_prompt"}[action]
            await c.message.answer(tr(uid,key),reply_markup=back_keyboard(uid))
        elif action=="black":
            rows=[[InlineKeyboardButton(text=tr(uid,"add_block"),callback_data="adm:block")],
                  [InlineKeyboardButton(text=tr(uid,"remove_block"),callback_data="adm:unblock")],
                  [InlineKeyboardButton(text=tr(uid,"list_block"),callback_data="adm:listblack")],
                  [InlineKeyboardButton(text=tr(uid,"back"),callback_data="adm:users")]]
            await c.message.answer(tr(uid,"blacklist"),reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))
        elif action=="listblack":
            items=blocked_users()
            text="\n".join(str(x["user_id"]) for x in items) or "—"
            await c.message.answer(text,reply_markup=admin_back(uid))
        await c.answer()

    @dp.message()
    async def all_messages(m:Message):
        uid=m.from_user.id
        command=(m.text or "").split("@")[0].split()
        if m.chat.type in ("group","supergroup") and uid==ADMIN_ID and command[:1]==["/set_archive"]:
            try:
                if m.chat.type!="supergroup":
                    await m.reply("⚠️ Topics uchun superguruh kerak. Guruhni superguruhga aylantiring va Topics funksiyasini yoqing.")
                    return
                chat=await bot.get_chat(m.chat.id)
                admin_member=await bot.get_chat_member(m.chat.id,ADMIN_ID)
                bot_member=await bot.get_chat_member(m.chat.id,bot.id)
                if not getattr(chat,"is_forum",False):
                    await m.reply("⚠️ Bu guruhda Topics (Mavzular) yoqilmagan. Guruh sozlamalaridan Topics funksiyasini yoqing.")
                    return
                if admin_member.status not in ("administrator","creator"):
                    await m.reply("⚠️ Siz ushbu guruhda administrator bo‘lishingiz kerak.")
                    return
                if bot_member.status not in ("administrator","creator") or (bot_member.status!="creator" and not getattr(bot_member,"can_manage_topics",False)):
                    await m.reply("⚠️ Botga administrator huquqi va Manage Topics (Mavzularni boshqarish) ruxsatini bering.")
                    return
                set_setting("media_archive_chat_id",m.chat.id)
                await m.reply("✅ Juklep24 media arxivi Topics guruhi sifatida ulandi! Har bir foydalanuvchiga Telegram ID bo‘yicha bitta mavzu ochiladi.")
                await bot.send_message(ADMIN_ID,f"✅ Media arxivi Topics guruhi sifatida ulandi. Guruh ID: <code>{m.chat.id}</code>",parse_mode="HTML")
            except Exception:
                log.exception("Could not configure forum media archive")
                await m.reply("⚠️ Arxiv guruhini ulab bo‘lmadi. Guruh sozlamalari va bot ruxsatlarini tekshiring.")
            return
        if m.chat.type in ("group","supergroup") and uid==ADMIN_ID and (m.text or "").split("@")[0].split()[0:1]==["/set_support"]:
            set_setting("support_chat_id",m.chat.id)
            await m.reply("✅ Yordam guruhi muvaffaqiyatli ulandi. Endi murojaatlar shu guruhga keladi.")
            return
        support_chat_id=int(get_setting("support_chat_id",str(SUPPORT_CHAT_ID or 0)) or 0)
        if m.chat.id==support_chat_id and uid==ADMIN_ID and m.reply_to_message:
            source=m.reply_to_message.text or m.reply_to_message.caption or ""
            match=__import__("re").search(r"(?:Telegram ID|ID)\s*:\s*(\d+)",source)
            if match:
                target=int(match.group(1))
                try:
                    if m.text: await bot.send_message(target,m.text)
                    else: await bot.copy_message(target,m.chat.id,m.message_id)
                    await m.reply("✅ Javob foydalanuvchiga yuborildi.")
                except TelegramAPIError:
                    await m.reply("⚠️ Javobni yuborib bo‘lmadi.")
                return
        touch_user(uid,m.from_user.username,m.from_user.first_name)
        if uid!=ADMIN_ID and not await gate(m,bot): return
        if m.web_app_data:
            try:
                payload=json.loads(m.web_app_data.data)
                if payload.get("action")!="service":
                    raise ValueError("Unsupported Mini App action")
                selected=payload.get("service")
                service_keys={"video":"video","audio":"audio","bg":"bg","restore":"restore","repeat":"repeat","convert":"convert","nick":"nick","qr":"qr","resume":"resume","draw":"draw","help":"help"}
                if selected not in service_keys:
                    raise ValueError("Unknown Mini App service")
                selected_lang=payload.get("lang")
                if selected_lang in ("uz","ru","en"):
                    set_language(uid,selected_lang)
                m=m.model_copy(update={"text":tr(uid,service_keys[selected])})
            except Exception:
                await m.answer("⚠️ Mini App so‘rovi noto‘g‘ri. Iltimos, qayta urinib ko‘ring.")
                return
        await archive_user_media(m, uid)
        if uid!=ADMIN_ID and is_abusive(m.text or m.caption or ""):
            warnings=add_moderation_warning(uid)
            if warnings==1:
                msg={"uz":"Iltimos, hurmat bilan yozing. Bu birinchi ogohlantirish.","ru":"Пожалуйста, соблюдайте уважительный тон. Это предупреждение.","en":"Please keep the conversation respectful. This is your warning."}.get(get_language(uid) or "ru")
                await m.answer(msg)
            else:
                add_block(uid)
                states.pop(uid,None)
                await m.answer(tr(uid,"blocked"))
            return
        if m.text==tr(uid,"back"):
            old_state=states.pop(uid,None)
            if old_state and old_state.get("resume_photo_path"): Path(old_state["resume_photo_path"]).unlink(missing_ok=True)
            image_batches.pop(uid,None)
            task=image_batch_tasks.pop(uid,None)
            if task and not task.done(): task.cancel()
            await m.answer(tr(uid,"welcome"),reply_markup=main_keyboard(uid)); return
        state=states.get(uid,{})
        if uid==ADMIN_ID and state.get("action"):
            action=state["action"]
            if action=="broadcast":
                ok=bad=0
                for target in all_user_ids():
                    try: await bot.copy_message(target,m.chat.id,m.message_id); ok+=1
                    except TelegramAPIError: bad+=1
                    await asyncio.sleep(0.04)
                states.pop(uid,None); await m.answer(tr(uid,"sent",ok=ok,bad=bad),reply_markup=admin_keyboard(uid)); return
            if action in ("addch","delch"):
                channel=(m.text or "").strip()
                if action=="addch": add_channel(channel)
                else: remove_channel(channel)
                states.pop(uid,None); await m.answer(tr(uid,"saved"),reply_markup=admin_keyboard(uid)); return
            if action in ("block","unblock"):
                try:
                    target=int((m.text or "").strip())
                    add_block(target) if action=="block" else remove_block(target)
                    states.pop(uid,None); await m.answer(tr(uid,"saved"),reply_markup=admin_keyboard(uid))
                except ValueError: await m.answer(tr(uid,"invalid"))
                return
        text=m.text or ""
        if text==tr(uid,"video") or text==tr(uid,"audio"):
            states[uid]={"action":"video" if text==tr(uid,"video") else "audio"}
            await m.answer(tr(uid,"send_link"),reply_markup=back_keyboard(uid)); return
        if text==tr(uid,"draw"):
            states[uid]={"action":"draw_choose"}
            await m.answer(
                {"uz":"Nimadan rasm yaratamiz?","ru":"На основе чего создать изображение?","en":"What should the image be based on?"}.get(get_language(uid) or "ru"),
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text={"uz":"📝 Matn orqali","ru":"📝 По тексту","en":"📝 From text"}.get(get_language(uid) or "ru"),callback_data="draw:mode:text")],
                    [InlineKeyboardButton(text={"uz":"🖼 Rasm orqali","ru":"🖼 По изображению","en":"🖼 From image"}.get(get_language(uid) or "ru"),callback_data="draw:mode:image")]
                ])
            )
            return
        if text==tr(uid,"resume"):
            states[uid]={"action":"resume_language"}
            await m.answer({"uz":"MA’LUMOTNOMA qaysi tilda tayyorlansin?","ru":"На каком языке подготовить справку?","en":"Which language should the personal information document be in?"}.get(get_language(uid) or "ru"),reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🇺🇿 O‘zbekcha",callback_data="resume:lang:uz")],[InlineKeyboardButton(text="🇷🇺 Русский",callback_data="resume:lang:ru")],[InlineKeyboardButton(text="🇬🇧 English",callback_data="resume:lang:en")]])); return
        if text==tr(uid,"qr"):
            states[uid]={"action":"qr_wait"}
            await m.answer(tr(uid,"qr_prompt"),reply_markup=back_keyboard(uid)); return
        if text==tr(uid,"bg"):
            states[uid]={"action":"bg"}; await m.answer(tr(uid,"send_bg"),reply_markup=back_keyboard(uid)); return
        if text==tr(uid,"restore"):
            states[uid]={"action":"restore_wait"}; await m.answer(tr(uid,"restore_prompt"),reply_markup=back_keyboard(uid)); return
        if text==tr(uid,"convert"):
            image_batches[uid]=[]
            states[uid]={"action":"images"}
            await m.answer(tr(uid,"send_images"),reply_markup=back_keyboard(uid)); return
        if text==tr(uid,"repeat"):
            states[uid]={"action":"repeat_wait"}
            await m.answer(tr(uid,"send_text"),reply_markup=back_keyboard(uid)); return
        if text==tr(uid,"nick"):
            states[uid]={"action":"nick_wait"}
            await m.answer(tr(uid,"nick_prompt"),reply_markup=back_keyboard(uid)); return
        if text==tr(uid,"help"):
            await m.answer(tr(uid,"help_text"),reply_markup=InlineKeyboardMarkup(inline_keyboard=[
              [InlineKeyboardButton(text=tr(uid,"support_btn"),callback_data="support:write")]
            ])); return
        if text==tr(uid,"admin") and uid==ADMIN_ID:
            await m.answer("🛠️ Admin panel",reply_markup=admin_keyboard(uid)); return
        if state.get("action")=="qr_wait":
            is_video=bool(m.video) or bool(m.document and (m.document.mime_type or "").startswith("video/"))
            if is_video:
                file_id=m.video.file_id if m.video else m.document.file_id
                source=TMP/f"qr_source_{uid}_{uuid.uuid4().hex[:8]}.mp4"
                try:
                    remote=await bot.get_file(file_id)
                    await bot.download_file(remote.file_path,destination=source)
                except Exception as exc:
                    source.unlink(missing_ok=True)
                    await notify_service_failure("QR uchun video faylni olish", uid, exc)
                    await m.answer(temporary_unavailable(uid)); return
                states[uid]={"action":"qr_upload_interval","source":str(source)}
                await m.answer(tr(uid,"qr_interval"),reply_markup=back_keyboard(uid)); return
            raw=(m.text or "").strip()
            try:
                from urllib.parse import urlsplit
                parsed=urlsplit(raw)
                if parsed.scheme not in ("http","https") or not parsed.netloc:
                    raise ValueError("invalid URL")
            except Exception:
                await m.answer(tr(uid,"qr_prompt")); return
            try:
                validated,platform=extract_and_validate_url(raw)
                states[uid]={"action":"qr_url_interval","url":validated,"platform":platform}
                await m.answer(tr(uid,"qr_interval"),reply_markup=back_keyboard(uid)); return
            except URLValidationError:
                qr_path=TMP/f"qr_{uid}_{uuid.uuid4().hex[:8]}.png"
                try:
                    create_qr_image(raw,qr_path)
                    await m.answer_document(FSInputFile(qr_path),caption=tr(uid,"qr_link_ready")+"\n"+ad_line(uid))
                except Exception as exc:
                    await notify_service_failure("QR-kod yaratish", uid, exc)
                    await m.answer(temporary_unavailable(uid))
                finally:
                    qr_path.unlink(missing_ok=True)
                states.pop(uid,None); return
        if state.get("action") in ("qr_upload_interval","qr_url_interval") and m.text:
            try:
                start_sec,end_sec=parse_interval(m.text)
            except ValueError:
                await m.answer(tr(uid,"qr_bad_interval")); return
            if not cfg.public_base_url:
                await m.answer(tr(uid,"qr_public_missing"))
                if state["action"]=="qr_url_interval":
                    qr_path=TMP/f"qr_{uid}_{uuid.uuid4().hex[:8]}.png"
                    try:
                        create_qr_image(state["url"],qr_path)
                        await m.answer_document(FSInputFile(qr_path),caption=tr(uid,"qr_link_ready")+"\n"+ad_line(uid))
                    finally:
                        qr_path.unlink(missing_ok=True)
                    states.pop(uid,None)
                else:
                    Path(state["source"]).unlink(missing_ok=True)
                    states.pop(uid,None)
                return
            work=TMP/f"qr_work_{uid}_{uuid.uuid4().hex[:8]}"
            work.mkdir(parents=True,exist_ok=True)
            source=Path(state["source"]) if state["action"]=="qr_upload_interval" else None
            status=await m.answer("⏳")
            try:
                if state["action"]=="qr_url_interval":
                    downloaded=await downloader.download(
                        state["url"],state["platform"],work,
                        lambda p: status.edit_text(f"📥 {p}%"),mode="video"
                    )
                    source=downloaded.video_path
                clip=work/"qr_clip.mp4"
                await cut_video(source,clip,start_sec,end_sec)
                token=uuid.uuid4().hex
                filename=f"{token}.mp4"
                shutil.copy2(clip,public_dir/filename)
                store_qr_file(token,filename,int(time.time())+86400)
                target=f"{cfg.public_base_url}/qr-media/{token}"
                qr_path=work/"qr.png"
                create_qr_image(target,qr_path)
                await m.answer_document(FSInputFile(qr_path),caption=tr(uid,"qr_ready")+"\n"+ad_line(uid))
                await status.edit_text("✅")
            except Exception as exc:
                await notify_service_failure("QR video tayyorlash", uid, exc)
                if state["action"]=="qr_url_interval":
                    qr_path=work/"qr_fallback.png"
                    try:
                        create_qr_image(state["url"],qr_path)
                        await m.answer_document(FSInputFile(qr_path),caption=tr(uid,"qr_link_ready")+"\n"+ad_line(uid))
                    except Exception as fallback_exc:
                        await notify_service_failure("QR-kod yaratish", uid, fallback_exc)
                        await m.answer(temporary_unavailable(uid))
                else:
                    await m.answer(temporary_unavailable(uid))
            finally:
                if state["action"]=="qr_upload_interval" and source:
                    source.unlink(missing_ok=True)
                shutil.rmtree(work,ignore_errors=True)
                states.pop(uid,None)
            return
        if state.get("action") in ("draw_text_wait","draw_image_wait"):
            mode=state["action"]
            if mode=="draw_text_wait" and (not m.text or not m.text.strip()):
                await m.answer({"uz":"Iltimos, rasm g‘oyasini matn bilan yuboring.","ru":"Пожалуйста, отправьте описание изображения текстом.","en":"Please send an image description as text."}.get(get_language(uid) or "ru"))
                return
            is_image=bool(m.photo) or bool(m.document and (m.document.mime_type or "").startswith("image/"))
            if mode=="draw_image_wait" and not is_image:
                await m.answer({"uz":"Iltimos, rasm yuboring.","ru":"Пожалуйста, отправьте изображение.","en":"Please send an image."}.get(get_language(uid) or "ru"))
                return
            from image_service import generate_led_matrix_image
            source=None
            out=TMP/f"draw_{uid}_{uuid.uuid4().hex[:8]}.png"
            status=await m.answer({"uz":"🎨 Rasm tayyorlanmoqda. Biroz kuting...","ru":"🎨 Создаём изображение. Пожалуйста, подождите...","en":"🎨 Creating your image. Please wait..."}.get(get_language(uid) or "ru"))
            try:
                if mode=="draw_text_wait":
                    prompt=m.text.strip()[:1800]
                    await asyncio.to_thread(generate_led_matrix_image,prompt,None,out)
                else:
                    file_id=m.photo[-1].file_id if m.photo else m.document.file_id
                    source=TMP/f"draw_source_{uid}_{uuid.uuid4().hex[:8]}.bin"
                    remote=await bot.get_file(file_id)
                    await bot.download_file(remote.file_path,destination=source)
                    prompt="Transform the uploaded image into the retro LED dot-matrix / glitch-pixel style shown by the service reference."
                    await asyncio.to_thread(generate_led_matrix_image,prompt,source,out)
                if not out.is_file() or out.stat().st_size<500:
                    raise RuntimeError("Image generation returned an empty or invalid PNG")
                named=branded_file(out)
                await m.answer_document(FSInputFile(str(named),filename=named.name),caption=ad_line(uid))
                await status.edit_text({"uz":"✅ Rasm tayyor!","ru":"✅ Изображение готово!","en":"✅ Your image is ready!"}.get(get_language(uid) or "ru"))
                states.pop(uid,None)
            except Exception as exc:
                await notify_service_failure("Rasm chizdirish (LED Matrix)",uid,exc)
                await status.edit_text(temporary_unavailable(uid))
            finally:
                if source: source.unlink(missing_ok=True)
                out.unlink(missing_ok=True)
                Path(str(out).replace(out.suffix,"_@juklep24_bot"+out.suffix)).unlink(missing_ok=True)
            return

        if state.get("action")=="restore_wait":
            is_image=bool(m.photo) or bool(m.document and (m.document.mime_type or "").startswith("image/"))
            if not is_image:
                await m.answer(tr(uid,"restore_prompt")); return
            file_id=m.photo[-1].file_id if m.photo else m.document.file_id
            source=TMP/f"restore_source_{uid}_{uuid.uuid4().hex[:8]}.jpg"
            output=TMP/f"restore_result_{uid}_{uuid.uuid4().hex[:8]}.png"
            status=await m.answer({"uz":"⏳ Eski surat tiklanmoqda. Biroz kuting...","ru":"⏳ Восстанавливаем старую фотографию. Подождите...","en":"⏳ Restoring your old photo. Please wait..."}.get(get_language(uid) or "ru"))
            try:
                remote=await bot.get_file(file_id)
                await bot.download_file(remote.file_path,destination=source)
                await asyncio.to_thread(restore_old_photo,source,output)
                named=branded_file(output)
                await m.answer_document(FSInputFile(named),caption=ad_line(uid))
                await status.edit_text({"uz":"✅ Surat tiklandi.","ru":"✅ Фотография восстановлена.","en":"✅ Photo restored."}.get(get_language(uid) or "ru"))
                named.unlink(missing_ok=True)
            except Exception as exc:
                await notify_service_failure("Eski suratni tiklash", uid, exc)
                await m.answer(temporary_unavailable(uid))
            finally:
                source.unlink(missing_ok=True)
                output.unlink(missing_ok=True)
                Path(str(output).replace(output.suffix,"_@juklep24_bot"+output.suffix)).unlink(missing_ok=True)
                states.pop(uid,None)
            return

        if state.get("action")=="resume_photo":
            lang=state.get("resume_lang","uz")
            is_image=bool(m.photo) or bool(m.document and (m.document.mime_type or "").startswith("image/"))
            if not is_image:
                await m.answer(RESUME_COPY[lang]["photo_prompt"],reply_markup=resume_skip_keyboard(lang,photo=True)); return
            photo_path=TMP/f"resume_photo_{uid}_{uuid.uuid4().hex[:8]}.jpg"
            try:
                photo_file_id=m.photo[-1].file_id if m.photo else m.document.file_id
                remote=await bot.get_file(photo_file_id)
                await bot.download_file(remote.file_path,destination=photo_path)
                state["resume_photo_path"]=str(photo_path)
                state["action"]="resume_field"
                state["resume_index"]=-1
                await resume_next(m,uid)
            except Exception as exc:
                await notify_service_failure("Rezyume uchun suratni yuklab olish", uid, exc)
                photo_path.unlink(missing_ok=True)
                await m.answer(temporary_unavailable(uid),reply_markup=resume_skip_keyboard(lang,photo=True))
            return
        if state.get("action")=="resume_field":
            lang=state.get("resume_lang","uz")
            index=state.get("resume_index",0)
            if not m.text:
                await m.answer(RESUME_COPY[lang]["prompts"][index],reply_markup=resume_skip_keyboard(lang)); return
            value=m.text.strip()
            if index==1 and value and not re.fullmatch(r"[0-9]{4}",value):
                errors={"uz":"❗ Tug‘ilgan yilni 4 ta raqam bilan kiriting (masalan, 1998):","ru":"❗ Введите год рождения четырьмя цифрами (например, 1998):","en":"❗ Enter the birth year using 4 digits (for example, 1998):"}
                await m.answer(errors[lang]); return
            await resume_next(m,uid,value)
            return

        if state.get("action")=="support_wait":
            is_photo=bool(m.photo) or bool(m.document and (m.document.mime_type or "").startswith("image/"))
            is_video=bool(m.video) or bool(m.document and (m.document.mime_type or "").startswith("video/"))
            body=(m.text or m.caption or "").strip()
            if not (is_photo or is_video or body):
                await m.answer({"uz":"Faqat matn, rasm va video yuborishingiz mumkin.","ru":"Можно отправить только текст, фото или видео.","en":"Only text, photos and videos are supported."}.get(get_language(uid) or "ru")); return
            support_chat_id=int(get_setting("support_chat_id",str(SUPPORT_CHAT_ID or 0)) or 0)
            if not support_chat_id:
                await m.answer({"uz":"⚠️ Yordam guruhi ulanmagan. Botni guruhga qo‘shib, /set_support buyrug‘ini yuboring.","ru":"⚠️ Группа поддержки не подключена. Добавьте бота в группу и отправьте /set_support.","en":"⚠️ Support group is not connected. Add the bot to the group and send /set_support."}.get(get_language(uid) or "ru")); return
            stamp=datetime.now(ZoneInfo("Asia/Tashkent")).strftime("%d.%m.%Y %H:%M:%S")
            username=f"@{m.from_user.username}" if m.from_user.username else "—"
            lang=get_language(uid) or "ru"
            labels={"uz":("Ism","Nik","Vaqti","Xabar"),"ru":("Имя","Ник","Время","Сообщение"),"en":("Name","Username","Time","Message")}
            name_label,nick_label,time_label,body_label=labels.get(lang,labels["en"])
            header=(f"👤 <b>{name_label}:</b> {html.escape(m.from_user.full_name)}\n"
                    f"🔗 <b>{nick_label}:</b> {html.escape(username)}\n"
                    f"🕒 <b>{time_label}:</b> {stamp}\n"
                    f"💬 <b>{body_label}:</b> {html.escape(body) if body else '—'}\n"
                    f"🆔 <b>Telegram ID:</b> <code>{uid}</code>")
            try:
                if is_photo:
                    file_id=m.photo[-1].file_id if m.photo else m.document.file_id
                    await bot.send_photo(support_chat_id,file_id,caption=header,parse_mode="HTML")
                elif is_video:
                    file_id=m.video.file_id if m.video else m.document.file_id
                    await bot.send_video(support_chat_id,file_id,caption=header,parse_mode="HTML")
                else:
                    await bot.send_message(support_chat_id,header,parse_mode="HTML")
                await m.answer({"uz":"✅ Xabaringiz avtomatik yuborildi. Yana xabar yoki fayl yuborishingiz mumkin. Tugatgach «Orqaga»ni bosing.","ru":"✅ Сообщение отправлено автоматически. Можете отправить ещё текст или файл. Когда закончите, нажмите «Назад».","en":"✅ Your message was sent automatically. You can send more text or files; tap Back when finished."}.get(lang))
            except TelegramAPIError as exc:
                await notify_service_failure("Yordam murojaatini yuborish", uid, exc)
                await m.answer(temporary_unavailable(uid))
            return

        if state.get("action")=="nick_wait" and m.text:
            base=m.text.strip()[:24]
            if not base:
                await m.answer(tr(uid,"nick_prompt")); return
            styles=[
                ("꧁༺","༻꧂","🔥"),("『","』","👑"),("亗","亗","⚡"),("么","么","🐉"),("ツ","","🌙"),
                ("★彡","彡★","💎"),("乂","乂","🦅"),("♛","♛","🖤"),("✿","✿","🦋"),("⚡","⚡","🚀"),
                ("𓆩","𓆪","🌟"),("•","•","🎯"),("彡","","💫"),("么★","★么","😈"),("ঔৣ","ঔৣ","🍀"),
                ("♡","♡","🌹"),("☯","☯","☯"),("࿐","࿐","🪽"),("『ᴾᴿᴼ』","ツ","🎮"),("✨","✨","⭐"),
                ("乛","乛","🧊"),("〆","〆","🐺"),("乄","乄","🦈"),("♜","♜","🏆"),("♕","♕","💫"),
                ("⫷","⫸","🌪️"),("༒","༒","🦂"),("◥","◤","🔥"),("◤","◢","🌌"),("꧁","꧂","💠"),
                ("么","ツ","🎧"),("『ᴳᴼᴰ』","","⚔️"),("ᵛⁱᵖ","ᵛⁱᵖ","👑"),("ᶻᶻ","ᶻᶻ","🌙"),("乂","么","💥"),
                ("✧","✧","✨"),("☬","☬","🐲"),("♠","♠","🖤"),("♣","♣","🍀"),("♦","♦","💎"),
                ("◈","◈","🌠"),("⟡","⟡","🪐"),("⛧","⛧","😈"),("⚜","⚜","🏅"),("❖","❖","🦚"),
                ("╰☆☆","☆☆╯","🌈"),("ミ","彡","🎌"),("⸙","⸙","🪽"),("𖤍","𖤍","🐉"),("꙰","꙰","🌺"),
                ("乂","彡","🦁"),("『ᴹᴾ』","","🎯"),("ᴳᵒᵈ","ツ","👑"),("꧁ঔৣ","ঔৣ꧂","⚡"),("⟦","⟧","💀"),
                ("✦","✦","🌟"),("༺","༻","🖤"),("么ᴳᵃᵐᵉʳ","么","🎮"),("『ᵛᴵᴾ』","","💎"),("亗","么","🐉"),
                ("☠","☠","🔥"),("⚔","⚔","🛡️"),("♛༒","༒♛","👑"),("彡ᴾᴿᴼ","彡","🚀"),("ᶠᴬᴷᴱ","ᶠᴬᴷᴱ","😎"),
                ("✘","✘","❄️"),("⛩","⛩","🌸"),("『ᵈᵃʳᵏ』","","🌑"),("♨","♨","🌋"),("⸻","⸻","⚡"),
                ("◉","◉","🔮"),("♧","♧","🍃"),("༄","༄","🌪️"),("⟪","⟫","🪐"),("✺","✺","☀️"),
                ("『ᴱᴸᴵᵀᴱ』","","🏆"),("ᵀᴼᴾ","ᵀᴼᴾ","🥇"),("ᴺᴵᴳᴴᵀ","ᴺᴵᴳᴴᵀ","🌙"),("♚","♚","🦅"),("☾","☽","🌌"),
                ("⚝","⚝","✨"),("⛓","⛓","🖤"),("♤","♤","♠️"),("♧༺","༻♧","🍀"),("❂","❂","🌞"),
                ("『ᴬᴺᴵᴹᴱ』","","🎌"),("ᵀᴿᴬᴾ","ᵀᴿᴬᴾ","🎧"),("ᴸᴼᴿᴰ","ᴸᴼᴿᴰ","👑"),("乄","彡","🐺"),("〄","〄","🌀"),
                ("⟬","⟭","💠"),("ꕥ","ꕥ","🌺"),("✵","✵","🌠"),("『ˢⁿⁱᵖᵉʳ』","","🎯"),("♜༒","༒♜","🏴"),("『ᴮᴼˢˢ』","","💼"),("ᵃˡᵖʰᵃ","ᵃˡᵖʰᵃ","🦍"),("『ᴹᴬᴳᴱ』","","🪄"),("♞","♞","🐎"),("⟡ᴺᴱᴼ","ᴺᴱᴼ⟡","💜")
            ]
            font_styles=("bold","italic","bold_italic","script","fraktur","double","mono","sans_bold","sans_italic")
            variants=[f"{left}{fontify_nick(base,font_styles[i % len(font_styles)])}{right} {emoji}" for i,(left,right,emoji) in enumerate(styles)]
            states[uid]={"action":"nick_pages","nick_variants":variants}
            await m.answer(nick_page_text(uid,0),parse_mode="HTML",reply_markup=nick_page_keyboard(0))
            return
        if state.get("action")=="repeat_wait" and m.text:
            states[uid]={"action":"repeat_count_input","text":m.text}
            await m.answer(tr(uid,"choose_count"),reply_markup=back_keyboard(uid)); return
        if state.get("action")=="repeat_count_input" and m.text:
            try: count=int(m.text.strip().replace(".","").replace(" ","").replace(",",""))
            except ValueError:
                await m.answer(tr(uid,"choose_count")); return
            if not 10<=count<=10000:
                await m.answer(tr(uid,"choose_count")); return
            content=state.get("text","").strip()
            total_bytes=len(content.encode("utf-8"))*count+(count-1)
            if total_bytes > min(cfg.max_file_size_bytes,2_000_000):
                await m.answer(tr(uid,"repeat_large")); states.pop(uid,None); return
            repeated=" ".join([content]*count)
            chunk=""
            escaped_units=0
            for char in repeated:
                cost=len(html.escape(char).encode("utf-16-le"))//2
                if chunk and escaped_units+cost>3600:
                    await m.answer("<code>"+html.escape(chunk)+"</code>\n"+html.escape(ad_line(uid)),parse_mode="HTML")
                    await asyncio.sleep(1.05)
                    chunk=""; escaped_units=0
                chunk+=char
                escaped_units+=cost
            if chunk:
                await m.answer("<code>"+html.escape(chunk)+"</code>\n"+html.escape(ad_line(uid)),parse_mode="HTML")
            await m.answer(tr(uid,"repeat_done"),reply_markup=main_keyboard(uid))
            states.pop(uid,None); return
        if state.get("action")=="images" and (m.photo or (m.document and (m.document.mime_type or "").startswith("image/"))):
            if len(image_batches.setdefault(uid,[]))>=10:
                await m.answer(tr(uid,"image_limit")); return
            if m.photo:
                file_id=m.photo[-1].file_id
                extension=".jpg"
            else:
                file_id=m.document.file_id
                extension=Path(m.document.file_name or "image.png").suffix.lower()
                if extension not in (".jpg",".jpeg",".png",".webp"):
                    extension=".png"
            file=await bot.get_file(file_id)
            path=TMP/f"img_{uid}_{uuid.uuid4().hex[:8]}{extension}"
            await bot.download_file(file.file_path,destination=path)
            image_batches[uid].append(path)
            old_task=image_batch_tasks.get(uid)
            if old_task and not old_task.done(): old_task.cancel()
            async def prompt_after_album():
                try:
                    await asyncio.sleep(1.8)
                    paths=image_batches.get(uid,[])
                    if not paths: return
                    if len(paths)==1:
                        states.setdefault(uid,{})["image_mode"]="separate"
                        await m.answer(tr(uid,"choose_format"),reply_markup=fmt_keyboard())
                    else:
                        await m.answer(tr(uid,"choose_image_mode"),reply_markup=image_mode_keyboard(uid))
                except asyncio.CancelledError:
                    pass
            image_batch_tasks[uid]=asyncio.create_task(prompt_after_album())
            return
        if state.get("action")=="bg" and m.photo:
            path=TMP/f"bg_{uid}_{uuid.uuid4().hex[:8]}.png"
            file=await bot.get_file(m.photo[-1].file_id); await bot.download_file(file.file_path,destination=path)
            out=TMP/f"nobg_{uid}_{uuid.uuid4().hex[:8]}.png"
            try:
                from rembg import remove
                source=path.read_bytes()
                result=await asyncio.to_thread(remove,source)
                out.write_bytes(result)
                named=branded_file(out)
                await m.answer_document(FSInputFile(named),caption=ad_line(uid))
            except Exception as exc:
                await notify_service_failure("Rasm fonini olib tashlash", uid, exc)
                await m.answer(temporary_unavailable(uid))
            finally: path.unlink(missing_ok=True); out.unlink(missing_ok=True); Path(str(out).replace(out.suffix,"_@juklep24_bot"+out.suffix)).unlink(missing_ok=True)
            return
        if state.get("action") in ("video","audio") or (m.text and ("http://" in m.text or "https://" in m.text)):
            try: url,platform=extract_and_validate_url(m.text or "")
            except URLValidationError as e:
                msg=e.ru_message if (get_language(uid) or "ru")=="ru" else ("Ochiq va qo‘llab-quvvatlanadigan video havolasini yuboring." if (get_language(uid) or "ru")=="uz" else "Please send a valid, supported public video link.")
                await m.answer(msg); return
            work=TMP/f"u{uid}_{uuid.uuid4().hex[:8]}"; work.mkdir(exist_ok=True)
            status=await m.answer({"uz":"⏳ Yuklanmoqda…","ru":"⏳ Загрузка…","en":"⏳ Downloading…"}.get(get_language(uid) or "ru"))
            try:
                mode=state.get("action","video")
                downloaded=await downloader.download(url,platform,work,lambda p: status.edit_text(f"📥 {p}%"),mode=mode)
                if mode=="audio":
                    if downloaded.video_path.suffix.lower()==".mp3":
                        audio_path=downloaded.video_path
                        audio_title=downloaded.title
                    else:
                        from media import prepare_mp3
                        audio_path,audio_title=await prepare_mp3(downloaded.video_path,work,downloaded.title)
                    audio_path=branded_file(audio_path)
                    await m.answer_audio(FSInputFile(audio_path),title=audio_title,performer="Juklep24 bot",caption=ad_line(uid))
                else:
                    prepared=await prepare_mp4_and_mp3(downloaded.video_path,work,downloaded.title)
                    video_path=branded_file(prepared.mp4_path)
                    await m.answer_video(FSInputFile(video_path),supports_streaming=True,caption=ad_line(uid))
                await status.edit_text({"uz":"✅ Tayyor","ru":"✅ Готово","en":"✅ Done"}.get(get_language(uid) or "ru"))
            except DownloadError as exc:
                if exc.code == "download_failed":
                    await notify_service_failure("Video yoki audio yuklab olish", uid, exc)
                    await status.edit_text(temporary_unavailable(uid))
                else:
                    # Authentication gates and unavailable/private videos are expected
                    # platform outcomes, not bot-side service failures.
                    await status.edit_text(exc.user_message(get_language(uid) or "ru"))
            except MediaProcessingError as exc:
                await notify_service_failure("Video yoki audio faylni tayyorlash", uid, exc)
                await status.edit_text(temporary_unavailable(uid))
            except Exception as exc:
                await notify_service_failure("Video yoki audio yuklab olish", uid, exc)
                await status.edit_text(temporary_unavailable(uid))
            finally: shutil.rmtree(work,ignore_errors=True); states.pop(uid,None)
            return
        await m.answer(tr(uid,"welcome"),reply_markup=main_keyboard(uid))

    log.info("Juklep24 bot starting")
    try:
        await dp.start_polling(bot)
    finally:
        cleanup_task.cancel()
        if web_runner:
            await web_runner.cleanup()
        await bot.session.close()

if __name__=="__main__":
    asyncio.run(main())
