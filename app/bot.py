"""The Telegram bot: access, requests for access, the daily report form, status and history (§4). Russian and Uzbek (Cyrillic).
Every right is checked on the server in reports.submit(); the bot only hides what a person may not do."""
import contextvars
import html
import json
import re
from datetime import date, timedelta

from .translit import lat
from . import ems, messages as msgs, people, q8, reports, rules, tg
from .db import all_settings, connect, now, now_dt, today, tx

T = {
    "ru": {
        "hello": "Здравствуйте, <b>{name}</b>!\nЭто бот ежедневной отчётности по гриппу и ОРВИ.", "pick": "Выберите действие в меню ниже.",
        "no_access": "У вас отсутствуют права доступа для отправки отчётности. Если ваш номер телефона внесён в список ответственных, нажмите «📱 Отправить мой номер телефона»: доступ откроется сразу. Либо отправьте запрос администратору на предоставление доступа.",
        "web_open": "Откройте форму сводки — нажмите кнопку ниже.", "web_btn": "📝 Открыть форму", "m_submit": "📝 Отправить ежедневную сводку", "m_fac": "🏥 Мои учреждения", "m_status": "📊 Статус отчётности", "m_hist": "🗂 История отправленных отчётов",
        "m_req": "🔑 Запросить доступ", "m_help": "❓ Помощь", "m_lang": "🌐 Til / Язык", "m_rights": "📋 Мои права доступа",
        "help": "<b>Как пользоваться</b>\n📝 «Отправить ежедневную сводку» — заполнить форму по вашему учреждению: бот спросит каждый показатель.\n📊 «Статус отчётности» — отправлен ли отчёт сегодня.\n🗂 «История» — ваши прошлые отчёты.\n🔑 «Запросить доступ» — если нужного учреждения нет в списке.\nОтмена в любой момент: кнопка «✖ Отмена».",
        "pick_region": "Выберите <b>регион</b>:", "pick_district": "Регион: <b>{region}</b>\nВыберите <b>район</b>:", "pick_facility": "Район: <b>{district}</b>\nВыберите <b>учреждение</b>:",
        "req_sent": "✅ Запрос отправлен администратору.\nУчреждение: <b>{fac}</b>\nКогда доступ откроют, вы получите сообщение.", "req_dup": "ℹ️ {why}",
        "approved": "✅ Вам открыт доступ к учреждению <b>{fac}</b>. Теперь можно отправлять отчёты.", "rejected": "❌ Запрос на доступ к учреждению <b>{fac}</b> отклонён.{note}",
        "rights": "<b>Мои права доступа</b>", "rights_none": "Закреплённых учреждений нет.", "rights_pending": "\n\n<b>Ожидают рассмотрения:</b>", "primary": "основной", "reserve": "резервный",
        "pick_fac_submit": "Выберите <b>учреждение</b>, по которому отправляете отчёт:", "pick_date": "За какую <b>дату</b> отчёт?",
        "exists_edit": "Отчёт по этому учреждению за {date} уже отправлен (версия {ver}). Его можно исправить.", "exists_locked": "Отчёт за {date} уже отправлен ({sent}). Исправление недоступно — обратитесь к администратору.",
        "returned": "↩️ Отчёт возвращён на исправление: {why}", "fix": "✏️ Исправить отчёт", "nothing_to_send": "За доступные даты все отчёты уже отправлены. ✅",
        "form_head": "<b>{fac}</b>\nОтчётная дата: <b>{date}</b>\n\nПоказатель {i}/{n}:\n<b>{name}</b>", "form_hint": "Введите целое число (0 или больше).{old}",
        "bad_number": "⚠️ Нужно целое число, не меньше нуля. Попробуйте ещё раз.", "back": "⬅️ Назад", "cancel": "✖ Отмена", "cancelled": "Отправка отменена.",
        "preview": "<b>Проверьте отчёт</b>\n{path}\nОтчётная дата: <b>{date}</b>\n\n{lines}", "errors": "\n\n❌ <b>Ошибки (отправка невозможна):</b>\n{items}", "warnings": "\n\n⚠️ <b>Предупреждения (можно отправить):</b>\n{items}",
        "confirm": "✅ Подтвердить и отправить", "change": "✏️ Изменить данные", "pick_field": "Какой показатель изменить?", "send_anyway": "✅ Отправить всё равно",
        "saved": "✅ Отчёт отправлен.\n{fac}, {date}\nВерсия: {ver}", "saved_late": "\n⏰ Отправлен после установленного срока.", "saved_fix": "✅ Отчёт исправлен.\n{fac}, {date}\nВерсия: {ver}",
        "fail": "❌ {msg}", "status_head": "<b>Статус отчётности</b>", "st_sent": "✅ отправлен в {t}", "st_none": "❌ не отправлен", "st_ret": "↩️ возвращён: {why}", "st_over": "⚠️ просрочен",
        "hist_head": "<b>Ваши последние отчёты</b>", "hist_none": "Отправленных отчётов пока нет.", "hist_item": "{date} · {fac} · v{ver} · {st}", "rep": "<b>{fac}</b>\n{date}, версия {ver}\n\n{lines}",
        "lang_set": "Язык: русский 🇷🇺", "region": "Регион", "district": "Район", "facility": "Учреждение", "next": "Далее ▶️", "prev": "◀️ Назад",
        "remind": "🔔 <b>Напоминание!</b>\n\nНеобходимо предоставить ежедневную сводку по гриппу и ОРВИ за <b>{date}</b>.\n\n{items}\n\nСтатус: отчёт не отправлен.\nПожалуйста, заполните отчёт через бота.",
        "remind_late": "🔔 <b>Повторное напоминание.</b> Отчёт за <b>{date}</b> всё ещё не отправлен:\n\n{items}", "go": "📝 Отправить сводку",
        "stopped": "Вы остановлены администратором. Обратитесь к руководителю.",
    },
    "uz": {
        "hello": "Ассалому алайкум, <b>{name}</b>!\nБу грипп ва ОРВИ бўйича кундалик ҳисобот боти.", "pick": "Қуйидаги менюдан танланг.",
        "no_access": "Сизда ҳисобот юбориш учун рухсат йўқ. Агар телефон рақамингиз масъул шахслар рўйхатига киритилган бўлса, «📱 Телефон рақамимни юбориш» тугмасини босинг: рухсат дарҳол очилади. Ёки администраторга рухсат бериш сўровини юборинг.",
        "web_open": "Ҳисобот шаклини очинг — қуйидаги тугмани босинг.", "web_btn": "📝 Шаклни очиш", "m_submit": "📝 Кундалик маълумот юбориш", "m_fac": "🏥 Менинг муассасаларим", "m_status": "📊 Ҳисобот ҳолати", "m_hist": "🗂 Юборилган ҳисоботлар тарихи",
        "m_req": "🔑 Рухсат сўраш", "m_help": "❓ Ёрдам", "m_lang": "🌐 Til / Язык", "m_rights": "📋 Менинг рухсатларим",
        "help": "<b>Қандай фойдаланиш</b>\n📝 «Кундалик маълумот юбориш» — муассасангиз бўйича шаклни тўлдиринг: бот ҳар бир кўрсаткични сўрайди.\n📊 «Ҳисобот ҳолати» — бугун ҳисобот юборилганми.\n🗂 «Тарих» — олдинги ҳисоботларингиз.\n🔑 «Рухсат сўраш» — керакли муассаса рўйхатда бўлмаса.\nИстаган пайтда бекор қилиш: «✖ Бекор қилиш» тугмаси.",
        "pick_region": "<b>Вилоятни</b> танланг:", "pick_district": "Вилоят: <b>{region}</b>\n<b>Туманни</b> танланг:", "pick_facility": "Туман: <b>{district}</b>\n<b>Муассасани</b> танланг:",
        "req_sent": "✅ Сўров администраторга юборилди.\nМуассаса: <b>{fac}</b>\nРухсат берилгач, сизга хабар келади.", "req_dup": "ℹ️ {why}",
        "approved": "✅ Сизга <b>{fac}</b> муассасаси бўйича рухсат берилди. Энди ҳисобот юборишингиз мумкин.", "rejected": "❌ <b>{fac}</b> муассасасига рухсат сўрови рад этилди.{note}",
        "rights": "<b>Менинг рухсатларим</b>", "rights_none": "Бириктирилган муассасалар йўқ.", "rights_pending": "\n\n<b>Кўриб чиқилмоқда:</b>", "primary": "асосий", "reserve": "захира",
        "pick_fac_submit": "Ҳисобот юбораётган <b>муассасани</b> танланг:", "pick_date": "Қайси <b>санага</b> ҳисобот?",
        "exists_edit": "Бу муассаса бўйича {date} санасидаги ҳисобот юборилган (версия {ver}). Уни тузатиш мумкин.", "exists_locked": "{date} санасидаги ҳисобот юборилган ({sent}). Тузатиш мумкин эмас — администраторга мурожаат қилинг.",
        "returned": "↩️ Ҳисобот тузатиш учун қайтарилди: {why}", "fix": "✏️ Ҳисоботни тузатиш", "nothing_to_send": "Мавжуд саналар учун барча ҳисоботлар юборилган. ✅",
        "form_head": "<b>{fac}</b>\nҲисобот санаси: <b>{date}</b>\n\nКўрсаткич {i}/{n}:\n<b>{name}</b>", "form_hint": "Бутун сон киритинг (0 ёки катта).{old}",
        "bad_number": "⚠️ Нолдан кичик бўлмаган бутун сон керак. Яна уриниб кўринг.", "back": "⬅️ Орқага", "cancel": "✖ Бекор қилиш", "cancelled": "Юбориш бекор қилинди.",
        "preview": "<b>Ҳисоботни текширинг</b>\n{path}\nҲисобот санаси: <b>{date}</b>\n\n{lines}", "errors": "\n\n❌ <b>Хатолар (юбориш мумкин эмас):</b>\n{items}", "warnings": "\n\n⚠️ <b>Огоҳлантиришлар (юбориш мумкин):</b>\n{items}",
        "confirm": "✅ Тасдиқлаш ва юбориш", "change": "✏️ Маълумотни ўзгартириш", "pick_field": "Қайси кўрсаткични ўзгартирасиз?", "send_anyway": "✅ Барибир юбориш",
        "saved": "✅ Ҳисобот юборилди.\n{fac}, {date}\nВерсия: {ver}", "saved_late": "\n⏰ Белгиланган муддатдан кейин юборилди.", "saved_fix": "✅ Ҳисобот тузатилди.\n{fac}, {date}\nВерсия: {ver}",
        "fail": "❌ {msg}", "status_head": "<b>Ҳисобот ҳолати</b>", "st_sent": "✅ {t} да юборилган", "st_none": "❌ юборилмаган", "st_ret": "↩️ қайтарилган: {why}", "st_over": "⚠️ муддати ўтган",
        "hist_head": "<b>Сўнгги ҳисоботларингиз</b>", "hist_none": "Юборилган ҳисоботлар ҳали йўқ.", "hist_item": "{date} · {fac} · v{ver} · {st}", "rep": "<b>{fac}</b>\n{date}, версия {ver}\n\n{lines}",
        "lang_set": "Тил: ўзбекча 🇺🇿", "region": "Вилоят", "district": "Туман", "facility": "Муассаса", "next": "Кейинги ▶️", "prev": "◀️ Орқага",
        "remind": "🔔 <b>Эслатма!</b>\n\n<b>{date}</b> санаси учун грипп ва ОРВИ бўйича кундалик маълумотни тақдим этиш керак.\n\n{items}\n\nҲолат: ҳисобот юборилмаган.\nИлтимос, ботда ҳисоботни тўлдиринг.",
        "remind_late": "🔔 <b>Такрорий эслатма.</b> <b>{date}</b> санаси учун ҳисобот ҳали юборилмаган:\n\n{items}", "go": "📝 Маълумот юбориш",
        "stopped": "Сиз администратор томонидан тўхтатилгансиз. Раҳбарга мурожаат қилинг.",
    },
}


T["ru"].update({
    "pick_district_req": "Регион: <b>{region}</b>\nДостаточно региона: нажмите кнопку ниже. Район можно указать, но это необязательно — отправлять сводки вы сможете по любым районам региона.",
    "all_region": "✅ Запросить доступ ко всему региону", "req_sent_region": "✅ Запрос отправлен администратору.\nРегион: <b>{fac}</b>\nКогда доступ откроют, вы получите сообщение.",
    "approved_region": "✅ Вам открыт доступ к региону <b>{fac}</b>. Можно отправлять сводки по любому району и учреждению региона.",
    "rejected_region": "❌ Запрос на доступ к региону <b>{fac}</b> отклонён.{note}",
    "pick_district_sub": "Регион: <b>{region}</b>\nВыберите <b>район</b>:", "my_region": "📍 Регион: {name} — выбрать район", "rights_region": "Весь регион (любые районы и учреждения)",
    "status_region": "\n<b>Регион {name}</b>: за {date} не сдали {n} из {total}", "and_more": "…и ещё {n}",
})
T["uz"].update({
    "pick_district_req": "Вилоят: <b>{region}</b>\nВилоятнинг ўзи етарли: пастдаги тугмани босинг. Туманни кўрсатиш мумкин, лекин шарт эмас — вилоятнинг исталган тумани бўйича маълумот юбора оласиз.",
    "all_region": "✅ Бутун вилоятга рухсат сўраш", "req_sent_region": "✅ Сўров администраторга юборилди.\nВилоят: <b>{fac}</b>\nРухсат берилгач, сизга хабар келади.",
    "approved_region": "✅ Сизга <b>{fac}</b> вилояти бўйича рухсат берилди. Вилоятнинг исталган тумани ва муассасаси бўйича маълумот юбориш мумкин.",
    "rejected_region": "❌ <b>{fac}</b> вилоятига рухсат сўрови рад этилди.{note}",
    "pick_district_sub": "Вилоят: <b>{region}</b>\n<b>Туманни</b> танланг:", "my_region": "📍 Вилоят: {name} — туманни танлаш", "rights_region": "Бутун вилоят (исталган туман ва муассаса)",
    "status_region": "\n<b>{name} вилояти</b>: {date} санаси учун {total} тадан {n} таси юбормаган", "and_more": "…яна {n} та",
})

T["ru"].update({
    "keep": "↩️ Оставить", "pick_district_sub": "Регион: <b>{region}</b>\nВыберите <b>район</b> кнопкой или напишите его название:",
    "pick_facility": "Район: <b>{district}</b>\nВыберите <b>учреждение</b> кнопкой или напишите его название:",
    "no_districts": "В регионе <b>{region}</b> пока нет районов и учреждений: администратор ещё не внёс их. Сообщите администратору — после этого отправка станет доступна.",
    "no_facilities": "В районе <b>{district}</b> нет учреждений. Сообщите администратору.",
    "bad_find": "Не нашёл «{q}». Проверьте написание или выберите из списка кнопкой.", "many_found": "Найдено несколько ({n}), уточните название или выберите:",
    "pick_date": "За какую <b>дату</b> отправляете сводку?\n<i>➕ — ещё не отправлено, ✏️ — отправлено (можно исправить), 🔒 — исправление закрыто</i>",
    "other_date": "📅 Другая дата", "ask_date": "Напишите дату в формате <b>ДД.ММ.ГГГГ</b> (например, 14.11.2026) или <b>ДД.ММ</b> для текущего года.",
    "bad_date": "⚠️ Не понял дату. Пример: 14.11.2026 или 14.11.", "date_future": "⚠️ Сводку за будущую дату отправить нельзя.",
    "date_range": "⚠️ За {date} новую сводку отправить нельзя: принимаются даты с {from_} по {to}. За более раннюю дату обратитесь к администратору.",
    "today_w": "Сегодня", "yesterday_w": "Вчера",
    "exists_edit": "Сводка за <b>{date}</b> уже отправлена (версия {ver}). Введите новые значения: перед сохранением я покажу, что изменилось, и попрошу подтвердить. Кнопка «Оставить» сохраняет прежнее значение.",
    "preview_fix": "<b>Повторная отправка: сверьте изменения</b>\n{path}\nОтчётная дата: <b>{date}</b>\nИзменённые показатели отмечены ✏️ (было → стало):\n\n{lines}",
    "confirm_fix": "✅ Подтвердить изменения", "no_changes": "\n\nℹ️ Значения совпадают с уже отправленными: менять нечего.",
})
T["uz"].update({
    "keep": "↩️ Қолдириш", "pick_district_sub": "Вилоят: <b>{region}</b>\n<b>Туманни</b> тугма билан танланг ёки номини ёзинг:",
    "pick_facility": "Туман: <b>{district}</b>\n<b>Муассасани</b> тугма билан танланг ёки номини ёзинг:",
    "no_districts": "<b>{region}</b> вилоятида ҳали туманлар ва муассасалар йўқ: администратор уларни киритмаган. Администраторга хабар беринг.",
    "no_facilities": "<b>{district}</b> туманида муассасалар йўқ. Администраторга хабар беринг.",
    "bad_find": "«{q}» топилмади. Ёзилишини текширинг ёки рўйхатдан танланг.", "many_found": "Бир нечта топилди ({n}), номини аниқлаштиринг ёки танланг:",
    "pick_date": "Маълумотни қайси <b>санага</b> юборасиз?\n<i>➕ — юборилмаган, ✏️ — юборилган (тузатиш мумкин), 🔒 — тузатиш ёпилган</i>",
    "other_date": "📅 Бошқа сана", "ask_date": "Санани <b>КК.ОО.ЙЙЙЙ</b> форматида ёзинг (масалан, 14.11.2026) ёки жорий йил учун <b>КК.ОО</b>.",
    "bad_date": "⚠️ Санани тушунмадим. Мисол: 14.11.2026 ёки 14.11.", "date_future": "⚠️ Келгуси сана учун маълумот юбориб бўлмайди.",
    "date_range": "⚠️ {date} санаси учун янги маълумот юбориб бўлмайди: {from_} дан {to} гача қабул қилинади. Олдинги сана учун администраторга мурожаат қилинг.",
    "today_w": "Бугун", "yesterday_w": "Кеча",
    "exists_edit": "<b>{date}</b> санаси учун маълумот аллақачон юборилган (версия {ver}). Янги қийматларни киритинг: сақлашдан олдин нима ўзгарганини кўрсатаман ва тасдиқлашни сўрайман. «Қолдириш» тугмаси олдинги қийматни сақлайди.",
    "preview_fix": "<b>Такрорий юбориш: ўзгаришларни текширинг</b>\n{path}\nҲисобот санаси: <b>{date}</b>\nЎзгарган кўрсаткичлар ✏️ билан белгиланган (эди → бўлди):\n\n{lines}",
    "confirm_fix": "✅ Ўзгаришларни тасдиқлаш", "no_changes": "\n\nℹ️ Қийматлар олдин юборилганлар билан бир хил: ўзгартиришга ҳожат йўқ.",
})

T["ru"].update({
    "phone_typed": "📱 Номер, напечатанный вручную, бот принять не может: Telegram сам должен подтвердить, что это ваш номер. Нажмите кнопку «📱 Отправить мой номер телефона» внизу (если кнопки нет, сначала нажмите /start).", "ems_tpl": "📥 Шаблон Excel", "ems_tpl_cap": "Шаблон сводки скорой помощи. Впишите дату (ячейка C2, обычно вчера) и числа по регионам, сохраните и отправьте файл сюда.",
    "ems_x_ok": "✅ Сводка скорой помощи за <b>{date}</b> принята: регионов {n}{repl}.", "ems_x_repl": " (из них заменены ранее отправленные: {k})", "ems_x_skip": "\n\nПустые строки, пропущены ({n}): {names}",
    "ems_x_err": "\n\n⚠️ <b>Не принято ({n}):</b>\n{items}\n\nИсправьте эти строки и отправьте файл ещё раз: принятые регионы просто перезапишутся.", "ems_x_wait": "⏳ Читаю файл…",
    "ems_role": "Скорая помощь: сводка по всем регионам", "ems_regions": "🚑 <b>Скорая помощь</b>\n\nСводка собирается за <b>{date}</b>. Выберите регион: ✅ — за этот день уже отправлено ({n} из {total}). Или отправьте заполненный файл Excel (шаблон — кнопка ниже).", "ems_remind": "🚑 <b>Сводка скорой помощи за {date} ещё не отправлена</b>\n\n{items}", "ems_pick": "🚑 <b>Скорая помощь · {region}</b>\n\nЗа какой день отправить сводку?", "ems_today": "Вчера ({d})", "ems_yday": "Позавчера ({d})",
    "ems_preview": "🚑 <b>{region}</b> · {date}\n\n{lines}\n\nПроверьте цифры и отправьте.", "ems_send": "✅ Отправить", "ems_fix": "✏️ Изменить",
    "ems_saved": "✅ Сводка скорой помощи за {date} принята ({region}). Спасибо!", "ems_replaced": "✅ Сводка скорой помощи за {date} обновлена ({region}). Спасибо!",
    "ems_st_sent": "🚑 <b>{region}</b>: сводка за {date} ✅ отправлена", "ems_st_none": "🚑 <b>{region}</b>: сводка за {date} ❌ ещё не отправлена",
    "q_parent": "↳ <i>Уточнение к вопросу {n}:</i> {name}: <b>{v}</b>",
    "skip_q": "⏭ Пропустить вопрос", "preview_fac": "Название учреждения",
    "m_later": "⏭ Позже", "ask_phone": "📱 <b>Отправьте свой номер телефона</b> кнопкой ниже: бот сверит его со списком ответственных и, если вы там есть, сразу откроет доступ к вашему учреждению или региону.\nНомер увидит только система.",
    "m_phone": "📱 Отправить мой номер телефона",
    "phone_linked": "✅ Номер принят. Вы подключены как ответственный: {where}.\nТеперь можно отправлять ежедневную сводку.",
    "phone_none": "✅ Номер принят, но в списках ответственных его нет. Если вы отвечаете за учреждение, нажмите «🔑 Запросить доступ» — администратор рассмотрит заявку.",
    "phone_again": "✅ Номер уже сохранён, новых подключений нет.",
    "bad_contact": "⚠️ Нужен ваш собственный номер: нажмите кнопку «📱 Отправить мой номер телефона» (контакт другого человека не подходит).",
})
T["uz"].update({
    "phone_typed": "📱 Qo‘lda yozilgan raqamni bot qabul qila olmaydi: Telegram raqam sizniki ekanini o‘zi tasdiqlashi kerak. Pastdagi «📱 Telefon raqamimni yuborish» tugmasini bosing (tugma bo‘lmasa, avval /start bosing).", "ems_tpl": "📥 Excel shablon", "ems_tpl_cap": "Tez yordam hisoboti shabloni. Sanani (C2 katak, odatda kecha) va viloyatlar bo‘yicha raqamlarni yozing, saqlang va faylni shu yerga yuboring.",
    "ems_x_ok": "✅ Tez yordam hisoboti <b>{date}</b> uchun qabul qilindi: {n} ta viloyat{repl}.", "ems_x_repl": " (shundan avval yuborilganlar almashtirildi: {k})", "ems_x_skip": "\n\nBo‘sh qatorlar, o‘tkazib yuborildi ({n}): {names}",
    "ems_x_err": "\n\n⚠️ <b>Qabul qilinmadi ({n}):</b>\n{items}\n\nShu qatorlarni to‘g‘rilab, faylni yana yuboring: qabul qilingan viloyatlar shunchaki qayta yoziladi.", "ems_x_wait": "⏳ Fayl o‘qilmoqda…",
    "ems_role": "Tez yordam: barcha viloyatlar bo‘yicha hisobot", "ems_regions": "🚑 <b>Tez yordam</b>\n\nHisobot <b>{date}</b> uchun yig‘iladi. Viloyatni tanlang: ✅ — shu kun uchun yuborilgan ({n} / {total}). Yoki to‘ldirilgan Excel faylni yuboring (shablon — pastdagi tugma).", "ems_remind": "🚑 <b>{date} uchun tez yordam hisoboti hali yuborilmagan</b>\n\n{items}", "ems_pick": "🚑 <b>Tez yordam · {region}</b>\n\nQaysi kun uchun hisobot yuborasiz?", "ems_today": "Kecha ({d})", "ems_yday": "Undan oldingi kun ({d})",
    "ems_preview": "🚑 <b>{region}</b> · {date}\n\n{lines}\n\nRaqamlarni tekshiring va yuboring.", "ems_send": "✅ Yuborish", "ems_fix": "✏️ O‘zgartirish",
    "ems_saved": "✅ Tez yordam hisoboti {date} uchun qabul qilindi ({region}). Rahmat!", "ems_replaced": "✅ Tez yordam hisoboti {date} uchun yangilandi ({region}). Rahmat!",
    "ems_st_sent": "🚑 <b>{region}</b>: {date} uchun hisobot ✅ yuborilgan", "ems_st_none": "🚑 <b>{region}</b>: {date} uchun hisobot ❌ hali yuborilmagan",
    "q_parent": "↳ <i>{n}-savolga qo‘shimcha:</i> {name}: <b>{v}</b>",
    "skip_q": "⏭ Саволни ўтказиб юбориш", "preview_fac": "Муассаса номи",
    "m_later": "⏭ Кейинроқ", "ask_phone": "📱 <b>Телефон рақамингизни юборинг</b> — пастдаги тугма орқали: бот уни масъул шахслар рўйхати билан солиштиради ва агар сиз рўйхатда бўлсангиз, муассасангиз ёки вилоятингизга дарҳол рухсат очади.\nРақамни фақат тизим кўради.",
    "m_phone": "📱 Телефон рақамимни юбориш",
    "phone_linked": "✅ Рақам қабул қилинди. Сиз масъул шахс сифатида уландингиз: {where}.\nЭнди кундалик маълумот юборишингиз мумкин.",
    "phone_none": "✅ Рақам қабул қилинди, лекин масъул шахслар рўйхатида у йўқ. Агар сиз муассаса учун масъул бўлсангиз, «🔑 Рухсат сўраш» тугмасини босинг — администратор кўриб чиқади.",
    "phone_again": "✅ Рақам аллақачон сақланган, янги уланишлар йўқ.",
    "bad_contact": "⚠️ Ўзингизнинг рақамингиз керак: «📱 Телефон рақамимни юбориш» тугмасини босинг (бошқа одамнинг контакти ярамайди).",
})
T["ru"].update({
    "pick_fac_region": "Регион: <b>{region}</b>\nВыберите <b>учреждение</b> кнопкой или напишите его название. Нет в списке или нужно убрать — нажмите «✍️ Предложить…» внизу.",
    "no_fac_region": "В регионе <b>{region}</b> пока нет учреждений. Предложите добавить своё — нажмите кнопку ниже.", "add_new": "✍️ Предложить добавить или удалить учреждение",
    "bad_name": "⚠️ Название слишком короткое или длинное (от 3 до 200 знаков). Напишите ещё раз.",
    "sug_kind": "Что вы хотите предложить?", "sug_add": "➕ Добавить учреждение", "sug_del": "➖ Удалить учреждение", "sug_skip": "⏭ Пропустить",
    "sug_add_name": "Напишите <b>название учреждения</b>, которое нужно добавить (как оно называется официально), и район, если знаете.",
    "sug_del_pick": "Выберите учреждение, которое нужно удалить:",
    "sug_del_reason": "Напишите, <b>почему</b> учреждение «{name}» нужно удалить, или нажмите «Пропустить».",
    "sug_sent": "✅ Спасибо! Предложение отправлено администратору: оно появится в разделе «Территории».",
    "sug_exists": "Такое учреждение уже есть в списке региона.", "sug_dup": "Такое предложение уже отправлено и ждёт решения.",
    "sug_limit": "⚠️ За сутки можно отправить не больше {n} предложений. Обратитесь к администратору.",
})
T["uz"].update({
    "pick_fac_region": "Вилоят: <b>{region}</b>\n<b>Муассасани</b> тугма билан танланг ёки номини ёзинг. Рўйхатда йўқ бўлса ёки олиб ташлаш керак бўлса — пастдаги «✍️ Таклиф қилиш…» тугмасини босинг.",
    "no_fac_region": "<b>{region}</b> вилоятида ҳозирча муассасалар йўқ. Ўзингизникини қўшишни таклиф қилинг — пастдаги тугмани босинг.", "add_new": "✍️ Муассаса қўшиш ёки ўчиришни таклиф қилиш",
    "bad_name": "⚠️ Ном жуда қисқа ёки узун (3 дан 200 белгигача). Яна ёзинг.",
    "sug_kind": "Нимани таклиф қилмоқчисиз?", "sug_add": "➕ Муассаса қўшиш", "sug_del": "➖ Муассасани ўчириш", "sug_skip": "⏭ Ўтказиб юбориш",
    "sug_add_name": "Қўшиш керак бўлган <b>муассаса номини</b> (расмий номи билан) ва билсангиз, туманини ёзинг.",
    "sug_del_pick": "Ўчириш керак бўлган муассасани танланг:",
    "sug_del_reason": "«{name}» муассасасини <b>нима учун</b> ўчириш кераклигини ёзинг ёки «Ўтказиб юбориш»ни босинг.",
    "sug_sent": "✅ Раҳмат! Таклиф администраторга юборилди: у «Ҳудудлар» бўлимида кўринади.",
    "sug_exists": "Бундай муассаса вилоят рўйхатида бор.", "sug_dup": "Бундай таклиф аллақачон юборилган ва қарорни кутмоқда.",
    "sug_limit": "⚠️ Бир кунда {n} тадан ортиқ таклиф юбориб бўлмайди. Администраторга мурожаат қилинг.",
})

T["ru"].update({
    "pick_date": "📅 <b>За какую дату</b> отправляете сводку?\nНажмите кнопку «Сегодня» или напишите дату, например <b>15.11</b> или <b>14.11.2026</b>.",
    "yday_btn": "📅 Вчера, {d}", "yday_btn_sent": "✏️ Вчера, {d} (уже отправлена)", "pick_yday": "📅 Сводка сдаётся <b>за вчерашний день</b>, 00:00–24:00.\nНажмите кнопку «Вчера» или напишите дату, например <b>15.11</b>.",
    "beds_kept": "🛏 <b>Койки взяты из отчёта за {date}</b>, спрашивать их не буду:\n{items}\n\nЕсли что-то изменилось, исправьте в конце, перед отправкой.",
    "today_btn": "📅 Сегодня, {d}", "today_btn_sent": "✏️ Сегодня, {d} (уже отправлена)", "ask_date": "Напишите дату: <b>15.11</b> или <b>14.11.2026</b>.",
    "form_head": "📝 <b>{fac}</b> · {date}\n\n<b>Вопрос {i} из {n}</b>  {bar}\n\n<b>{name}</b>", "form_hint": "Введите число (0 или больше).{old}",
    "q_howto": "Напишите число цифрами, например 25. Если таких нет, напишите 0.", "q_placeholder": "Число, например 25 (0, если нет)", "q_limit": "Не больше <b>{v}</b> (вопрос {n})", "q_old": "Текущее значение: <b>{old}</b>",
    "q_over": "⚠️ Число не может быть больше <b>{v}</b>: столько вы указали в вопросе {n}. Введите число не больше {v}.",
    "sec_beds": "🛏 <b>Коечный фонд</b>\n", "sec_flow": "📥 <b>Обращения и госпитализация</b>\n", "sec_occ": "😷 <b>Занятые койки</b>\n", "sec_sev": "🚨 <b>Тяжёлые пациенты</b>\n",
    "exists_edit": "✏️ Сводка за <b>{date}</b> уже отправлена (версия {ver}). Введите новые значения — кнопка «↩️ Оставить» сохраняет прежнее. Перед сохранением покажу, что изменилось, и попрошу подтвердить.",
    "bad_number": "⚠️ Нужно целое число цифрами, 0 или больше. Попробуйте ещё раз.",
})
T["uz"].update({
    "pick_date": "📅 Маълумотни <b>қайси санага</b> юборасиз?\n«Бугун» тугмасини босинг ёки санани ёзинг, масалан <b>15.11</b> ёки <b>14.11.2026</b>.",
    "yday_btn": "📅 Кеча, {d}", "yday_btn_sent": "✏️ Кеча, {d} (юборилган)", "pick_yday": "📅 Ҳисобот <b>кечаги кун учун</b> топширилади, 00:00–24:00.\n«Кеча» тугмасини босинг ёки санани ёзинг, масалан <b>15.11</b>.",
    "beds_kept": "🛏 <b>Ўринлар {date} даги ҳисоботдан олинди</b>, улар сўралмайди:\n{items}\n\nБирор нарса ўзгарган бўлса, охирида, юборишдан олдин тузатинг.",
    "today_btn": "📅 Бугун, {d}", "today_btn_sent": "✏️ Бугун, {d} (юборилган)", "ask_date": "Санани ёзинг: <b>15.11</b> ёки <b>14.11.2026</b>.",
    "form_head": "📝 <b>{fac}</b> · {date}\n\n<b>{i}-savol / {n}</b>  {bar}\n\n<b>{name}</b>", "form_hint": "Son kiriting (0 yoki undan ko‘p).{old}",
    "q_howto": "Sonni raqamlar bilan yozing, masalan 25. Agar bunday bemor bo‘lmasa, 0 yozing.", "q_placeholder": "Son, masalan 25 (yo‘q bo‘lsa 0)", "q_limit": "Ko‘pi bilan <b>{v}</b> ({n}-savol)", "q_old": "Hozirgi qiymat: <b>{old}</b>",
    "q_over": "⚠️ Son <b>{v}</b> dan oshmasligi kerak: {n}-savolda shuncha ko‘rsatdingiz. {v} dan oshmaydigan son kiriting.",
    "sec_beds": "🛏 <b>O‘rinlar fondi</b>\n", "sec_flow": "📥 <b>Murojaatlar va yotqizish</b>\n", "sec_occ": "😷 <b>Band o‘rinlar</b>\n", "sec_sev": "🚨 <b>Og‘ir ahvoldagi bemorlar</b>\n",
    "exists_edit": "✏️ <b>{date}</b> санаси учун маълумот юборилган (версия {ver}). Янги қийматларни киритинг — «↩️ Қолдириш» олдингисини сақлайди. Сақлашдан олдин ўзгаришларни кўрсатаман.",
    "bad_number": "⚠️ Raqamlar bilan butun son kerak, 0 yoki undan ko‘p. Yana urinib ko‘ring.",
})


def t(lang: str, key: str, **kw) -> str:
    s = T.get(lang, T["ru"]).get(key) or T["ru"][key]
    if lang == "uz" and key != "m_lang":          # the language button stays «Til / Язык» in both languages, so that a Russian speaker can always find it
        s = lat(s)           # Uzbek is written in Latin (the script of the questionnaire); the template is converted, the names inserted into it stay as they are
    return s.format(**kw) if kw else s


T["ru"].update({
    "mr_in": "💬 <b>Ответ Министерства здравоохранения</b>\n\n{text}\n\n<i>На ваше сообщение: «{quote}»</i>", "mr_btn": "↩️ Ответить", "mr_ask": "✍️ Напишите ответ Министерству (до 1000 знаков).\n🔒 Он будет добавлен к вашему диалогу, его увидит только Министерство.", "mr_sent": "✅ Ответ передан в Министерство здравоохранения.",
    "note_q": "📝 <b>{fac}</b> · {date}\n\n<b>Вопрос {i} из {n}</b>  {bar}\n\n💬 <b>Сообщение для Министерства здравоохранения</b> (необязательно)\nЕсть ли у вас проблема, просьба или замечание? Если нет, просто нажмите «Нет сообщения».\n\n🔒 Сообщение конфиденциально: его увидит только Министерство здравоохранения.",
    "note_yes": "💬 Есть сообщение", "note_no": "❌ Нет сообщения", "note_text_q": "✍️ Напишите сообщение для Министерства одним сообщением (до 1000 знаков).",
    "note_skip": "⏭ Без сообщения, продолжить", "note_ph": "Ваше сообщение (до 1000 знаков)", "note_now": "Сейчас записано: «{text}»", "note_long": "⚠️ Сообщение слишком длинное: {now} знаков, допускается до {n}. Сократите его.",
    "pv_note": "\n🔒 💬 Сообщение для Министерства: «{text}»", "pv_nonote": "\n💬 Сообщение для Министерства: нет", "note_btn": "💬 Сообщение для Министерства", "note_sent": "🔒 Ваше сообщение передано в Министерство здравоохранения конфиденциально.",
    "st_title": "📊 <b>Статус отчётности</b>", "st_region": "━━━━━━━━━━━━━━\n🌍 <b>{name}</b>  ·  учреждений: {n}", "st_day": "📅 <b>{date}</b>{rel}\n{bar}  <b>{n}/{total}</b> сдали",
    "st_missing": "❌ <b>Не сдали ({n}):</b>", "st_overdue": "⏰ срок прошёл", "st_returned": "↩️ <b>Возвращены на исправление ({n}):</b>", "st_all_ok": "🎉 Все учреждения сдали",
    "st_done": "✅ <b>Сдали за {date} ({n})</b> — нажмите, чтобы раскрыть", "st_mine": "━━━━━━━━━━━━━━\n🏥 <b>Мои учреждения</b>", "rel_today": "сегодня", "rel_yday": "вчера",
    "preapproved": "✅ Вам уже открыт доступ: <b>{where}</b>.\nНажмите «Отправить сводку», запрос не нужен.",
    "m_dl": "📥 Скачать сводку", "dl_pick": "Что скачать?", "dl_region": "📍 Регион: {name}", "dl_fac": "🏥 {name}",
    "dl_date": "📅 <b>За какую дату</b> скачать сводку ({scope})?\nНажмите «Сегодня» или напишите дату, например <b>15.11</b> или <b>14.11.2026</b>.",
    "dl_date_y": "📅 <b>За какую дату</b> скачать сводку ({scope})?\nСегодня сдают сводку <b>за вчерашний день</b>. Нажмите «Вчера» или напишите дату, например <b>15.11</b> или <b>14.11.2026</b>.",
    "dl_early": "Сводки за <b>{date}</b> ещё не сданы: срок — <b>{until}</b>.\nСейчас собирают сводки за <b>{due}</b>, их можно скачать:",
    "dl_today": "📅 Сегодня, {d}", "dl_fmt": "<b>{scope}</b>, {date}\nВ каком виде прислать?", "dl_none": "За <b>{date}</b> по «{scope}» сводок ещё нет: нечего скачивать.",
    "dl_caption": "📥 Сводка: <b>{scope}</b>\nДата: {date}\nОтправлено учреждений: {n}", "dl_fail": "⚠️ Не удалось отправить файл: {why}", "dl_wait": "⏳ Готовлю файл…",
})
T["uz"].update({
    "mr_in": "💬 <b>Sog‘liqni saqlash vazirligining javobi</b>\n\n{text}\n\n<i>Sizning xabaringizga: «{quote}»</i>", "mr_btn": "↩️ Javob berish", "mr_ask": "✍️ Vazirlikka javobingizni yozing (1000 belgigacha).\n🔒 U suhbatingizga qo‘shiladi, uni faqat Vazirlik ko‘radi.", "mr_sent": "✅ Javobingiz Sog‘liqni saqlash vazirligiga yuborildi.",
    "note_q": "📝 <b>{fac}</b> · {date}\n\n<b>{i}-savol / {n}</b>  {bar}\n\n💬 <b>Sog‘liqni saqlash vazirligiga xabar</b> (ixtiyoriy)\nMuammo, iltimos yoki izohingiz bormi? Bo‘lmasa, «Xabar yo‘q» tugmasini bosing.\n\n🔒 Xabar maxfiy: uni faqat Sog‘liqni saqlash vazirligi ko‘radi.",
    "note_yes": "💬 Xabar bor", "note_no": "❌ Xabar yo‘q", "note_text_q": "✍️ Vazirlik uchun xabarni bitta xabar bilan yozing (1000 belgigacha).",
    "note_skip": "⏭ Xabarsiz davom etish", "note_ph": "Xabaringiz (1000 belgigacha)", "note_now": "Hozir yozilgan: «{text}»", "note_long": "⚠️ Xabar juda uzun: {now} belgi, ruxsat etilgani {n} gacha. Qisqartiring.",
    "pv_note": "\n🔒 💬 Vazirlikka xabar: «{text}»", "pv_nonote": "\n💬 Vazirlikka xabar: yo‘q", "note_btn": "💬 Vazirlikka xabar", "note_sent": "🔒 Xabaringiz Sog‘liqni saqlash vazirligiga maxfiy tarzda yuborildi.",
    "st_title": "📊 <b>Hisobot holati</b>", "st_region": "━━━━━━━━━━━━━━\n🌍 <b>{name}</b>  ·  muassasalar: {n}", "st_day": "📅 <b>{date}</b>{rel}\n{bar}  <b>{n}/{total}</b> topshirgan",
    "st_missing": "❌ <b>Topshirmaganlar ({n}):</b>", "st_overdue": "⏰ muddat o‘tgan", "st_returned": "↩️ <b>Tuzatish uchun qaytarilgan ({n}):</b>", "st_all_ok": "🎉 Barcha muassasalar topshirgan",
    "st_done": "✅ <b>{date} uchun topshirganlar ({n})</b> — ochish uchun bosing", "st_mine": "━━━━━━━━━━━━━━\n🏥 <b>Mening muassasalarim</b>", "rel_today": "bugun", "rel_yday": "kecha",
    "preapproved": "✅ Sizga allaqachon ruxsat berilgan: <b>{where}</b>.\n«Kundalik ma’lumot yuborish» tugmasini bosing, so‘rov yuborish shart emas.",
    "m_dl": "📥 Маълумотни юклаб олиш", "dl_pick": "Нимани юклаб оламиз?", "dl_region": "📍 Вилоят: {name}", "dl_fac": "🏥 {name}",
    "dl_date": "📅 Маълумотни <b>қайси санага</b> юклаб оламиз ({scope})?\n«Бугун» тугмасини босинг ёки санани ёзинг, масалан <b>15.11</b> ёки <b>14.11.2026</b>.",
    "dl_date_y": "📅 Маълумотни <b>қайси санага</b> юклаб оламиз ({scope})?\nБугун <b>кечаги кун учун</b> маълумот топширилади. «Кеча» тугмасини босинг ёки санани ёзинг, масалан <b>15.11</b> ёки <b>14.11.2026</b>.",
    "dl_early": "<b>{date}</b> учун маълумот ҳали топширилмаган: муддати — <b>{until}</b>.\nҲозир <b>{due}</b> учун маълумот йиғилмоқда, уни юклаб олиш мумкин:",
    "dl_today": "📅 Бугун, {d}", "dl_fmt": "<b>{scope}</b>, {date}\nҚандай кўринишда юборай?", "dl_none": "<b>{date}</b> санаси учун «{scope}» бўйича маълумот ҳали йўқ.",
    "dl_caption": "📥 Маълумот: <b>{scope}</b>\nСана: {date}\nЮборган муассасалар: {n}", "dl_fail": "⚠️ Файлни юбориб бўлмади: {why}", "dl_wait": "⏳ Файл тайёрланмоқда…",
})
MENU_KEYS = {"m_dl": "dl", "m_submit": "submit", "m_fac": "fac", "m_status": "status", "m_hist": "hist", "m_req": "req", "m_help": "help", "m_lang": "lang", "m_rights": "rights", "m_later": "later"}
MENU_TEXT = {txt: a for lang in T for k, a in MENU_KEYS.items() for txt in {T[lang][k], t(lang, k)}}      # the button as it is drawn now, and as it was drawn before
CANCEL_TEXT = {txt for lang in T for txt in {T[lang]["cancel"], t(lang, "cancel")}}


def esc(s) -> str:
    return html.escape(str(s or ""), quote=False)


def nm(row, lang: str, base: str = "name") -> str:
    """The name of a row in the person's language (Uzbek when it exists)."""
    if lang == "uz" and row[f"{base}_uz"]:
        return lat(row[f"{base}_uz"])
    return row[f"{base}_ru"]


_PHONE_UNKNOWN: contextvars.ContextVar = contextvars.ContextVar("phone_unknown", default=False)      # the person who writes now has not sent his phone yet


def main_kb(lang: str, has_access: bool) -> dict:
    """The menu. «Yordam» (help), «Mening muassasalarim» (my facilities) and «Yuborilgan hisobotlar tarixi» (history) are not drawn any more; the commands and the old buttons still work."""
    rows = [[{"text": t(lang, "m_submit")}], [{"text": t(lang, "m_status")}, {"text": t(lang, "m_dl")}], [{"text": t(lang, "m_req")}, {"text": t(lang, "m_lang")}]]
    if not has_access:
        rows = [[{"text": t(lang, "m_req")}], [{"text": t(lang, "m_rights")}, {"text": t(lang, "m_lang")}]]
    if _PHONE_UNKNOWN.get():
        rows.insert(0, [{"text": t(lang, "m_phone"), "request_contact": True}])              # Telegram sends the person's own number; it links him to the facilities of the list
    return {"keyboard": rows, "resize_keyboard": True, "is_persistent": True}


def webapp_url() -> str:
    """The address of the Web App for the daily report (setting «webapp_url», https only): when it is set the button «send the report» opens the page instead of the chat questions."""
    try:
        c = connect()
        try:
            u = (all_settings(c).get("webapp_url") or "").strip()
        finally:
            c.close()
    except Exception:
        return ""
    return u if u.startswith("https://") else ""


def ik(rows) -> dict:
    return {"inline_keyboard": rows}


def btn(text, data) -> dict:
    return {"text": text, "callback_data": data}


# ---------------------------------------------------------------- state
def get_state(c, tg_id: str) -> dict:
    r = c.execute("SELECT * FROM bot_state WHERE tg_id=?", (tg_id,)).fetchone()
    return {"state": r["state"], "data": json.loads(r["data"])} if r else {"state": "", "data": {}}


def set_state(c, tg_id: str, state: str = "", data: dict | None = None) -> None:
    c.execute("INSERT INTO bot_state(tg_id, state, data, updated_at) VALUES (?,?,?,?) ON CONFLICT(tg_id) DO UPDATE SET state=excluded.state, data=excluded.data, updated_at=excluded.updated_at",
              (tg_id, state, json.dumps(data or {}, ensure_ascii=False), now()))


# ---------------------------------------------------------------- entry point
def welcome_preapproved(c, user, chat) -> None:
    """Access that the administrator wrote down by @username in advance is given at the first message: no request is needed."""
    given = people.claim_preapproved(c, user)
    if not given:
        return
    lang = user["lang"]
    names = []
    for g in given:
        row = (c.execute("SELECT name_ru, name_uz FROM facilities WHERE id=?", (g["facility_id"],)).fetchone() if g["facility_id"]
               else c.execute("SELECT name_ru, name_uz FROM regions WHERE id=?", (g["region_id"],)).fetchone())
        if row:
            names.append(esc(nm(row, lang)))
    tg.send(chat, t(lang, "preapproved", where=", ".join(names)), main_kb(lang, True))


def handle_contact(msg: dict) -> None:
    """The person pressed «Send my phone number»: Telegram sends his own contact (user_id is his). That phone is compared with the phones of the responsible people of the
    facilities, and he becomes responsible for those. A contact of somebody else (forwarded, typed by hand) proves nothing and is refused."""
    frm, contact, chat = msg.get("from") or {}, msg.get("contact") or {}, (msg.get("chat") or {})
    with tx() as c:
        user = people.touch(c, frm, all_settings(c)["default_lang"])
        lang = user["lang"]
        if not user["active"]:
            return tg.send(chat["id"], t(lang, "stopped"))
        if not contact.get("user_id") or str(contact["user_id"]) != str(frm.get("id")):
            _PHONE_UNKNOWN.set(not user["phone"])
            return tg.send(chat["id"], t(lang, "bad_contact"), main_kb(lang, reports.has_access(c, user["tg_id"])))
        num = people.save_verified_phone(c, user["tg_id"], str(contact.get("phone_number") or ""))
        _PHONE_UNKNOWN.set(not num)
        linked = people.link_phone(c, user["tg_id"]) if num else []
        has = reports.has_access(c, user["tg_id"])
        if linked:
            where = ", ".join(esc(nm(x, lang)) for x in linked)
            return tg.send(chat["id"], t(lang, "phone_linked", where=where), main_kb(lang, has))
        tg.send(chat["id"], t(lang, "phone_again" if has else "phone_none"), main_kb(lang, has))


def handle_document(msg: dict) -> None:
    """A file from the sender of the ambulance service: the filled Excel form. The date is read from the cell at the top, the regions from the rows."""
    frm, chat, doc = msg.get("from") or {}, msg.get("chat") or {}, msg.get("document") or {}
    with tx() as c:
        user = people.touch(c, frm, all_settings(c)["default_lang"])
        lang = user["lang"]
        if not user["active"]:
            return tg.send(chat["id"], t(lang, "stopped"))
        has = reports.has_access(c, user["tg_id"])
        if not ems.user_regions(c, user["tg_id"]):
            return tg.send(chat["id"], t(lang, "no_access") if not has else t(lang, "pick"), main_kb(lang, has))
    name = str(doc.get("file_name") or "").lower()
    if not name.endswith((".xlsx", ".xlsm")) or int(doc.get("file_size") or 0) > 2_000_000:
        return tg.send(chat["id"], t(lang, "fail", msg=esc(ems.EmsError("Отправьте файл шаблона в формате Excel (.xlsx)." if lang != "uz" else "Excel (.xlsx) shablon faylini yuboring.").message)))
    tg.send(chat["id"], t(lang, "ems_x_wait"))
    data = tg.download_file(doc.get("file_id", ""))
    with tx() as c:
        user = people.touch(c, frm, all_settings(c)["default_lang"])
        if data is None:
            return tg.send(chat["id"], t(lang, "fail", msg="Файл не удалось получить" if lang != "uz" else "Faylni olib bo‘lmadi"), main_kb(lang, True))
        try:
            res = ems.import_xlsx(c, data, user["tg_id"], lang)
        except ems.EmsError as e:
            return tg.send(chat["id"], t(lang, "fail", msg=esc(e.message)), main_kb(lang, True))
    d = res["date"]
    text = t(lang, "ems_x_ok", date=f"{d[8:10]}.{d[5:7]}.{d[:4]}", n=len(res["saved"]), repl=t(lang, "ems_x_repl", k=res["replaced"]) if res["replaced"] else "")
    if res["skipped"]:
        text += t(lang, "ems_x_skip", n=len(res["skipped"]), names=esc(", ".join(res["skipped"])))
    if res["errors"]:
        text += t(lang, "ems_x_err", n=len(res["errors"]), items="\n".join(f"• {esc(n)}: {esc(m)}" for n, m in res["errors"][:20]))
    tg.send(chat["id"], text, main_kb(lang, True))


def handle_update(u: dict) -> None:
    if u.get("callback_query"):
        return handle_callback(u["callback_query"])
    msg = u.get("message") or {}
    chat = msg.get("chat") or {}
    if chat.get("type") == "private" and msg.get("document"):
        return handle_document(msg)
    if chat.get("type") == "private" and msg.get("contact"):
        return handle_contact(msg)
    if chat.get("type") != "private" or not msg.get("text"):
        return
    frm = msg.get("from") or {}
    text = msg["text"].strip()
    with tx() as c:
        user = people.touch(c, frm, all_settings(c)["default_lang"])
        lang = user["lang"]
        _PHONE_UNKNOWN.set(not user["phone"])
        if not user["active"]:
            tg.send(chat["id"], t(lang, "stopped"))
            return
        welcome_preapproved(c, user, chat["id"])
        has = reports.has_access(c, user["tg_id"])
        st = get_state(c, user["tg_id"])
        cmd = text.split()[0].split("@")[0].lower()
        action = MENU_TEXT.get(text) or {"/start": "start", "/help": "help", "/status": "status", "/cancel": "cancel", "/submit": "submit", "/lang": "lang"}.get(cmd)
        if text in CANCEL_TEXT or action == "cancel":
            set_state(c, user["tg_id"])
            tg.send(chat["id"], t(lang, "cancelled"), main_kb(lang, has))
            return
        if action:
            set_state(c, user["tg_id"])
            return do_action(c, user, chat["id"], action, has)
        if st["state"] == "mreply":
            return mreply_input(c, user, chat["id"], st, text, has)
        if st["state"] == "ems":
            return ems_input(c, user, chat["id"], st, text, has)
        if st["state"] in ("form", "edit_field", "note", "note_text"):
            return form_input(c, user, chat["id"], st, text, has)
        if st["state"] in ("pick_district", "pick_facility", "pick_date_text", "pick_region_fac", "suggest_add", "suggest_reason", "dl_date"):
            return pick_text(c, user, chat["id"], st, text, has)
        if not user["phone"] and re.fullmatch(r"\+?[\d\s\-()]{7,20}", text) and 7 <= len(re.sub(r"\D", "", text)) <= 13:      # a phone typed by hand: it proves nothing, the button does
            return tg.send(chat["id"], t(lang, "phone_typed"), main_kb(lang, has))
        tg.send(chat["id"], t(lang, "pick"), main_kb(lang, has))


def do_action(c, user, chat, action: str, has: bool) -> None:
    lang, tid = user["lang"], user["tg_id"]
    if action == "start":
        name = " ".join(x for x in (user["first_name"], user["last_name"]) if x) or user["username"] or tid
        if not user["phone"]:                       # the first start: the phone is asked at once and compared with the lists of the responsible people
            return tg.send(chat, t(lang, "hello", name=esc(name)) + "\n\n" + t(lang, "ask_phone"),
                           {"keyboard": [[{"text": t(lang, "m_phone"), "request_contact": True}], [{"text": t(lang, "m_later")}]], "resize_keyboard": True, "one_time_keyboard": True})
        tg.send(chat, t(lang, "hello", name=esc(name)) + "\n\n" + (t(lang, "pick") if has else t(lang, "no_access")), main_kb(lang, has))
    elif action == "later":
        tg.send(chat, t(lang, "pick") if has else t(lang, "no_access"), main_kb(lang, has))
    elif action == "help":
        tg.send(chat, t(lang, "help"), main_kb(lang, has))
    elif action == "lang":
        new = "uz" if lang == "ru" else "ru"
        c.execute("UPDATE tg_users SET lang=? WHERE tg_id=?", (new, tid))
        tg.send(chat, t(new, "lang_set"), main_kb(new, has))
    elif action in ("fac", "rights"):
        show_rights(c, user, chat, has)
    elif action == "req":
        regions = c.execute("SELECT id, name_ru, name_uz FROM regions WHERE active=1 ORDER BY sort").fetchall()
        rows = [[btn(nm(r, lang), f"rq:r:{r['id']}")] for r in regions]
        tg.send(chat, t(lang, "pick_region"), ik(rows))
    elif action == "status":
        show_status(c, user, chat, has)
    elif action == "hist":
        show_history(c, user, chat, has)
    elif action == "submit":
        begin_submit(c, user, chat, has)
    elif action == "dl":
        start_download(c, user, chat, has)


def show_rights(c, user, chat, has) -> None:
    lang = user["lang"]
    facs = reports.user_facilities(c, user["tg_id"])
    lines = [f"• <b>{esc(nm(f, lang))}</b>\n   {esc(nm(f, lang, 'region'))} / {esc(nm(f, lang, 'district'))} ({t(lang, f['kind'])})" for f in facs]
    lines = [f"• 🚑 <b>{esc(nm(r, lang))}</b>\n   {t(lang, 'ems_role')}" for r in ems.user_regions(c, user["tg_id"])] + [f"• <b>{esc(nm(r, lang))}</b>\n   {t(lang, 'rights_region')} ({t(lang, r['kind'])})" for r in reports.user_regions(c, user["tg_id"])] + lines
    pend = c.execute("""SELECT COALESCE(f.name_ru, r.name_ru) AS name_ru, COALESCE(f.name_uz, r.name_uz) AS name_uz FROM access_requests q LEFT JOIN facilities f ON f.id=q.facility_id
                        LEFT JOIN regions r ON r.id=q.region_id WHERE q.tg_id=? AND q.status='pending'""", (user["tg_id"],)).fetchall()
    text = t(lang, "rights") + "\n\n" + ("\n".join(lines) if lines else t(lang, "rights_none"))
    if pend:
        text += t(lang, "rights_pending") + "\n" + "\n".join("• " + esc(nm(p, lang)) for p in pend)
    tg.send(chat, text, main_kb(lang, has))


def _bar(done: int, total: int, width: int = 10) -> str:
    k = round(width * done / total) if total else 0
    return "▰" * k + "▱" * (width - k)


def _chunks(blocks: list[str], limit: int = 3800) -> list[str]:
    """Telegram takes up to 4096 characters per message: blocks are packed whole, a block that is longer is cut by lines."""
    out, cur = [], ""
    for blk in blocks:
        parts = [blk]
        if len(blk) > limit:
            parts, cur_p = [], ""
            for line in blk.split("\n"):
                if len(cur_p) + len(line) + 1 > limit:
                    parts.append(cur_p); cur_p = ""
                cur_p += ("\n" if cur_p else "") + line
            parts.append(cur_p)
        for part in parts:
            if cur and len(cur) + len(part) + 2 > limit:
                out.append(cur); cur = ""
            cur += ("\n\n" if cur else "") + part
    if cur:
        out.append(cur)
    return out


def contact_lines(c, facility_ids: list[int]) -> dict:
    """facility id -> «👤 Full name +998 90 123 45 67» of its main responsible person (from the list of the administrator), for the lists of the status."""
    from . import editor
    out: dict = {}
    for i in range(0, len(facility_ids), 500):
        part = facility_ids[i:i + 500]
        for k in c.execute(f"SELECT facility_id, kind, fio, phone FROM facility_contacts WHERE facility_id IN ({','.join('?' * len(part))}) ORDER BY kind, id", part):
            if k["facility_id"] in out:
                continue
            ph = ", ".join(people.fmt_phone(x) for x in editor.phones(k["phone"]))
            if k["fio"] or ph:
                out[k["facility_id"]] = "👤 " + " · ".join(x for x in (esc(k["fio"]), ph) if x)
    return out


def status_blocks(c, user, lang: str) -> list[str]:
    """The reporting status for TODAY only: for every region of the person, who has NOT sent (numbered, with the responsible person and his phone), who was returned, who has
    sent (folded), with a progress bar; for single facilities, the status of the day."""
    st = all_settings(c)
    facs = reports.user_facilities(c, user["tg_id"])
    regs = reports.user_regions(c, user["tg_id"])
    dates = [reports.due_day(st)]
    ref = today()
    rel = {0: t(lang, "rel_today"), 1: t(lang, "rel_yday")}
    blocks = [t(lang, "st_title")]
    covered = set()
    for rg in regs:
        fl = c.execute("""SELECT f.id, f.name_ru, f.name_uz FROM facilities f JOIN districts d ON d.id=f.district_id WHERE d.region_id=? AND f.active=1 AND d.active=1 ORDER BY f.name_ru""", (rg["id"],)).fetchall()
        covered |= {f["id"] for f in fl}
        who = contact_lines(c, [f["id"] for f in fl])
        blocks.append(t(lang, "st_region", name=esc(nm(rg, lang)), n=len(fl)))
        for d in dates:
            iso = d.isoformat()
            got = {r["facility_id"]: r for r in c.execute("SELECT rep.facility_id, rep.status, rep.submitted_at, rep.return_reason FROM reports rep JOIN facilities f ON f.id=rep.facility_id JOIN districts dd ON dd.id=f.district_id WHERE dd.region_id=? AND rep.report_date=?", (rg["id"], iso)).fetchall()}
            missing = [f for f in fl if f["id"] not in got]
            returned = [f for f in fl if f["id"] in got and got[f["id"]]["status"] == "returned"]
            done = [f for f in fl if f["id"] in got and got[f["id"]]["status"] != "returned"]
            head = t(lang, "st_day", date=d.strftime("%d.%m"), rel=(" · " + rel[(ref - d).days]) if (ref - d).days in rel else "", bar=_bar(len(done), len(fl)), n=len(done), total=len(fl))
            lines = [head]
            over = now_dt() > reports.deadline(st, d)
            if missing:
                lines.append(t(lang, "st_missing", n=len(missing)) + (" " + t(lang, "st_overdue") if over else ""))
                for k, f in enumerate(missing, 1):
                    lines.append(f"{k}. {esc(nm(f, lang))}" + (f"\n     {who[f['id']]}" if f["id"] in who else ""))
            if returned:
                lines.append(t(lang, "st_returned", n=len(returned)))
                for f in returned:
                    lines.append(f"• {esc(nm(f, lang))}" + (f"\n     {who[f['id']]}" if f["id"] in who else ""))
            if not missing and not returned:
                lines.append(t(lang, "st_all_ok"))
            blocks.append("\n".join(lines))
            if done:
                blocks.append(t(lang, "st_done", n=len(done), date=d.strftime("%d.%m")) + "\n<blockquote expandable>" + "\n".join(f"• {esc(nm(f, lang))} · {got[f['id']]['submitted_at'][11:16]}" for f in done) + "</blockquote>")
    own = [f for f in facs if f["id"] not in covered]
    if own:
        blocks.append(t(lang, "st_mine"))
    for f in own:
        lines = [f"🏥 <b>{esc(nm(f, lang))}</b>"]
        for d in dates:
            rep = reports.find(c, f["id"], d.isoformat())
            if rep:
                s_ = t(lang, "st_ret", why=esc(rep["return_reason"])) if rep["status"] == "returned" else t(lang, "st_sent", t=rep["submitted_at"][11:16])
            else:
                s_ = t(lang, "st_over") if now_dt() > reports.deadline(st, d) else t(lang, "st_none")
            lines.append(f"{d.strftime('%d.%m')}{(' · ' + rel[(ref - d).days]) if (ref - d).days in rel else ''} — {s_}")
        blocks.append("\n".join(lines))
    return blocks


def show_status(c, user, chat, has) -> None:
    lang = user["lang"]
    ems_regs = ems.user_regions(c, user["tg_id"])
    if not reports.user_facilities(c, user["tg_id"]) and not reports.user_regions(c, user["tg_id"]):
        if not ems_regs:
            return tg.send(chat, t(lang, "no_access"), main_kb(lang, has))
        d = ems.due_date()
        return tg.send(chat, "\n".join(t(lang, "ems_st_sent" if ems.sent_for(c, r["id"], d) else "ems_st_none", region=esc(nm(r, lang)), date=f"{d[8:10]}.{d[5:7]}.{d[:4]}") for r in ems_regs), main_kb(lang, has))
    msgs = _chunks(status_blocks(c, user, lang))
    for i, m in enumerate(msgs):
        tg.send(chat, m, main_kb(lang, has) if i == len(msgs) - 1 else None)


def show_history(c, user, chat, has) -> None:
    lang = user["lang"]
    rows = c.execute("""SELECT rep.id, rep.report_date, rep.version, rep.status, f.name_ru, f.name_uz FROM reports rep JOIN facilities f ON f.id=rep.facility_id
                        JOIN districts d ON d.id=f.district_id
                        WHERE f.id IN (SELECT facility_id FROM assignments WHERE tg_id=? AND active=1)
                           OR d.region_id IN (SELECT region_id FROM region_access WHERE tg_id=? AND active=1)
                        ORDER BY rep.report_date DESC, rep.id DESC LIMIT 10""", (user["tg_id"], user["tg_id"])).fetchall()
    if not rows:
        return tg.send(chat, t(lang, "hist_none"), main_kb(lang, has))
    kb = [[btn(t(lang, "hist_item", date=r["report_date"][5:].replace("-", "."), fac=nm(r, lang)[:28], ver=r["version"], st="↩️" if r["status"] == "returned" else "✅"), f"hi:{r['id']}")] for r in rows]
    tg.send(chat, t(lang, "hist_head"), ik(kb))


# ---------------------------------------------------------------- the daily report form
def indicator_list(c) -> list:
    return c.execute("SELECT code, name_ru, name_uz, short_ru, short_uz, hint_ru, hint_uz, required, parent_code, agg FROM indicators WHERE active=1 ORDER BY sort").fetchall()


def begin_submit(c, user, chat, has) -> None:
    lang = user["lang"]
    facs = reports.user_facilities(c, user["tg_id"])
    regs = reports.user_regions(c, user["tg_id"])
    ems_regs = ems.user_regions(c, user["tg_id"])
    if not facs and not regs:
        if ems_regs:
            return ems_begin(c, user, chat, has)
        return tg.send(chat, t(lang, "no_access"), main_kb(lang, has))
    url = webapp_url()
    if url and not ems_regs:      # Telegram gives a page opened from a button of the keyboard no data about the person (initData is empty): the page must be opened by an inline button of a message
        return tg.send(chat, t(lang, "web_open"), ik([[{"text": t(lang, "web_btn"), "web_app": {"url": url}}]]))
    if ems_regs:                                                                  # a person who sends both: the choice
        rows = [[btn("🚑 " + nm(r, lang)[:55], f"em:r:{r['id']}")] for r in ems_regs] + [[btn(t(lang, "my_region", name=nm(r, lang))[:60], f"sr:{r['id']}")] for r in regs] + [[btn(nm(f, lang)[:60], f"sf:{f['id']}")] for f in facs]
        return tg.send(chat, t(lang, "pick_fac_submit"), ik(rows))
    if len(facs) == 1 and not regs:
        return pick_facility(c, user, chat, facs[0]["id"])
    if not facs and len(regs) == 1:
        return pick_region_facility(c, user, chat, regs[0]["id"], 0)
    rows = [[btn(t(lang, "my_region", name=nm(r, lang))[:60], f"sr:{r['id']}")] for r in regs] + [[btn(nm(f, lang)[:60], f"sf:{f['id']}")] for f in facs]
    tg.send(chat, t(lang, "pick_fac_submit"), ik(rows))


def region_facilities(c, region_id: int) -> list:
    return c.execute("""SELECT f.id, f.name_ru, f.name_uz FROM facilities f JOIN districts d ON d.id=f.district_id
                        WHERE d.region_id=? AND f.active=1 AND d.active=1 ORDER BY f.name_ru""", (region_id,)).fetchall()


def facility_keyboard(lang: str, region_id: int, items, page: int, per: int = 10) -> dict:
    chunk = items[page * per:(page + 1) * per]
    rows = [[btn(nm(i, lang)[:60], f"sf:{i['id']}")] for i in chunk]
    nav = []
    if page > 0:
        nav.append(btn(t(lang, "prev"), f"sr:{region_id}:{page - 1}"))
    if (page + 1) * per < len(items):
        nav.append(btn(t(lang, "next"), f"sr:{region_id}:{page + 1}"))
    if nav:
        rows.append(nav)
    rows.append([btn(t(lang, "add_new"), f"sn:{region_id}")])
    return ik(rows)


def pick_region_facility(c, user, chat, region_id: int, page: int) -> None:
    """The person with access to a region sees its facilities (any district) and may add a new one at the bottom."""
    lang = user["lang"]
    if not any(r["id"] == region_id for r in reports.user_regions(c, user["tg_id"])):
        return tg.send(chat, t(lang, "fail", msg="У вас нет доступа к этому региону"))
    r = c.execute("SELECT * FROM regions WHERE id=?", (region_id,)).fetchone()
    items = region_facilities(c, region_id)
    set_state(c, user["tg_id"], "pick_region_fac", {"rid": region_id})
    text = t(lang, "pick_fac_region" if items else "no_fac_region", region=esc(nm(r, lang)))
    tg.send(chat, text, facility_keyboard(lang, region_id, items, page))


def pick_district_to_submit(c, user, chat, region_id: int, page: int) -> None:
    pick_region_facility(c, user, chat, region_id, page)


SUGGEST_PER_DAY = 10


def suggest_menu(c, user, chat, region_id: int) -> None:
    """The button under the list of facilities: the person proposes to add or to remove a facility. Nothing is changed here: the proposal waits in the section «Территории»
    of the site, where the administrators of the region add / remove / refuse."""
    lang = user["lang"]
    if not any(r["id"] == region_id for r in reports.user_regions(c, user["tg_id"])):
        return tg.send(chat, t(lang, "fail", msg="У вас нет доступа к этому региону"))
    tg.send(chat, t(lang, "sug_kind"), ik([[btn(t(lang, "sug_add"), f"sa:{region_id}:add")], [btn(t(lang, "sug_del"), f"sa:{region_id}:del")]]))


def suggest_delete_list(c, user, chat, region_id: int, page: int) -> None:
    lang = user["lang"]
    items = region_facilities(c, region_id)
    chunk = items[page * 10:(page + 1) * 10]
    rows = [[btn(nm(i, lang)[:60], f"pz:{i['id']}")] for i in chunk]
    nav = ([btn(t(lang, "prev"), f"sy:{region_id}:{page - 1}")] if page > 0 else []) + ([btn(t(lang, "next"), f"sy:{region_id}:{page + 1}")] if (page + 1) * 10 < len(items) else [])
    if nav:
        rows.append(nav)
    tg.send(chat, t(lang, "sug_del_pick") if items else t(lang, "no_fac_region", region=esc(nm(c.execute("SELECT * FROM regions WHERE id=?", (region_id,)).fetchone(), lang))), ik(rows) if rows else None)


def suggest_save(c, user, chat, region_id: int, kind: str, name: str, comment: str = "", facility_id=None) -> None:
    """One proposal of a person; at most SUGGEST_PER_DAY a day, the same open one is not repeated."""
    from . import xlsx_import
    lang = user["lang"]
    if not any(r["id"] == region_id for r in reports.user_regions(c, user["tg_id"])):
        return tg.send(chat, t(lang, "fail", msg="У вас нет доступа к этому региону"))
    name = " ".join(name.split())
    comment = " ".join(comment.split())[:500]
    if not 3 <= len(name) <= 200 or name.isdigit():
        return tg.send(chat, t(lang, "bad_name"))
    if kind == "add" and any(xlsx_import.fold(f["name_ru"]) == xlsx_import.fold(name) or xlsx_import.fold(f["name_uz"] or "") == xlsx_import.fold(name) for f in region_facilities(c, region_id)):
        return tg.send(chat, t(lang, "sug_exists"))
    if c.execute("SELECT COUNT(*) FROM facility_proposals WHERE tg_id=? AND created_at >= ?", (user["tg_id"], today().isoformat())).fetchone()[0] >= SUGGEST_PER_DAY:
        return tg.send(chat, t(lang, "sug_limit", n=SUGGEST_PER_DAY))
    if any(xlsx_import.fold(x["name"]) == xlsx_import.fold(name) for x in c.execute("SELECT name FROM facility_proposals WHERE status='new' AND region_id=? AND kind=? AND (facility_id IS ?)", (region_id, kind, facility_id))):
        return tg.send(chat, t(lang, "sug_dup"))
    c.execute("INSERT INTO facility_proposals(region_id, kind, name, facility_id, comment, tg_id, created_at) VALUES (?,?,?,?,?,?,?)", (region_id, kind, name, facility_id, comment, user["tg_id"], now()))
    set_state(c, user["tg_id"])
    tg.send(chat, t(lang, "sug_sent"), main_kb(lang, True))
    notify_admins_new_proposal(c, user, region_id, kind, name, comment)


def notify_admins_new_proposal(c, user, region_id: int, kind: str, name: str, comment: str) -> None:
    """The people who may manage the territories of that region (the super administrators and the administrators with the section «Территории» of that region)."""
    r = c.execute("SELECT name_ru FROM regions WHERE id=?", (region_id,)).fetchone()
    who = " ".join(x for x in (user["first_name"], user["last_name"]) if x) or user["username"] or user["tg_id"]
    text = (f"📝 <b>Предложение: {'добавить' if kind == 'add' else 'удалить'} учреждение</b>\n{esc(r['name_ru'])} / <b>{esc(name)}</b>\n" + (f"Комментарий: {esc(comment)}\n" if comment else "")
            + f"От: {esc(who)} (Telegram ID {user['tg_id']}). Решите в разделе «Территории» на сайте.")
    for s in c.execute("SELECT * FROM staff WHERE active=1 AND tg_id != '' AND (role='super_admin' OR (role='admin' AND can_manage_territories=1))").fetchall():
        if s["role"] == "admin" and not c.execute("SELECT 1 FROM staff_scope WHERE staff_id=? AND region_id=?", (s["id"], region_id)).fetchone():
            continue
        tg.send(s["tg_id"], text)


def pick_facility_to_submit(c, user, chat, district_id: int, page: int) -> None:
    lang = user["lang"]
    d = c.execute("SELECT * FROM districts WHERE id=? AND active=1", (district_id,)).fetchone()
    if not d or not any(r["id"] == d["region_id"] for r in reports.user_regions(c, user["tg_id"])):
        return tg.send(chat, t(lang, "fail", msg="У вас нет доступа к этому району"))
    fs = c.execute("SELECT id, name_ru, name_uz FROM facilities WHERE district_id=? AND active=1 ORDER BY name_ru", (district_id,)).fetchall()
    if not fs:
        return tg.send(chat, t(lang, "no_facilities", district=esc(nm(d, lang))))
    set_state(c, user["tg_id"], "pick_facility", {"did": district_id})
    if len(fs) == 1:
        return pick_facility(c, user, chat, fs[0]["id"])
    paged(chat, lang, t(lang, "pick_facility", district=esc(nm(d, lang))), fs, "sf:", page, f"sg:{district_id}")


def fold(x: str) -> str:
    return " ".join(str(x).lower().replace("ё", "е").replace("ў", "у").replace("қ", "к").replace("ғ", "г").replace("ҳ", "х").split())


def find_named(rows, q: str) -> list:
    q = fold(q)
    exact = [r for r in rows if q in (fold(r["name_ru"]), fold(r["name_uz"] or ""))]
    return exact or [r for r in rows if q and (q in fold(r["name_ru"]) or q in fold(r["name_uz"] or ""))]


def parse_user_date(text: str):
    m = re.fullmatch(r"\s*(\d{1,2})[.\-/ ](\d{1,2})(?:[.\-/ ](\d{2}|\d{4}))?\s*", text) or None
    if m:
        dd, mm, yy = int(m.group(1)), int(m.group(2)), m.group(3)
        yy = today().year if not yy else (2000 + int(yy) if len(yy) == 2 else int(yy))
    else:
        m = re.fullmatch(r"\s*(\d{4})-(\d{2})-(\d{2})\s*", text)
        if not m:
            return None
        yy, mm, dd = int(m.group(1)), int(m.group(2)), int(m.group(3))
    try:
        return date(yy, mm, dd)
    except ValueError:
        return None


def scope_of(c, user, scope: str):
    """(pseudo-user for the export, filters, title) of a download scope 'r<region>' / 'f<facility>' the person really has access to; None otherwise."""
    kind, ident = scope[:1], scope[1:]
    if not ident.isdigit():
        return None
    ident = int(ident)
    if kind == "r":
        r = next((x for x in reports.user_regions(c, user["tg_id"]) if x["id"] == ident), None)
        if not r:
            return None
        return {"id": 0, "role": "viewer", "regions": [ident], "name": "Telegram"}, {"region_id": ident}, nm(r, user["lang"])
    if kind == "f" and reports.access(c, user["tg_id"], ident):
        f = reports.facility_info(c, ident)
        return {"id": 0, "role": "viewer", "regions": [f["region_id"]], "name": "Telegram"}, {"facility_id": ident}, nm(f, user["lang"])
    return None


def start_download(c, user, chat, has) -> None:
    """'Download the summary': the region(s) of the person (or the facilities they report for), a date, a format."""
    lang = user["lang"]
    regs, facs = reports.user_regions(c, user["tg_id"]), reports.user_facilities(c, user["tg_id"])
    scopes = [(f"r{r['id']}", t(lang, "dl_region", name=nm(r, lang))) for r in regs] + [(f"f{f['id']}", t(lang, "dl_fac", name=nm(f, lang))) for f in facs[:8]]
    if not scopes:
        return tg.send(chat, t(lang, "no_access"), main_kb(lang, has))
    if len(scopes) == 1:
        return ask_download_date(c, user, chat, scopes[0][0])
    tg.send(chat, t(lang, "dl_pick"), ik([[btn(label[:60], f"dr:{sc}")] for sc, label in scopes]))


def ask_download_date(c, user, chat, scope: str) -> None:
    lang = user["lang"]
    sc = scope_of(c, user, scope)
    if not sc:
        return tg.send(chat, t(lang, "fail", msg="Нет доступа"))
    set_state(c, user["tg_id"], "dl_date", {"scope": scope})
    due = reports.due_day(all_settings(c))                              # today, or yesterday when the reports are collected the next morning
    tg.send(chat, t(lang, "dl_date" if due == today() else "dl_date_y", scope=esc(sc[2])), ik([[download_button(lang, scope, due)]]))


def download_button(lang: str, scope: str, due: date) -> dict:
    return btn(t(lang, "dl_today" if due == today() else "yday_btn", d=due.strftime("%d.%m")), f"dd:{scope}:{due.isoformat()}")


def download_early(c, chat, lang: str, sc, scope: str, d: date) -> bool:
    """The day is over the one the reports are collected for now and nobody has reported it yet: say when it is due and offer the day there is. True when it was said."""
    from . import stats
    st = all_settings(c)
    due = reports.due_day(st)
    if not due < d <= today() or stats.kpis(c, sc[0], d.isoformat(), d.isoformat(), **sc[1])["reported"]:
        return False
    tg.send(chat, t(lang, "dl_early", date=d.strftime("%d.%m"), until=reports.deadline(st, d).strftime("%d.%m, %H:%M"), due=due.strftime("%d.%m")), ik([[download_button(lang, scope, due)]]))
    return True


def download_format(c, user, chat, scope: str, d: str) -> None:
    lang = user["lang"]
    sc = scope_of(c, user, scope)
    if not sc:
        return tg.send(chat, t(lang, "fail", msg="Нет доступа"))
    if download_early(c, chat, lang, sc, scope, reports.parse_date(d)):
        return
    set_state(c, user["tg_id"])
    tg.send(chat, t(lang, "dl_fmt", scope=esc(sc[2]), date=d), ik([[btn("📊 Excel", f"dx:{scope}:{d}:xlsx"), btn("📄 PDF", f"dx:{scope}:{d}:pdf")]]))


def deliver_download(c, user, chat, scope: str, d: str, fmt: str) -> None:
    from . import exports, stats
    lang = user["lang"]
    sc = scope_of(c, user, scope)           # the right is checked again here: a forged button gets nothing
    if not sc or fmt not in ("xlsx", "pdf"):
        return tg.send(chat, t(lang, "fail", msg="Нет доступа"))
    pseudo, flt, title = sc
    try:
        dd = date.fromisoformat(d)
    except ValueError:
        return tg.send(chat, t(lang, "bad_date"))
    if dd > today():
        return tg.send(chat, t(lang, "date_future"))
    if download_early(c, chat, lang, sc, scope, dd):
        return
    n = stats.kpis(c, pseudo, d, d, **flt)["reported"]
    if not n:
        return tg.send(chat, t(lang, "dl_none", date=d, scope=esc(title)))
    tg.send(chat, t(lang, "dl_wait"))
    data = exports.xlsx(c, pseudo, d, d, kind="daily", lang=lang, **flt) if fmt == "xlsx" else exports.pdf(c, pseudo, d, d, kind="daily", lang=lang, **flt)
    ok, err = tg.send_document(chat, data, exports.filename(lang, d, d, fmt), t(lang, "dl_caption", scope=esc(title), date=d, n=n))
    if not ok:
        tg.send(chat, t(lang, "dl_fail", why=esc(err)))
    else:
        from .db import audit
        audit(c, "export.bot", "export", fmt, {"scope": scope, "date": d}, actor="telegram " + user["tg_id"])


def pick_text(c, user, chat, st: dict, text: str, has: bool) -> None:
    """A name typed instead of pressing a button: a district, a facility or a date."""
    lang, tid, data = user["lang"], user["tg_id"], st["data"]
    if st["state"] == "dl_date":
        word = fold(text)
        d = today() if word in ("сегодня", "бугун") else today() - timedelta(days=1) if word in ("вчера", "кеча") else parse_user_date(text)
        if not d:
            return tg.send(chat, t(lang, "bad_date"))
        if d > today():
            return tg.send(chat, t(lang, "date_future"))
        return download_format(c, user, chat, data["scope"], d.isoformat())
    if st["state"] == "pick_date_text":
        word = fold(text)
        d = today() if word in ("сегодня", "бугун") else today() - timedelta(days=1) if word in ("вчера", "кеча") else parse_user_date(text)
        if not d:
            return tg.send(chat, t(lang, "bad_date"))
        if d > today():
            return tg.send(chat, t(lang, "date_future"))
        return pick_date(c, user, chat, data["fid"], d.isoformat())
    if st["state"] == "suggest_add":
        return suggest_save(c, user, chat, data["rid"], "add", text)
    if st["state"] == "suggest_reason":
        skip = text == t(lang, "sug_skip")
        return suggest_save(c, user, chat, data["rid"], "remove", data["name"], "" if skip else text, data["fid"])
    if st["state"] == "pick_region_fac":
        found = find_named(region_facilities(c, data["rid"]), text)
        if not found:
            return tg.send(chat, t(lang, "bad_find", q=esc(text[:40])), facility_keyboard(lang, data["rid"], region_facilities(c, data["rid"]), 0))
        if len(found) == 1:
            return pick_facility(c, user, chat, found[0]["id"])
        return tg.send(chat, t(lang, "many_found", n=len(found)), ik([[btn(nm(r, lang)[:60], f"sf:{r['id']}")] for r in found[:10]]))
    if st["state"] == "pick_district":
        rows = c.execute("SELECT id, name_ru, name_uz FROM districts WHERE region_id=? AND active=1 ORDER BY name_ru", (data["rid"],)).fetchall()
        found, prefix, nxt = find_named(rows, text), "sg:", None
    else:
        rows = c.execute("SELECT id, name_ru, name_uz FROM facilities WHERE district_id=? AND active=1 ORDER BY name_ru", (data["did"],)).fetchall()
        found, prefix = find_named(rows, text), "sf:"
    if not found:
        return tg.send(chat, t(lang, "bad_find", q=esc(text[:40])))
    if len(found) == 1:
        return pick_district_to_facility(c, user, chat, found[0]["id"]) if prefix == "sg:" else pick_facility(c, user, chat, found[0]["id"])
    tg.send(chat, t(lang, "many_found", n=len(found)), ik([[btn(nm(r, lang)[:60], f"{prefix}{r['id']}")] for r in found[:10]]))


def pick_district_to_facility(c, user, chat, district_id: int) -> None:
    pick_facility_to_submit(c, user, chat, district_id, 0)


def pick_facility(c, user, chat, fid: int, message_id=None) -> None:
    lang = user["lang"]
    st = all_settings(c)
    if not reports.access(c, user["tg_id"], fid):
        return tg.send(chat, t(lang, "fail", msg="У вас нет прав отправлять отчёт за это учреждение"))
    reports.pin(c, user["tg_id"], fid)                                  # the facility the person picked becomes «theirs»: the reminders come for it
    f = reports.facility_info(c, fid)
    now_d = reports.due_day(all_settings(c))                             # today, or yesterday when the reports are collected the next morning
    rep = reports.find(c, fid, now_d.isoformat())
    sent = rep is not None and rep["status"] != "returned"
    label = t(lang, ("today_btn" if now_d == today() else "yday_btn") + ("_sent" if sent else ""), d=now_d.strftime("%d.%m"))
    set_state(c, user["tg_id"], "pick_date_text", {"fid": fid})        # a typed date is understood too
    tg.send(chat, f"🏥 <b>{esc(nm(f, lang))}</b>\n\n" + t(lang, "pick_date" if now_d == today() else "pick_yday"), ik([[btn(label, f"sd:{fid}:{now_d.isoformat()}")]]))


def pick_date(c, user, chat, fid: int, d: str) -> None:
    lang = user["lang"]
    st = all_settings(c)
    if not reports.access(c, user["tg_id"], fid):
        return tg.send(chat, t(lang, "fail", msg="У вас нет прав отправлять отчёт за это учреждение"))
    rep = reports.find(c, fid, d)
    values = {}
    if rep is None and date.fromisoformat(d) not in reports.allowed_dates(st):
        dates = reports.allowed_dates(st)
        return tg.send(chat, t(lang, "date_range", date=d, from_=dates[-1].strftime("%d.%m.%Y"), to=dates[0].strftime("%d.%m.%Y")), main_kb(lang, True))
    if rep:
        if not reports.user_can_edit(rep, st):
            return tg.send(chat, t(lang, "exists_locked", date=d, sent=rep["submitted_at"][:16]), main_kb(lang, True))
        values = reports.answers_of(c, rep)
        note = t(lang, "returned", why=esc(rep["return_reason"])) if rep["status"] == "returned" else t(lang, "exists_edit", date=d, ver=rep["version"])
        tg.send(chat, note)
    codes = [i["code"] for i in indicator_list(c)]
    beds, since = q8.passport(c, fid, d)
    if beds and not rep and since[:7] == d[:7] and all(k in codes for k in q8.PASSPORT):      # the beds are asked once; they are looked at again with the first report of a month
        values.update(beds)
        codes = [k for k in codes if k not in q8.PASSPORT]
        tg.send(chat, t(lang, "beds_kept", date=f"{since[8:10]}.{since[5:7]}", items="\n".join(f"• {esc(short_nm(i, lang))}: <b>{beds[i['code']]}</b>" for i in indicator_list(c) if i["code"] in beds)))
    set_state(c, user["tg_id"], "form", {"fid": fid, "date": d, "codes": codes, "idx": 0, "values": dict(values), "orig": dict(values) if rep else None, "fix": bool(rep)})
    ask(c, user, chat, get_state(c, user["tg_id"])["data"])


# the answer that limits another one is read from the rules of the system («a <= b», an error): the person is told at once, at the question (the rules refuse a larger number anyway).
# The rules are edited on the site, so the questionnaire needs no change in the code.
def bounds(c) -> dict:
    out = {}
    for r in c.execute("SELECT expr FROM rules WHERE active=1 AND kind='error'"):
        m = re.fullmatch(r"\s*([a-z][a-z0-9_]*)\s*<=\s*([a-z][a-z0-9_]*)\s*", r["expr"])
        if m:
            out[m.group(1)] = m.group(2)
    return out


def bound_of(c, data: dict, code: str):
    """(the limit, the number of the question it was given at) when the answer to the limiting question is already known."""
    b = bounds(c).get(code)
    if b and b in data["codes"] and data["values"].get(b) is not None:
        return data["values"][b], data["codes"].index(b) + 1
    return None


def note_on(c) -> bool:
    """The last question of the form: a confidential message for the Ministry. It can be switched off on the site."""
    return all_settings(c)["note_enabled"] == "1"


def short_nm(ind, lang: str) -> str:
    """The short name of a question of the new questionnaire (its questions are whole sentences), the full one of the old and of the added ones."""
    s = (lat(ind["short_uz"]) if lang == "uz" else ind["short_ru"]) if ind["code"] in q8.CODES else ""
    return s if s and nm(ind, lang).rstrip().endswith("?") else nm(ind, lang)


def question_text(c, lang: str, fac: str, date: str, i: int, n: int, ind, old=None, bound=None, parent=None) -> str:
    """The message of one question: where we are, the question, what it adds to («of them»: the question and its answer), its hint (when the hints are on), a limit when one applies
    and is not the same as that, the current value when there is one."""
    bar = "▰" * (i + 1) + "▱" * (n - i - 1)
    text = t(lang, "form_head", fac=fac, date=date, i=i + 1, n=n, bar=bar, name=esc(q8.when(nm(ind, lang), date, lang, today())))
    if parent:
        text += "\n\n" + t(lang, "q_parent", n=parent[0], name=esc(parent[1]), v=parent[2])
    hint = (lat(ind["hint_uz"]) if lang == "uz" else ind["hint_ru"]) if all_settings(c)["q_hints"] == "1" else ""
    if hint:
        text += ("\n" if parent else "\n\n") + "\n".join("<i>" + esc(x) + "</i>" for x in hint.split("\n"))
    if bound and not (parent and bound[1] == parent[0]):
        text += "\n\n" + t(lang, "q_limit", n=bound[1], v=bound[0])
    if old is not None:
        text += ("\n" if (bound or parent or hint) else "\n\n") + t(lang, "q_old", old=old)
    return text


def parent_of(c, data: dict, ind, lang: str):
    """(number, name, answer) of the question that this one is an addition to, when it is asked in this form."""
    p = ind["parent_code"]
    if not p or p not in data["codes"]:
        return None
    row = c.execute("SELECT name_ru, name_uz FROM indicators WHERE code=?", (p,)).fetchone()
    v = data["values"].get(p)
    return (data["codes"].index(p) + 1, nm(row, lang), "—" if v is None else v)


def questionnaire_preview(c, lang: str) -> dict:
    """What the bot sends for every question (and for the last one) in this language: for the page where the questionnaire is edited."""
    inds = indicator_list(c)
    codes = [i["code"] for i in inds]
    bd = bounds(c)
    last = note_on(c)
    n = len(inds) + (1 if last else 0)
    items = []
    for k, ind in enumerate(inds):
        b = bd.get(ind["code"])
        bound = ("…", codes.index(b) + 1) if b in codes and codes.index(b) < k else None
        par = None
        if ind["parent_code"] in codes and codes.index(ind["parent_code"]) < k:
            prow = next(x for x in inds if x["code"] == ind["parent_code"])
            par = (codes.index(ind["parent_code"]) + 1, nm(prow, lang), "…")
        items.append({"code": ind["code"], "parent": ind["parent_code"], "text": question_text(c, lang, t(lang, "preview_fac"), reports.due_day(all_settings(c)).isoformat(), k, n, ind, None, bound, par), "required": bool(ind["required"])})
    if last:
        items.append({"code": "__note", "text": t(lang, "note_q", fac=t(lang, "preview_fac"), date=reports.due_day(all_settings(c)).isoformat(), i=n, n=n, bar="▰" * n), "required": False})
    return {"items": items, "lang": lang, "n": n}


def ask(c, user, chat, data: dict) -> None:
    """One question and nothing else: where we are, the question itself, a limit when one applies, the current value when there is one.
    «Write a number» is the placeholder of the input field, not a line of text."""
    lang = user["lang"]
    inds = {i["code"]: i for i in indicator_list(c)}
    i = data["idx"]
    ind = inds[data["codes"][i]]
    f = reports.facility_info(c, data["fid"])
    old = data["values"].get(ind["code"])
    n = len(data["codes"]) + (1 if note_on(c) else 0)           # the numbers plus the last, optional message for the Ministry (when it is on)
    text = question_text(c, lang, esc(nm(f, lang)), data["date"], i, n, ind, old, bound_of(c, data, ind["code"]), parent_of(c, data, ind, lang))
    rows = ([[{"text": f"{t(lang, 'keep')}: {old}"}]] if old is not None else []) + ([[{"text": t(lang, "skip_q")}]] if not ind["required"] else []) + [[{"text": t(lang, "back")}, {"text": t(lang, "cancel")}]]
    tg.send(chat, text, {"keyboard": rows, "resize_keyboard": True, "input_field_placeholder": t(lang, "q_placeholder")})


def fill_zeros(c, values: dict) -> set:
    """The questions that have nothing to ask (no beds — nobody lies on them; nobody lies — nobody is severe) get 0; returns their codes."""
    inds = indicator_list(c)
    active, out = {i["code"] for i in inds}, set()
    for i in inds:
        if q8.FRESH in active and q8.is_zero(i["code"], i["parent_code"], values, active):
            values[i["code"]] = 0
            out.add(i["code"])
    return out


def step_from(c, data: dict, idx: int, step: int) -> int:
    """The next question to ask from this place on: the ones that are 0 anyway are passed over (forwards and backwards)."""
    skip = fill_zeros(c, data["values"])
    while 0 < idx < len(data["codes"]) and data["codes"][idx] in skip:
        idx += step
    return idx


def form_input(c, user, chat, st: dict, text: str, has: bool) -> None:
    lang, tid, data = user["lang"], user["tg_id"], st["data"]
    if st["state"] in ("note", "note_text") or (st["state"] == "edit_field" and data.get("edit_code") == "__note"):
        return note_input(c, user, chat, st, text)
    if text == t(lang, "back") and st["state"] == "form":
        if data["idx"] > 0:
            data["idx"] = step_from(c, data, data["idx"] - 1, -1)
            set_state(c, tid, "form", data)
            return ask(c, user, chat, data)
        return
    if text == t(lang, "back") and st["state"] == "edit_field":
        return preview(c, user, chat, data)
    code = data["codes"][data["idx"]] if st["state"] == "form" else data["edit_code"]
    s = text.replace(" ", "")
    if text.startswith(t(lang, "keep")) and data["values"].get(code) is not None:
        s = str(data["values"][code])
    if text == t(lang, "skip_q") and not (c.execute("SELECT required FROM indicators WHERE code=?", (code,)).fetchone() or {"required": 1})["required"]:     # an optional question may be left empty
        data["values"].pop(code, None)
        s = None
    elif not s.isdigit():
        return tg.send(chat, t(lang, "bad_number"))
    bd = bound_of(c, data, code) if s is not None else None
    if bd and int(s) > bd[0]:
        tg.send(chat, t(lang, "q_over", v=bd[0], n=bd[1]))
        return ask(c, user, chat, data) if st["state"] == "form" else tg.send(chat, t(lang, "q_limit", n=bd[1], v=bd[0]))
    if s is not None:
        data["values"][code] = int(s)
    if st["state"] == "form":
        data["idx"] = step_from(c, data, data["idx"] + 1, 1)
        if data["idx"] < len(data["codes"]):
            set_state(c, tid, "form", data)
            return ask(c, user, chat, data)
        if not note_on(c):                                      # the last question is switched off: straight to the check
            set_state(c, tid, "preview", data)
            return preview(c, user, chat, data)
        set_state(c, tid, "note", data)                         # the last question: an optional confidential message for the Ministry
        return ask_note(c, user, chat, data)
    fill_zeros(c, data["values"])
    set_state(c, tid, "preview", data)
    preview(c, user, chat, data)


# ---------------------------------------------------------------- the ambulance service: seven numbers for a region
def ems_begin(c, user, chat, has) -> None:
    """The sender of the ambulance service sends for every region: the regions as buttons, ✅ where today's summary is in already."""
    lang = user["lang"]
    regs = ems.user_regions(c, user["tg_id"])
    if not regs:
        return tg.send(chat, t(lang, "no_access"), main_kb(lang, has))
    d = ems.due_date()
    sent = {r["region_id"] for r in c.execute("SELECT region_id FROM ems_reports WHERE report_date=?", (d,))}
    btns = [btn(("✅ " if r["id"] in sent else "▫️ ") + nm(r, lang)[:28], f"em:r:{r['id']}") for r in regs]
    rows = [btns[i:i + 2] for i in range(0, len(btns), 2)] + [[btn(t(lang, "ems_tpl"), "em:tpl")]]
    tg.send(chat, t(lang, "ems_regions", date=f"{d[8:10]}.{d[5:7]}.{d[:4]}", n=len(sent & {r["id"] for r in regs}), total=len(regs)), ik(rows))


def ems_pick_date(c, user, chat, rid: int) -> None:
    lang = user["lang"]
    r = next((x for x in ems.user_regions(c, user["tg_id"]) if x["id"] == rid), None)
    if not r:
        return tg.send(chat, t(lang, "no_access"))
    d0, d1 = today() - timedelta(days=1), today() - timedelta(days=2)
    f = lambda d: f"{d.day:02d}.{d.month:02d}"
    tg.send(chat, t(lang, "ems_pick", region=esc(nm(r, lang))), ik([[btn(t(lang, "ems_today", d=f(d0)), f"em:d:{rid}:{d0.isoformat()}")], [btn(t(lang, "ems_yday", d=f(d1)), f"em:d:{rid}:{d1.isoformat()}")]]))


def ems_start(c, user, chat, rid: int, d: str) -> None:
    lang = user["lang"]
    if not any(x["id"] == rid for x in ems.user_regions(c, user["tg_id"])) or d > today().isoformat():
        return tg.send(chat, t(lang, "no_access"))
    have = ems.get_report(c, rid, d)
    data = {"rid": rid, "date": d, "idx": 0, "codes": [q["code"] for q in ems.questions(c)], "values": dict(have["values"]) if have else {}}
    set_state(c, user["tg_id"], "ems", data)
    ems_ask(c, user, chat, data)


def ems_ask(c, user, chat, data: dict) -> None:
    lang = user["lang"]
    qs = {q["code"]: q for q in ems.questions(c)}
    i, codes = data["idx"], data["codes"]
    q = qs[codes[i]]
    r = c.execute("SELECT name_ru, name_uz FROM regions WHERE id=?", (data["rid"],)).fetchone()
    text = t(lang, "form_head", fac="🚑 " + esc(nm(r, lang)), date=data["date"], i=i + 1, n=len(codes), bar="▰" * (i + 1) + "▱" * (len(codes) - i - 1), name=esc(ems.name(q, lang)))
    p = q["parent_code"]
    if p and p in codes:
        v = data["values"].get(p)
        text += "\n\n" + t(lang, "q_parent", n=codes.index(p) + 1, name=esc(ems.name(qs[p], lang)), v="—" if v is None else v)
    bd = ems.bound_of(data["values"], codes, q["code"])
    if bd and not (p and bd[1] == codes.index(p) + 1):
        text += "\n\n" + t(lang, "q_limit", n=bd[1], v=bd[0])
    old = data["values"].get(q["code"])
    if old is not None:
        text += "\n\n" + t(lang, "q_old", old=old)
    rows = ([[{"text": f"{t(lang, 'keep')}: {old}"}]] if old is not None else []) + [[{"text": t(lang, "back")}, {"text": t(lang, "cancel")}]]
    tg.send(chat, text, {"keyboard": rows, "resize_keyboard": True, "input_field_placeholder": t(lang, "q_placeholder")})


def ems_input(c, user, chat, st: dict, text: str, has: bool) -> None:
    lang, tid, data = user["lang"], user["tg_id"], st["data"]
    if text == t(lang, "back"):
        if data["idx"] > 0:
            data["idx"] -= 1
            set_state(c, tid, "ems", data)
            return ems_ask(c, user, chat, data)
        return
    code = data["codes"][data["idx"]]
    s = text.replace(" ", "")
    if text.startswith(t(lang, "keep")) and data["values"].get(code) is not None:
        s = str(data["values"][code])
    if not s.isdigit():
        return tg.send(chat, t(lang, "bad_number"))
    bd = ems.bound_of(data["values"], data["codes"], code)
    if bd and int(s) > bd[0]:
        tg.send(chat, t(lang, "q_over", v=bd[0], n=bd[1]))
        return ems_ask(c, user, chat, data)
    data["values"][code] = int(s)
    data["idx"] += 1
    if data["idx"] < len(data["codes"]):
        set_state(c, tid, "ems", data)
        return ems_ask(c, user, chat, data)
    set_state(c, tid, "ems_preview", data)
    ems_preview(c, user, chat, data)


def ems_preview(c, user, chat, data: dict) -> None:
    lang = user["lang"]
    qs = ems.questions(c)
    r = c.execute("SELECT name_ru, name_uz FROM regions WHERE id=?", (data["rid"],)).fetchone()
    lines = "\n".join(f"{k}. {esc(ems.name(q, lang))}: <b>{data['values'].get(q['code'], '—')}</b>" for k, q in enumerate(qs, 1))
    text = t(lang, "ems_preview", region=esc(nm(r, lang)), date=data["date"], lines=lines)
    errs = ems.check(c, data["values"], lang)
    if errs:
        text += t(lang, "errors", items="\n".join("• " + esc(e) for e in errs))
    rows = ([] if errs else [[btn(t(lang, "ems_send"), "em:ok")]]) + [[btn(t(lang, "ems_fix"), "em:ch")], [btn(t(lang, "cancel"), "em:no")]]
    tg.send(chat, text, ik(rows))


def ems_callback(c, user, chat, p: list, has: bool) -> None:
    lang, tid = user["lang"], user["tg_id"]
    if p[1] == "tpl":
        if not ems.user_regions(c, tid):
            return tg.send(chat, t(lang, "no_access"))
        tg.send_document(chat, ems.template_xlsx(c, lang), "tez_yordam_shablon.xlsx" if lang == "uz" else "skoraya_shablon.xlsx", t(lang, "ems_tpl_cap"))
        return
    if p[1] == "r" and len(p) > 2 and p[2].isdigit():
        return ems_pick_date(c, user, chat, int(p[2]))
    if p[1] == "d" and len(p) > 3 and p[2].isdigit():
        return ems_start(c, user, chat, int(p[2]), p[3])
    st = get_state(c, tid)
    data = st["data"]
    if st["state"] not in ("ems", "ems_preview") or "rid" not in data:
        return
    if p[1] == "no":
        set_state(c, tid)
        return tg.send(chat, t(lang, "cancelled"), main_kb(lang, has))
    if p[1] == "ch":
        data["idx"] = 0
        set_state(c, tid, "ems", data)
        return ems_ask(c, user, chat, data)
    if p[1] == "ok" and st["state"] == "ems_preview":
        if not any(x["id"] == data["rid"] for x in ems.user_regions(c, tid)):
            return tg.send(chat, t(lang, "no_access"))
        try:
            res = ems.save_report(c, data["rid"], data["date"], data["values"], tid)
        except ems.EmsError as e:
            return tg.send(chat, t(lang, "fail", msg=esc(e.message)))
        set_state(c, tid)
        r = c.execute("SELECT name_ru, name_uz FROM regions WHERE id=?", (data["rid"],)).fetchone()
        tg.send(chat, t(lang, "ems_replaced" if res["replaced"] else "ems_saved", date=data["date"], region=esc(nm(r, lang))), main_kb(lang, has))
        if len(ems.user_regions(c, tid)) > 1:
            ems_begin(c, user, chat, has)                                      # the next region


NOTE_MAX = 1000


def send_ministry_reply(c, root, text: str) -> tuple[bool, str]:
    """The Ministry's answer to a message of the person, with the button that continues the dialogue."""
    u = c.execute("SELECT lang FROM tg_users WHERE tg_id=?", (root["tg_id"],)).fetchone()
    lang = (u["lang"] if u else None) or "uz"
    quote = esc(root["text"][:120] + ("…" if len(root["text"]) > 120 else ""))
    return tg.send(root["tg_id"], t(lang, "mr_in", text=esc(text), quote=quote), ik([[btn(t(lang, "mr_btn"), f"mr:{root['id']}")]]))


def mreply_input(c, user, chat, st: dict, text: str, has: bool) -> None:
    """The person's answer to the Ministry: it is added to the same dialogue, which the Ministry reads on the site."""
    lang, tid = user["lang"], user["tg_id"]
    root = c.execute("SELECT * FROM ministry_messages WHERE id=? AND tg_id=?", (st["data"].get("thread"), tid)).fetchone()
    if not root:
        set_state(c, tid)
        return tg.send(chat, t(lang, "fail", msg="—"), main_kb(lang, has))
    if len(text) > NOTE_MAX:
        return tg.send(chat, t(lang, "note_long", n=NOTE_MAX, now=len(text)))
    c.execute("INSERT INTO ministry_messages(facility_id, report_date, tg_id, sender, text, created_at, direction, thread_id) VALUES (?,?,?,?,?,?, 'in', ?)",
              (root["facility_id"], root["report_date"], tid, reports.by_tg(user)["name"], text.strip(), now(), root["id"]))
    set_state(c, tid)
    tg.send(chat, t(lang, "mr_sent"), main_kb(lang, has))


def ask_note(c, user, chat, data: dict) -> None:
    """The last question: is there a message for the Ministry? Two buttons under the question itself: «there is» asks for the text, «no» goes on by itself (many took the old «skip» for
    a field to fill in). A text typed instead of pressing is understood as well."""
    lang = user["lang"]
    n = len(data["codes"]) + 1
    f = reports.facility_info(c, data["fid"])
    text = t(lang, "note_q", fac=esc(nm(f, lang)), date=data["date"], i=n, n=n, bar="▰" * n)
    if data.get("note"):
        text += "\n\n" + t(lang, "note_now", text=esc(data["note"][:300]))
    tg.send(chat, text, ik([[btn(t(lang, "note_yes"), "nt:y"), btn(t(lang, "note_no"), "nt:n")], [btn(t(lang, "back"), "nt:b"), btn(t(lang, "cancel"), "nt:c")]]))


def ask_note_text(c, user, chat, data: dict) -> None:
    lang = user["lang"]
    tg.send(chat, t(lang, "note_text_q"), ik([[btn(t(lang, "back"), "nt:b"), btn(t(lang, "cancel"), "nt:c")]]))


_NO_PHRASES = {"нет", "нету", "не", "нет сообщений", "нет сообщения", "нету сообщений", "сообщений нет", "нет замечаний", "замечаний нет", "нет проблем", "проблем нет", "нет вопросов", "вопросов нет",
               "ничего", "нет ничего", "не надо", "не нужно", "нет спасибо", "нет, спасибо", "отсутствует", "no", "-", "—", "–", ".", "yoq", "yo'q", "yoq xabar", "xabar yoq", "xabar yo'q", "yo'q xabar",
               "izoh yoq", "izoh yo'q", "muammo yoq", "muammo yo'q", "yoq rahmat", "yo'q rahmat", "ёк", "йўқ", "йук", "хабар йўқ", "хабар йук", "хабар ёк"}


def says_no(text: str) -> bool:
    """Only a text that says nothing but «there is nothing to write» («нет», «нет сообщений», «yo‘q»): it is the answer to the question, not a message for the Ministry. A real message that
    happens to begin with «нет» («Нет воды в отделении») stays a message."""
    x = re.sub(r"[ʻʼ’‘`´]", "'", text.strip().lower()).strip(" .!,;")
    return x in _NO_PHRASES or x.replace(",", "") in _NO_PHRASES


_OLD_NO = ("✅ Нет сообщения", "✅ Xabar yo‘q")                       # the first version of the button: it may still be on a screen


def note_action(c, user, chat, st: dict, action: str) -> None:
    """The three things a person does at this step: «there is a message» (asks for the text), «none» (goes on to the check) and «back»."""
    lang, tid, data = user["lang"], user["tg_id"], st["data"]
    typing = st["state"] == "note_text"
    if action == "back":
        if typing:
            set_state(c, tid, "edit_field" if data.get("note_edit") else "note", data)
            return ask_note(c, user, chat, data)
        if st["state"] == "edit_field":
            return preview(c, user, chat, data)
        data["idx"] = len(data["codes"]) - 1
        set_state(c, tid, "form", data)
        return ask(c, user, chat, data)
    if action == "no":
        data["note"] = ""
        data.pop("note_edit", None)
        set_state(c, tid, "preview", data)
        return preview(c, user, chat, data)
    data["note_edit"] = st["state"] == "edit_field"                     # «yes»
    set_state(c, tid, "note_text", data)
    ask_note_text(c, user, chat, data)


def note_input(c, user, chat, st: dict, text: str) -> None:
    """The message for the Ministry. First «is there one?» (the buttons under the question, or the same words typed); then the text itself, free (up to 1000 characters).
    In the change flow the same."""
    lang, tid, data = user["lang"], user["tg_id"], st["data"]
    typing = st["state"] == "note_text"
    if text == t(lang, "back"):
        return note_action(c, user, chat, st, "back")
    if msgs.is_junk(text) and text not in (t(lang, "note_yes"), t(lang, "note_no")):     # a number typed by mistake, «нет», thanks: nothing to tell the Ministry
        return note_action(c, user, chat, st, "no")
    if not typing:
        if text in (t(lang, "note_no"), t(lang, "note_skip")) or text in _OLD_NO or says_no(text):
            return note_action(c, user, chat, st, "no")
        if text == t(lang, "note_yes"):
            return note_action(c, user, chat, st, "yes")
        if text.startswith(t(lang, "keep")):                           # a button of the previous question that is still on the screen
            return ask_note(c, user, chat, data)
    if len(text) > NOTE_MAX:                                           # a text typed at once is the message too
        return tg.send(chat, t(lang, "note_long", n=NOTE_MAX, now=len(text)))
    data["note"] = text
    data.pop("note_edit", None)
    set_state(c, tid, "preview", data)
    preview(c, user, chat, data)


def preview(c, user, chat, data: dict, message_id=None) -> None:
    lang, tid = user["lang"], user["tg_id"]
    f = reports.facility_info(c, data["fid"])
    inds = indicator_list(c)
    orig = data.get("orig")
    changed = 0
    out = []
    for k, i in enumerate(inds, 1):
        new, old = data["values"].get(i["code"]), (orig or {}).get(i["code"])
        if orig is not None and new != old:
            changed += 1
            out.append(f"✏️ {k}. {esc(short_nm(i, lang))}: {old if old is not None else '—'} → <b>{new if new is not None else '—'}</b>")
        else:
            out.append(f"{k}. {esc(short_nm(i, lang))}: <b>{new if new is not None else '—'}</b>")
    if note_on(c) or data.get("note"):
        out.append(t(lang, "pv_note", text=esc(data["note"][:200] + ("…" if len(data["note"]) > 200 else ""))) if data.get("note") else t(lang, "pv_nonote"))
    res = rules.validate(c, data["values"], lang, data["fid"], data["date"])
    path = f"{esc(nm(f, lang, 'region'))} / {esc(nm(f, lang, 'district'))} / <b>{esc(nm(f, lang))}</b>"
    text = t(lang, "preview_fix" if orig is not None else "preview", path=path, date=data["date"], lines="\n".join(out))
    if orig is not None and not changed:
        text += t(lang, "no_changes")
    if res["errors"]:
        text += t(lang, "errors", items="\n".join("• " + esc(e) for e in res["errors"]))
    if res["warnings"]:
        text += t(lang, "warnings", items="\n".join("• " + esc(w) for w in res["warnings"]))
    rows = []
    if not res["errors"] and (orig is None or changed):
        rows.append([btn(t(lang, "confirm_fix") if orig is not None else (t(lang, "send_anyway") if res["warnings"] else t(lang, "confirm")), "ok")])
    rows.append([btn(t(lang, "change"), "ch")])
    rows.append([btn(t(lang, "cancel"), "no")])
    set_state(c, tid, "preview", data)
    tg.send(chat, text, ik(rows))


def handle_callback(cq: dict) -> None:
    msg = cq.get("message") or {}
    chat = (msg.get("chat") or {}).get("id")
    data = cq.get("data", "")
    with tx() as c:
        user = people.touch(c, cq["from"], all_settings(c)["default_lang"])
        lang = user["lang"]
        _PHONE_UNKNOWN.set(not user["phone"])
        welcome_preapproved(c, user, chat)
        has = reports.has_access(c, user["tg_id"])
        tg.answer(cq["id"])
        if not user["active"]:
            return
        k0 = data.split(":")[0]
        tok = tg.set_edit_target(chat, msg.get("message_id")) if k0 not in KEEP_BUTTONS else None       # the answer goes into the message of the pressed button
        try:
            return _callback_body(c, user, lang, has, chat, msg, data)
        finally:
            if tok is not None:
                tg.reset_edit_target(tok)


# the button under the Ministry's answer stays where it is: the person may come back to it later
KEEP_BUTTONS = {"mr"}


def _callback_body(c, user, lang, has, chat, msg, data) -> None:
    p = data.split(":")
    k = p[0]
    if k == "rq":
        return request_flow(c, user, chat, msg, p)
    if k == "mr":                                                         # «Reply» under the Ministry's answer: the next text goes into the same dialogue
        root = c.execute("SELECT id FROM ministry_messages WHERE id=? AND tg_id=?", (int(p[1]), user["tg_id"])).fetchone() if len(p) > 1 and p[1].isdigit() else None
        if not root:
            return
        set_state(c, user["tg_id"], "mreply", {"thread": root["id"]})
        return tg.send(chat, t(lang, "mr_ask"), {"keyboard": [[{"text": t(lang, "cancel")}]], "resize_keyboard": True, "input_field_placeholder": t(lang, "note_ph")})
    if k == "em":
        return ems_callback(c, user, chat, p, has)
    if k == "nt":                                                         # the buttons under the question about the message for the Ministry
        st = get_state(c, user["tg_id"])
        if st["state"] not in ("note", "note_text") and not (st["state"] == "edit_field" and st["data"].get("edit_code") == "__note"):
            return
        if p[1] == "c":
            set_state(c, user["tg_id"])
            return tg.send(chat, t(lang, "cancelled"), main_kb(lang, has))
        return note_action(c, user, chat, st, {"y": "yes", "n": "no", "b": "back"}.get(p[1], "back"))
    if k == "sf":
        return pick_facility(c, user, chat, int(p[1]))
    if k == "sx":
        if not reports.access(c, user["tg_id"], int(p[1])):
            return tg.send(chat, t(lang, "fail", msg="У вас нет прав отправлять отчёт за это учреждение"))
        set_state(c, user["tg_id"], "pick_date_text", {"fid": int(p[1])})
        return tg.send(chat, t(lang, "ask_date"), {"keyboard": [[{"text": t(lang, "cancel")}]], "resize_keyboard": True})
    if k == "dr":
        return ask_download_date(c, user, chat, p[1])
    if k == "dd":
        return download_format(c, user, chat, p[1], p[2])
    if k == "dx":
        return deliver_download(c, user, chat, p[1], p[2], p[3])
    if k == "sn":
        return suggest_menu(c, user, chat, int(p[1]))
    if k == "sa":
        if not any(r["id"] == int(p[1]) for r in reports.user_regions(c, user["tg_id"])):
            return tg.send(chat, t(lang, "fail", msg="У вас нет доступа к этому региону"))
        if p[2] == "del":
            return suggest_delete_list(c, user, chat, int(p[1]), 0)
        set_state(c, user["tg_id"], "suggest_add", {"rid": int(p[1])})
        return tg.send(chat, t(lang, "sug_add_name"), {"keyboard": [[{"text": t(lang, "cancel")}]], "resize_keyboard": True})
    if k == "sy":
        if not any(r["id"] == int(p[1]) for r in reports.user_regions(c, user["tg_id"])):
            return tg.send(chat, t(lang, "fail", msg="У вас нет доступа к этому региону"))
        return suggest_delete_list(c, user, chat, int(p[1]), int(p[2]) if len(p) > 2 else 0)
    if k == "pz":
        f = c.execute("SELECT f.id, f.name_ru, f.name_uz, d.region_id FROM facilities f JOIN districts d ON d.id=f.district_id WHERE f.id=? AND f.active=1", (int(p[1]),)).fetchone()
        if not f or not any(r["id"] == f["region_id"] for r in reports.user_regions(c, user["tg_id"])):
            return tg.send(chat, t(lang, "fail", msg="У вас нет прав на это учреждение"))
        set_state(c, user["tg_id"], "suggest_reason", {"rid": f["region_id"], "fid": f["id"], "name": f["name_ru"]})
        return tg.send(chat, t(lang, "sug_del_reason", name=esc(nm(f, lang))), {"keyboard": [[{"text": t(lang, "sug_skip")}], [{"text": t(lang, "cancel")}]], "resize_keyboard": True})
    if k == "sr":
        return pick_region_facility(c, user, chat, int(p[1]), int(p[2]) if len(p) > 2 else 0)
    if k == "sg":
        return pick_facility_to_submit(c, user, chat, int(p[1]), int(p[2]) if len(p) > 2 else 0)
    if k == "sd":
        return pick_date(c, user, chat, int(p[1]), p[2])
    if k == "go" or k == "sub":
        return begin_submit(c, user, chat, has)
    if k == "hi":
        return show_report(c, user, chat, int(p[1]))
    st = get_state(c, user["tg_id"])
    if k in ("ok", "ch", "no", "ef") and st["state"] not in ("preview", "edit_pick", "edit_field"):
        return
    d = st["data"]
    if k == "no":
        set_state(c, user["tg_id"])
        return tg.send(chat, t(lang, "cancelled"), main_kb(lang, has))
    if k == "ch":
        inds = indicator_list(c)
        set_state(c, user["tg_id"], "edit_pick", d)
        return tg.send(chat, t(lang, "pick_field"), ik([[btn(f"{k}. {short_nm(i, lang)[:44]}: {d['values'].get(i['code'], '—')}", f"ef:{i['code']}")] for k, i in enumerate(inds, 1)] + ([[btn(t(lang, "note_btn"), "ef:__note")]] if note_on(c) else [])))
    if k == "ef" and p[1] == "__note":
        d["edit_code"] = "__note"
        set_state(c, user["tg_id"], "edit_field", d)
        return ask_note(c, user, chat, d)
    if k == "ef":
        d["edit_code"] = p[1]
        set_state(c, user["tg_id"], "edit_field", d)
        ind = c.execute("SELECT name_ru, name_uz FROM indicators WHERE code=?", (p[1],)).fetchone()
        kb = {"keyboard": [[{"text": t(lang, "back")}, {"text": t(lang, "cancel")}]], "resize_keyboard": True}
        bd = bound_of(c, d, p[1])
        return tg.send(chat, f"<b>{esc(nm(ind, lang))}</b>\n\n" + (t(lang, "q_limit", n=bd[1], v=bd[0]) + "\n" if bd else "") + t(lang, "q_old", old=d["values"].get(p[1], "—")), {**kb, "input_field_placeholder": t(lang, "q_placeholder")})
    if k == "ok":
        return confirm(c, user, chat, d, has)


def request_flow(c, user, chat, msg, p) -> None:
    """Access is requested for a region; the district is optional (it only tells the administrator where the person works)."""
    lang = user["lang"]
    step = p[1]
    if step in ("r", "d"):
        if step == "d":
            d = c.execute("SELECT * FROM districts WHERE id=? AND active=1", (int(p[2]),)).fetchone()
            if not d:
                return
            return send_request(c, user, chat, d["region_id"], d["id"])
        r = c.execute("SELECT * FROM regions WHERE id=? AND active=1", (int(p[2]),)).fetchone()
        if not r:
            return
        ds = c.execute("SELECT id, name_ru, name_uz FROM districts WHERE region_id=? AND active=1 ORDER BY name_ru", (r["id"],)).fetchall()
        chunk_page = int(p[3]) if len(p) > 3 else 0
        chunk = ds[chunk_page * 10:(chunk_page + 1) * 10]
        rows = [[btn(t(lang, "all_region"), f"rq:g:{r['id']}")]] + [[btn(nm(i, lang)[:60], f"rq:d:{i['id']}")] for i in chunk]
        nav = []
        if chunk_page > 0:
            nav.append(btn(t(lang, "prev"), f"rq:r:{r['id']}:{chunk_page - 1}"))
        if (chunk_page + 1) * 10 < len(ds):
            nav.append(btn(t(lang, "next"), f"rq:r:{r['id']}:{chunk_page + 1}"))
        if nav:
            rows.append(nav)
        return tg.send(chat, t(lang, "pick_district_req", region=esc(nm(r, lang))), ik(rows))
    if step == "g":
        return send_request(c, user, chat, int(p[2]), None)


def send_request(c, user, chat, region_id: int, district_id) -> None:
    lang = user["lang"]
    r = c.execute("SELECT name_ru, name_uz FROM regions WHERE id=?", (region_id,)).fetchone()
    try:
        rid = people.create_request(c, user["tg_id"], region_id, district_id)
    except people.PeopleError as e:
        return tg.send(chat, t(lang, "req_dup", why=esc(e.message)))
    tg.send(chat, t(lang, "req_sent_region", fac=esc(nm(r, lang))))
    notify_admins_about_request(c, rid)


def paged(chat, lang, text, items, prefix, page, self_cb, per=10) -> None:
    chunk = items[page * per:(page + 1) * per]
    rows = [[btn(nm(i, lang)[:60], f"{prefix}{i['id']}")] for i in chunk]
    nav = []
    if page > 0:
        nav.append(btn(t(lang, "prev"), f"{self_cb}:{page - 1}"))
    if (page + 1) * per < len(items):
        nav.append(btn(t(lang, "next"), f"{self_cb}:{page + 1}"))
    if nav:
        rows.append(nav)
    tg.send(chat, text, ik(rows))


def confirm(c, user, chat, d: dict, has: bool) -> None:
    lang = user["lang"]
    f = reports.facility_info(c, d["fid"])
    try:
        out = reports.submit(c, d["fid"], d["date"], d["values"], reports.by_tg(user), lang)
    except reports.ReportError as e:
        set_state(c, user["tg_id"])
        return tg.send(chat, t(lang, "fail", msg=esc(e.message)), main_kb(lang, has))
    set_state(c, user["tg_id"])
    text = t(lang, "saved" if out.get("created") else "saved_fix", fac=esc(nm(f, lang)), date=d["date"], ver=out["version"])
    if out.get("late") and out.get("created"):
        text += t(lang, "saved_late")
    if (d.get("note") or "").strip():                           # the confidential message goes to the Ministry only (a table of its own, read by the super administrator)
        store_note(c, d["fid"], d["date"], user, d["note"])
        text += "\n\n" + t(lang, "note_sent")
    tg.send(chat, text, main_kb(lang, True))


def store_note(c, fid: int, d: str, user, note: str) -> None:
    """The confidential message of a person to the Ministry (it comes with a report, from the chat or from the Web App)."""
    cur = c.execute("INSERT INTO ministry_messages(facility_id, report_date, tg_id, sender, text, created_at, direction) VALUES (?,?,?,?,?,?, 'in')",
                    (fid, d, user["tg_id"], reports.by_tg(user)["name"], note.strip()[:NOTE_MAX], now()))
    c.execute("UPDATE ministry_messages SET thread_id=id WHERE id=?", (cur.lastrowid,))       # the first message is the root of the dialogue


def show_report(c, user, chat, rid: int) -> None:
    lang = user["lang"]
    rep = c.execute("SELECT * FROM reports WHERE id=?", (rid,)).fetchone()
    if not rep or not reports.access(c, user["tg_id"], rep["facility_id"]):
        return
    f = reports.facility_info(c, rep["facility_id"])
    vals = reports.values_of(c, rid)
    lines = "\n".join(f"{esc(nm(i, lang))}: <b>{vals.get(i['code'], '—')}</b>" for i in indicator_list(c))
    tg.send(chat, t(lang, "rep", fac=esc(nm(f, lang)), date=rep["report_date"], ver=rep["version"], lines=lines))


# ---------------------------------------------------------------- notifications triggered from the web
def notify_admins_about_request(c, request_id: int) -> None:
    q = c.execute("""SELECT q.*, u.first_name, u.last_name, u.username, r.name_ru AS region, d.name_ru AS district, f.name_ru AS facility
                     FROM access_requests q JOIN tg_users u ON u.tg_id=q.tg_id JOIN regions r ON r.id=q.region_id LEFT JOIN districts d ON d.id=q.district_id LEFT JOIN facilities f ON f.id=q.facility_id WHERE q.id=?""", (request_id,)).fetchone()
    if not q:
        return
    who = " ".join(x for x in (q["first_name"], q["last_name"]) if x) or "—"
    text = (f"🔑 <b>Новый запрос доступа</b>\n{esc(who)}" + (f" (@{esc(q['username'])})" if q["username"] else "") + f", Telegram ID {q['tg_id']}\n"
            f"<b>{esc(q['region'])}</b>" + (f" / {esc(q['district'])}" if q["district"] else "") + (f" / <b>{esc(q['facility'])}</b>" if q["facility"] else " (доступ ко всему региону)") + "\nРассмотрите запрос в разделе «Запросы доступа».")
    for s in c.execute("SELECT * FROM staff WHERE active=1 AND tg_id != '' AND (role='super_admin' OR (role='admin' AND can_manage_users=1))").fetchall():
        if s["role"] == "admin" and not c.execute("SELECT 1 FROM staff_scope WHERE staff_id=? AND region_id=?", (s["id"], q["region_id"])).fetchone():
            continue
        tg.send(s["tg_id"], text)


def notify_decision(tg_id: str, facility_id, approved: bool, note: str = "", region_id=None) -> None:
    c = connect()
    try:
        u = c.execute("SELECT * FROM tg_users WHERE tg_id=?", (tg_id,)).fetchone()
        f = c.execute("SELECT name_ru, name_uz FROM facilities WHERE id=?", (facility_id,)).fetchone() if facility_id else c.execute("SELECT name_ru, name_uz FROM regions WHERE id=?", (region_id,)).fetchone()
        if not u or not f:
            return
        lang = u["lang"]
        has = reports.has_access(c, tg_id)
        suffix = "" if facility_id else "_region"
        text = t(lang, "approved" + suffix, fac=esc(nm(f, lang))) if approved else t(lang, "rejected" + suffix, fac=esc(nm(f, lang)), note=("\n" + esc(note)) if note else "")
        tg.send(tg_id, text, main_kb(lang, has))
    finally:
        c.close()
