"""The few sentences code writes to the user, in the language the user wrote in (en, az or ru).

The model writes most replies itself; these are the ones code builds: a plan that failed, and the note
added when a block had to go somewhere else than asked. Live: an Azerbaijani message got
"No free 120 min for 'Football'..." back in English.
"""

import re
from datetime import date, datetime

CYRILLIC = re.compile(r"[а-яё]", re.IGNORECASE)
# ə is only Azerbaijani; the words catch messages typed without it ("sabah axsam futbol").
# Case-sensitive letters: with IGNORECASE Python matches "ı" to the "i" in "Friday".
AZERBAIJANI = re.compile(
    r"(?-i:[əƏğĞı])|\b(bu ?gün|sabah|axşam|axsam|səhər|seher|günorta|gunorta|istəyirəm|isteyirem|saat"
    r"|həftə|hefte|üçün|ucun|mənim|menim|xahiş|zəhmət)\b",
    re.IGNORECASE,
)


NAMES = {"en": "English", "az": "Azerbaijani", "ru": "Russian"}


def detect(message: str) -> str:
    if CYRILLIC.search(message):
        return "ru"
    if AZERBAIJANI.search(message):
        return "az"
    return "en"


WEEKDAYS = {
    "en": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"],
    "az": ["bazar ertəsi", "çərşənbə axşamı", "çərşənbə", "cümə axşamı", "cümə", "şənbə", "bazar"],
    "ru": ["понедельник", "вторник", "среда", "четверг", "пятница", "суббота", "воскресенье"],
}
# Russian needs "в среду" (accusative) after "в"
WEEKDAYS_RU_ON = [
    "в понедельник",
    "во вторник",
    "в среду",
    "в четверг",
    "в пятницу",
    "в субботу",
    "в воскресенье",
]
MONTHS = {
    "en": ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
    "az": [
        "yanvar",
        "fevral",
        "mart",
        "aprel",
        "may",
        "iyun",
        "iyul",
        "avqust",
        "sentyabr",
        "oktyabr",
        "noyabr",
        "dekabr",
    ],
    "ru": [
        "января",
        "февраля",
        "марта",
        "апреля",
        "мая",
        "июня",
        "июля",
        "августа",
        "сентября",
        "октября",
        "ноября",
        "декабря",
    ],
}
PARTS = {
    "en": {"morning": "in the morning", "afternoon": "in the afternoon", "evening": "in the evening"},
    "az": {"morning": "səhər", "afternoon": "günorta", "evening": "axşam"},
    "ru": {"morning": "утром", "afternoon": "днём", "evening": "вечером"},
}

TEXT = {
    "failed": {
        "en": "I couldn't find a schedule that fits all your constraints. "
        "Could you free up some time or relax a deadline?",
        "az": "Bütün şərtlərə uyğun cədvəl tapa bilmədim. "
        "Bir az vaxt boşalda və ya son tarixi dəyişə bilərsən?",
        "ru": "Не получилось составить расписание со всеми условиями. "
        "Можешь освободить немного времени или сдвинуть дедлайн?",
    },
    "deadline": {
        "en": "There isn't enough free time for '{title}' before its deadline. "
        "Could you free up some time before then, or move the deadline?",
        "az": "'{title}' üçün son tarixə qədər kifayət qədər boş vaxt yoxdur. "
        "O vaxta qədər bir az vaxt boşalda və ya son tarixi dəyişə bilərsən?",
        "ru": "До дедлайна для '{title}' не хватает свободного времени. "
        "Можешь освободить время раньше или сдвинуть дедлайн?",
    },
    "fixed": {
        "en": "'{title}' is a fixed event, so I can't change it. I can plan around it instead.",
        "az": "'{title}' sabit hadisədir, onu dəyişə bilmərəm. Amma onun ətrafında planlaya bilərəm.",
        "ru": "'{title}' — фиксированное событие, его нельзя менять. Но я могу спланировать вокруг него.",
    },
    "no_room": {
        "en": "I couldn't find {minutes} free minutes for '{title}' {where}.{free} "
        "Could you free up some time or pick another day?",
        "az": "'{title}' üçün {where} {minutes} dəqiqəlik boş vaxt tapmadım.{free} "
        "Bir az vaxt boşalda və ya başqa gün seçə bilərsən?",
        "ru": "Не нашёл {minutes} свободных минут для '{title}' {where}.{free} "
        "Можешь освободить время или выбрать другой день?",
    },
    "free": {
        "en": " Free that day: {free}.",
        "az": " O gün boş vaxt: {free}.",
        "ru": " Свободно в этот день: {free}.",
    },
    "no_free": {"en": "none", "az": "yoxdur", "ru": "нет"},
    "this_week": {"en": "this week", "az": "bu həftə", "ru": "на этой неделе"},
    "relaxed_reply": {
        "en": "Here's a plan, but not everything fit where you asked: each block's reason says where it went "
        "instead.",
        "az": "Plan hazırdır, amma hər şey istədiyin vaxta sığmadı: "
        "hər blokun izahında hara qoyulduğu yazılıb.",
        "ru": "План готов, но не всё поместилось туда, куда ты просил: в пояснении к каждому блоку сказано, "
        "куда он попал.",
    },
    "as_asked": {"en": "As you asked.", "az": "İstədiyin kimi.", "ru": "Как ты просил."},
    # The plain reason for a task block whose own reason had to go (live: "As you asked." on blocks the user
    # never asked for, from "plan my open tasks").
    "planned_free": {
        "en": "Planned in your free time.",
        "az": "Boş vaxtına planladım.",
        "ru": "Поставил в твоё свободное время.",
    },
    "short_before_deadline": {
        "en": "Only {fits} of the {need} min '{title}' needs fit before its deadline ({due}). "
        "Could you free up some time before then, or move the deadline?",
        "az": "'{title}' üçün lazım olan {need} dəqiqədən son tarixə ({due}) qədər yalnız {fits} dəqiqə "
        "sığır. O vaxta qədər bir az vaxt boşalda və ya son tarixi dəyişə bilərsən?",
        "ru": "Из {need} минут, нужных для '{title}', до дедлайна ({due}) помещается только {fits}. "
        "Можешь освободить время раньше или сдвинуть дедлайн?",
    },
    "already_planned": {
        "en": "'{title}' already has all its time in your calendar, so there's nothing to add.",
        "az": "'{title}' üçün lazım olan bütün vaxt artıq təqvimindədir, əlavə etməyə ehtiyac yoxdur.",
        "ru": "У '{title}' уже есть всё нужное время в календаре, добавлять нечего.",
    },
    "all_planned": {
        "en": "Your open tasks already have all their time in your calendar, so there's nothing to add.",
        "az": "Açıq tapşırıqların üçün lazım olan bütün vaxt artıq təqvimindədir, "
        "əlavə etməyə bir şey yoxdur.",
        "ru": "У твоих открытых задач уже есть всё нужное время в календаре, добавлять нечего.",
    },
    # The Planner changed nothing but its reply said it did (live: "I have kept tomorrow very light").
    "nothing_changed": {
        "en": "I didn't change your calendar this time. "
        "Tell me which blocks to move or remove and I'll do it.",
        "az": "Bu dəfə təqvimində heç nə dəyişmədim. Hansı blokları köçürüm və ya silim, de, edim.",
        "ru": "В этот раз я ничего не менял в календаре. "
        "Скажи, какие блоки перенести или убрать, и я сделаю.",
    },
    "weekly": {"en": " (every week)", "az": " (hər həftə)", "ru": " (каждую неделю)"},
    "no_resize": {
        "en": "I can't make '{title}' {minutes} min long: the next event starts too soon.",
        "az": "'{title}' blokunu {minutes} dəqiqə edə bilmirəm: növbəti hadisə çox tez başlayır.",
        "ru": "Не могу сделать '{title}' длиной {minutes} минут: следующее событие начинается слишком рано.",
    },
    # Router replies that promised calendar changes no plan made (live: "...yer ayırdım" for a reflection).
    "noted": {
        "en": "Got it, I'll keep that in mind for your next plans.",
        "az": "Aydındır, növbəti planlarda bunu nəzərə alacağam.",
        "ru": "Понял, учту это в следующих планах.",
    },
    "done": {"en": "Done: {items}.", "az": "Hazırdır: {items}.", "ru": "Готово: {items}."},
    "removed": {"en": "{title} removed", "az": "{title} silindi", "ru": "{title} удалено"},
    "new_block": {"en": "New block", "az": "Yeni blok", "ru": "Новый блок"},
    # The note _true_reason() adds; "{asked}" is e.g. "Friday evening".
    "was_full": {"en": "{asked} was full", "az": "{asked} dolu idi", "ru": "{asked} всё занято"},
    "week_full": {
        "en": "No {part} time was free this week",
        "az": "Bu həftə boş {part} vaxtı yox idi",
        "ru": "На этой неделе не было свободного времени {part}",
    },
    # Live: "Friday morning is outside your work hours" for a morning whose work hours were full.
    "outside_hours": {
        "en": "{asked} only had time outside your work hours",
        "az": "{asked} yalnız iş saatlarından kənarda boş idi",
        "ru": "{asked} было свободно только вне рабочих часов",
    },
    "relaxed": {
        "en": ", so I used the first free time that fits on {day}.",
        "az": ", ona görə {day} günü ilk uyğun boş vaxta qoydum.",
        "ru": ", поэтому я поставил на первое подходящее свободное время ({day}).",
    },
}


def t(key: str, lang: str, **values) -> str:
    texts = TEXT[key]
    return texts.get(lang, texts["en"]).format(**values)


def weekday(day: date, lang: str) -> str:
    return WEEKDAYS.get(lang, WEEKDAYS["en"])[day.weekday()]


def when_day(moment: datetime, lang: str) -> str:
    """ "Fri 25 Dec, 12:00" / "25 dekabr (cümə), 12:00" / "25 декабря (пятница), 12:00"."""
    day = moment.date()
    if lang in ("az", "ru"):
        return f"{day.day} {MONTHS[lang][day.month - 1]} ({weekday(day, lang)}), {moment:%H:%M}"
    return f"{moment:%a} {day.day} {MONTHS['en'][day.month - 1]}, {moment:%H:%M}"


def day_and_part(day: date | None, part: str, lang: str) -> str:
    """ "Friday evening" / "cümə axşam" / "пятница вечером": what the user asked for, for a note."""
    words = [weekday(day, lang)] if day else []
    if part in PARTS["en"]:
        words.append(part if lang == "en" else PARTS[lang][part])
    text = " ".join(words)
    return text[:1].upper() + text[1:]


def where(day: date | None, part: str, at: str | None, lang: str) -> str:
    """Where a block was asked for, for the "couldn't find time" reply: "on Tue 15 Dec in the evening"."""
    if day is None:
        text = t("this_week", lang)
    elif lang == "az":
        text = f"{day.day} {MONTHS['az'][day.month - 1]} ({weekday(day, 'az')})"
    elif lang == "ru":
        text = f"{WEEKDAYS_RU_ON[day.weekday()]}, {day.day} {MONTHS['ru'][day.month - 1]}"
    else:
        text = f"on {day:%a} {day.day} {MONTHS['en'][day.month - 1]}"
    if at:
        text += {"en": f" at {at}", "az": f" saat {at}-da", "ru": f" в {at}"}.get(lang, f" at {at}")
    elif part in PARTS["en"]:
        text += " " + PARTS.get(lang, PARTS["en"])[part]
    return text
