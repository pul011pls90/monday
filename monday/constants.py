"""Shared reference data: exams, session modes, statuses.

Labels are wrapped with lazy_gettext so they can be translated later.
"""
from flask_babel import lazy_gettext as _l

# Exam catalogue. min/max describe the score scale used for the
# predicted-score estimate on the home page.
EXAMS = {
    "ORT": {"label": "ОРТ", "country": _l("Кыргызстан"), "note": _l("математика и логика"), "min": 0, "max": 245},
    "ENT": {"label": "ЕНТ", "country": _l("Казахстан"), "note": _l("11 класс"), "min": 0, "max": 140},
    "EGE": {"label": "ЕГЭ", "country": _l("Россия"), "note": _l("база и профиль"), "min": 0, "max": 100},
    "OGE": {"label": "ОГЭ", "country": _l("Россия"), "note": _l("9 класс"), "min": 0, "max": 31},
    "SAT": {"label": "SAT", "country": _l("США"), "note": _l("на английском"), "min": 200, "max": 800},
    "CSCA": {"label": "CSCA", "country": _l("Китай"), "note": _l("английский или китайский"), "min": 0, "max": 100},
}
EXAM_CHOICES = list(EXAMS.keys())

# Session modes, ordered from shortest to longest. Colour keys map to CSS.
MODES = {
    "franklin": {"name": _l("Слабые темы"), "approx": 5, "time": _l("5–10 мин"), "desc": _l("5 задач с проверкой сразу"), "color": "green", "count": 5, "ready": True, "emoji": "🥪",
                 "points": [_l("5 вопросов"), _l("твои слабые темы"), _l("разная сложность"), _l("проверка сразу")]},
    "feynman": {"name": _l("Объясни сам"), "approx": 10, "time": _l("10–15 мин"), "desc": _l("4 задачи, решение своими словами"), "color": "yellow", "count": 4, "ready": True, "emoji": "☕",
                "points": [_l("4 вопроса"), _l("слабые темы"), _l("решение пишешь сам"), _l("на понимание")]},
    "tesla": {"name": _l("Графики"), "approx": 15, "time": _l("15 мин"), "desc": _l("двигай точки, меняй уравнения"), "color": "orange", "count": 0, "ready": False, "emoji": "⚡",
              "points": [_l("графики и уравнения"), _l("двигаешь точки"), _l("скоро")]},
    "darwin": {"name": _l("Работа над ошибками"), "approx": 20, "time": _l("15–20 мин"), "desc": _l("6 задач из журнала ошибок"), "color": "red", "count": 6, "ready": True, "emoji": "🚌",
               "points": [_l("6 вопросов"), _l("темы твоих ошибок"), _l("похожие задачи"), _l("проверка сразу")]},
    "einstein": {"name": _l("Сложные задачи"), "approx": 30, "time": _l("20–30 мин"), "desc": _l("5 трудных задач, два способа"), "color": "purple", "count": 5, "ready": True, "emoji": "📚",
                 "points": [_l("5 вопросов"), _l("только сложные"), _l("темы вперемешку"), _l("реши двумя способами")]},
    # built in «Своя сессия»: time, number of questions, difficulty and topics chosen by the student
    "custom": {"name": _l("Своя сессия"), "approx": 10, "time": _l("сколько захочешь"), "desc": _l("время, число вопросов и сложность — твои"), "color": "blue", "count": 10, "ready": True, "builder": True, "emoji": "⚙️"},
}

# Comfortable time for one question, by difficulty (seconds): drives the pace hint in «Своя сессия».
PACE = {1: 40, 2: 75, 3: 150}
SESSION_MINUTES = (5, 10, 15, 20, 30, 45)
SESSION_LEVELS = ("ladder", "easy", "medium", "hard", "mix")

WORK_KINDS = {
    "collection": _l("Сборник"),
    "homework": _l("Домашнее задание"),
    "monday": _l("Тест понедельника"),
}
WORK_CATEGORIES = {"full": _l("Полный вариант"), "thematic": _l("Тематический"), "olympiad": _l("Олимпиада"), "university": _l("Университет"),
                   "school": _l("Школа")}
# Olympiads are for everyone, whatever exam a student prepares for: not one of EXAMS, so it never reaches
# the exam pickers, and pack questions stay out of exam practice (see "bank" in packs.py).
OLYMPIAD_EXAM = "OLYMP"
# University courses work the same way: not school exams, so they live in their own collections and bank option.
UNIVERSITY_EXAM = "CALC1"
# School courses by grade (textbook topic tests), also outside the exam tracks.
SCHOOL_EXAMS = {"ALG8": _l("Алгебра 8"), "ALG10": _l("Алгебра 10–11")}
COLLECTION_EXAMS = (OLYMPIAD_EXAM, UNIVERSITY_EXAM, *SCHOOL_EXAMS)   # bank options fed by their own tests, not by exam practice
WORK_STATUSES = {"draft": _l("Черновик"), "pending": _l("На проверке"), "published": _l("Опубликовано"), "archived": _l("В архиве")}

# A collection (seen by every student of the exam) this big goes to the admin before students see it.
# Homework goes only to the teacher's own students and never needs approval.
BIG_TEST_QUESTIONS = 20

QUESTION_STATUSES = {"draft": _l("Черновик"), "pending": _l("На проверке"), "published": _l("Опубликован")}
DIFFICULTIES = {1: _l("Лёгкий"), 2: _l("Средний"), 3: _l("Сложный")}

MISTAKE_REASONS = {
    "careless": _l("Невнимательность"),
    "gap": _l("Пробел в теме"),
    "misread": _l("Не дочитал условие"),
    "time": _l("Не хватило времени"),
}

HOMEWORK_STATES = {
    "new": _l("Новое"),
    "in_progress": _l("В процессе"),
    "submitted": _l("Сдано"),
    "checked": _l("Проверено"),
    "overdue": _l("Просрочено"),
}

WEEKDAYS = [_l("Пн"), _l("Вт"), _l("Ср"), _l("Чт"), _l("Пт"), _l("Сб"), _l("Вс")]

# How a test looks and behaves for the student. Chosen by the teacher when creating a work;
# the default follows the exam. "grid" = one question per screen with a number grid to jump
# anywhere (like the Digital SAT / CSCA); "pages" = several questions per page with a bubble
# answer sheet (like ORT on paper).
TEST_FORMATS = {
    "plain": {"label": _l("Обычный"), "nav": "grid", "calculator": False, "modules": 1},
    "sat": {"label": "SAT", "nav": "grid", "calculator": True, "modules": 2},
    "ort": {"label": "ОРТ", "nav": "pages", "calculator": False, "modules": 1},
    "ent": {"label": "ЕНТ", "nav": "grid", "calculator": False, "modules": 1},
    "ege": {"label": "ЕГЭ", "nav": "grid", "calculator": False, "modules": 1},
    "oge": {"label": "ОГЭ", "nav": "grid", "calculator": False, "modules": 1},
    "csca": {"label": "CSCA", "nav": "grid", "calculator": True, "modules": 1},
    "uni": {"label": _l("Университет"), "nav": "grid", "calculator": False, "modules": 1},
}
FORMAT_FOR_EXAM = {"SAT": "sat", "ORT": "ort", "ENT": "ent", "EGE": "ege", "OGE": "oge", "CSCA": "csca", "CALC1": "uni"}
LATIN_FORMATS = ("sat", "csca", "uni")   # English tests letter their options A, B, C

REPORT_KINDS = {
    "answer": _l("Неверный ответ"),
    "typo": _l("Опечатка или ошибка в формуле"),
    "unclear": _l("Непонятное условие"),
    "other": _l("Другое"),
    "node": _l("Правка карты"),
}

# Monday's public contacts, shown in the site footer and on «О нас». Empty values are not shown.
CONTACTS = {
    "instagram": "https://www.instagram.com/monday_edc",
    "threads": "https://www.threads.net/@monday_edc",
    "telegram": "https://t.me/+996700677803",
    "whatsapp": "https://wa.me/996700677803",
    "trial_lesson": "https://forms.gle/rsER8wVX9Lpg1P7R6",
    "address": "ул. Токтогула, 77",
}
