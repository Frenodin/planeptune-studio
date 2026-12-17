"""Semantics not expressible by the worker's compact argument signatures."""

# Each note captures a concrete mistake and the corresponding correction.
HINTS = """on|Повторная подписка на то же событие запрещена. Объедините проверки в одной функции.|A second handler for the same event fails. Combine both checks in one function.
log|Таблицу вывести нельзя. За вызов передайте до 16 значений, до 2048 байт в строке и до 64 строк за обработчик.|Log table fields individually. Use up to 16 values per call, 2048 bytes per line and 64 lines per handler.
state.get|Пустой ключ не содержит счётчика. До арифметики задайте значение по умолчанию через or 0.|An unset key has no counter. Supply a default with or 0 before doing arithmetic.
state.set|Таблицы не поддерживаются. До 256 ключей и 32 КиБ JSON на состояние. Для удаления передайте nil.|Tables are unsupported. Store up to 256 keys and 32 KiB of JSON. Pass nil to delete a key.
hero.stat|Пишите str вместо STR. Допустимы hp, str, vit, int, men, agi, luc и tec.|Use str instead of STR. Valid names are hp, str, vit, int, men, agi, luc and tec.
hero.heal|Нулевое лечение отклоняется. Укажите положительное целое количество HP.|Zero healing is rejected. Supply a positive integer HP amount.
npc.move enemy.move|ID вида не выбирает конкретную копию. Возьмите актуальный handle экземпляра и мировые координаты.|A catalog ID cannot select a copy. Use its current handle and world coordinates.
npc.route enemy.route|Скорость 0 недопустима. Укажите от 0,1 до 8 и обе тройки координат.|Zero speed fails. Use 0.1 to 8 and supply both coordinate triples.
npc.resume enemy.resume|После смены карты прежний handle может устареть. Получите его заново.|A handle can go stale after a map change. Obtain a fresh one.
object.move|Порядковый номер локатора не заменяет полный ключ. Возьмите e.id из object.interact.|A locator number alone is incomplete. Use e.id from object.interact.
inventory.give|Количество вне 1–9999 отклоняется. Отдельно проверьте свободное место в игре.|Counts outside 1–9999 fail. Check available inventory space in game.
skill.learn|Не меняйте местами ID героя и навыка. Уровень от 1 до 99.|Keep hero ID before skill ID. Level must be 1 to 99.
form.set|HDD в верхнем регистре не принимается. Доступны normal, hdd и next при наличии формы.|Uppercase HDD fails. Use normal, hdd or next with an available form.
quest.start|Строковый ключ авторского квеста не подходит. Нужен ID штатного задания.|Custom quest keys fail here. Supply a built-in quest ID.
dialogue.say|Пустое имя или текст отклоняются. Проверьте обе строки.|Blank speaker or line fails. Supply both strings.
trigger.enable|Передайте true или false вместо числа 1 или 0.|Pass true or false instead of 1 or 0.
battle.damage|Нулевой урон отклоняется. Укажите handle живой цели и положительный урон.|Zero damage fails. Use a live target handle and positive damage.
battle.hp|Значение 0 отклоняется. Для живой цели укажите HP от 1 до её максимума.|Zero fails. Use HP between 1 and the living target's maximum.
ui.notify|Строка из пробелов не принимается. Передайте короткий непустой текст.|Whitespace alone fails. Supply a short nonblank message.
ui.panel|Значение должно быть от 0 до maximum, максимум от 1 до 999999. Каждая подпись до 64 символов без управляющих знаков.|Keep value between 0 and maximum, with maximum from 1 to 999999. Each label allows up to 64 characters without control codes.
ui.close|Подпись панели не является ключом. Укажите key своей панели.|A panel label is not its key. Supply your own panel key.
mod.disable|ID другого мода недопустим. Вызов без аргументов относится к текущему скрипту.|Do not pass another mod ID. This takes no arguments and targets the current script.
camera.focus|Миллисекунды дадут неверную длительность. Укажите от 0,05 до 60 секунд.|Milliseconds give the wrong duration. Supply 0.05 to 60 seconds.
animation.play|Путь к файлу не выбирает состояние. Проверьте имя состояния у аниматора этого героя.|A file path cannot select a state. Check the state name on this hero’s animator.
sound.play|Путь к WAV не подходит. Используйте существующее имя игрового звука.|A WAV path will not work. Use an existing game cue name.
effect.play|Одного имени файла недостаточно. Эффект должен быть загружен в текущей сцене.|A filename is insufficient. The effect must be loaded in the current scene.
message.send|Для recipient и name нужны ключи. Для value требуется непустая строка, даже если передаёте число.|Use keys for recipient and name. Pass value as a nonblank string even for a number.
quest.create|Не меняйте награду или цель у занятого ключа. До 64 заданий, 1–999999 этапов и 1–9999 предметов.|Do not change the goal or reward of an existing key. Up to 64 quests, 1–999999 stages and 1–9999 items.
quest.status|Числовой ID штатного квеста не подходит. Проверьте ключ, заданный в quest.create.|A built-in quest ID does not identify a custom quest. Use its quest.create key.
quest.advance|Передайте текущий этап, начиная с 0. Неизвестный ключ вызывает ошибку.|Supply the current stage starting at 0. An unknown key raises an error.
quest.claim|Запросите одну награду последним действием. Не отключайте мод в этом же обработчике.|Claim one reward as the final action. Do not disable the mod in this handler.
scene.begin|Вложенность запрещена. Одна сцена за обработчик, с ожиданием и завершением.|Nesting fails. Use one scene per handler with a wait and a finish.
scene.wait|Вне сцены ожидание недопустимо. Каждый интервал от 0,05 с, сумма до 60 с.|Waiting outside a scene fails. Each delay must be at least 0.05 s and the total at most 60 s.
scene.finish|После завершения нельзя ставить команды. Добавьте ожидание до завершения.|Do not queue commands after finish. Include a wait before finishing.
scene.cancel|Не помещайте отмену внутрь сцены. Используйте ключ уже запущенной сцены.|Keep cancellation outside a scene. Use the key of a running scene.
scene.shot|Совпадающие точки недопустимы. Расстояние от 0,1, время перехода 0,05–10 с внутри сцены.|Coincident points fail. Keep distance at least 0.1 and transition time 0.05–10 s inside a scene.
hero.get form.get|Укажите ID героя. При смене партии сначала проверьте наличие записи.|Use the hero ID. Check that the entry exists after party changes.
enemy.get npc.get|У копий общий ID вида. Чтобы различать их, передайте handle экземпляра.|Copies share a catalog ID. Pass the instance handle to distinguish them.
object.get trigger.get|Используйте полный ID локатора выбранной карты. Один номер может повторяться.|Use the full locator ID on this map. A number alone can repeat.
inventory.get skill.get quest.get|Динамически рассчитанный ID может отсутствовать в снимке. Укажите число прямо в вызове.|A computed ID can be absent from the snapshot. Write the number literally in the call.
map.get battle.get ui.get camera.get|Для текущего состояния опустите аргумент. Индекс 0 выбирает отдельную запись.|Omit the argument for the current snapshot. Index 0 selects a separate record.
dialogue.get|За пределами dialogue.line реплика может отсутствовать. Сначала проверьте результат.|Outside dialogue.line the line can be absent. Check the result first.
animation.get sound.get effect.get|Это не поиск в каталоге. Проверьте наличие данных до обращения к полям.|This is not a catalog search. Test for data before reading fields.
message.get|Не ожидайте историю сообщений. Читайте e.value в обработчике message.|Do not expect message history. Read e.value in the message handler.
mod.get|Для сохранённой переменной используйте state.get вместо поиска в снимке.|For stored variables use state.get instead of a snapshot lookup.
@game.start|Карта ещё может быть не загружена. Для работы с картой дождитесь field.enter.|A map may not be loaded yet. Wait for field.enter before using map data.
@field.enter|Повторный вход снова вызовет обработчик. Защитите разовую выдачу флагом состояния.|Re-entry calls the handler again. Guard one-time grants with state.
@field.leave|Не путайте покидаемую e.map с целью e.next. Не сохраняйте старые handle.|Distinguish departing e.map from destination e.next. Discard old handles.
@hero.changed @form.changed|Проверьте e.id до обработки, чтобы не затронуть другого героя.|Check e.id first to avoid acting on a different hero.
@npc.interact @enemy.spawn|e.id обозначает тип. Для действий над этой копией используйте e.handle.|e.id identifies the type. Use e.handle for this instance.
@object.interact|Один e.number не уникален. Сравните e.map и полный e.id.|e.number alone is ambiguous. Match e.map and the full e.id.
@inventory.changed|e.delta означает изменение количества. Не принимайте его за остаток.|e.delta is the change in quantity, not the remaining stock.
@skill.used|Различайте e.hero и e.id навыка. Для EXE проверьте e.exe.|Distinguish e.hero from skill e.id. Check e.exe for EXE.
@quest.changed|Для авторских заданий нужен quest.status. Здесь e.id относится к штатному квесту.|Use quest.status for custom quests. Here e.id identifies a built-in quest.
@dialogue.line|При локализации текст меняется. Не используйте e.text как постоянный ID.|Text changes with localization. Avoid using e.text as a permanent ID.
@trigger.enter @trigger.leave|Учитывайте карту и направление пересечения. Выход и вход имеют разные подписки.|Match the map and crossing direction. Entry and exit are separate subscriptions.
@battle.start|Это начало боя. Для появления каждой цели подпишитесь на enemy.spawn.|This fires at battle start. Subscribe to enemy.spawn for each target.
@battle.hit|Различайте e.before и e.hp. Для фильтрации цели проверяйте e.target.|Distinguish e.before from e.hp. Check e.target when filtering targets.
@battle.end|Окончание не гарантирует победу. Сначала проверьте e.result.|A battle can end without a win. Check e.result first.
@message|Проверяйте e.sender и e.name до чтения e.value. Не отвечайте безусловно.|Check e.sender and e.name before using e.value. Avoid unconditional replies.
@timer|Не считайте вызовы точным секундомером. Для интервалов проверяйте e.seconds.|Ticks are not an exact stopwatch. Check e.seconds for intervals.
@ui.click|Сверьте e.key. Для локального теста сначала создайте панель в том же документе.|Match e.key. For a local test create the panel in the same document first.
@scene.end|Отмена тоже может завершить сцену. Проверьте e.key и e.reason перед продолжением.|Cancellation can also end a scene. Check e.key and e.reason before continuing."""

RETURNS = {
    "on": ("Регистрирует функцию без возвращаемого значения.", "Registers a function and returns no values."),
    "log": ("Добавляет строку в журнал, ничего не возвращает.", "Appends one log line and returns no values."),
    "state.get": ("Значение ключа или nil.", "Stored scalar or nil."),
    "state.set": ("Меняет состояние мода без возвращаемого значения.", "Changes mod state and returns no values."),
    "quest.status": ("Таблица с полями ru, en, stage, total, item, count, claimed или nil.", "Table with ru, en, stage, total, item, count, claimed or nil."),
    "quest.create": ("true для новой записи, false для уже созданной с той же целью и наградой.", "true for a new quest, false for an existing matching goal and reward."),
    "quest.advance": ("true при переходе, false при несовпадении этапа или после завершения.", "true on progress, false on a stage mismatch or after completion."),
    "quest.claim": ("true при постановке награды в очередь, false до завершения или после получения.", "true if a reward is queued, false before completion or after a claim."),
}


def expand(rows):
    hints = {}
    for line in HINTS.splitlines():
        keys, ru, en = line.split("|")
        for key in keys.split():
            if key in hints or not ru or not en:
                raise ValueError(f"Duplicate or empty note for {key}")
            hints[key] = (ru, en)
    for row in rows:
        key = "@" + row["name"] if row["event"] else row["name"][4:]
        if key not in hints:
            raise ValueError(f"Missing usage note for {key}")
        hint = hints.pop(key)
        if row["event"]:
            result = ("Обработчик получает таблицу e. Возвращаемое значение игнорируется.",
                      "The handler receives table e. Its return value is ignored.")
            mode = ("F5 имитирует событие. Часть полей может быть nil. Состав данных проверьте в игре.",
                    "F5 simulates the event. Some fields may be nil. Check live data in game.")
        elif row["sig"] == "u":
            result = ("Значение из снимка или nil. Без аргумента читается current.",
                      "Snapshot entry or nil. Omitting the argument reads current.")
            mode = ("F5 использует тестовые данные. В игре набор записей зависит от сцены.",
                    "F5 uses test data. Live entries depend on the scene.")
        else:
            result = RETURNS.get(key, ("Команда без возвращаемого значения.", "Queues a command and returns no values."))
            mode = ("F5 проверяет вызов локально. Игровые эффекты и сохранение проверяйте на стенде.",
                    "F5 checks the call locally. Verify game effects and persistence on the test client.")
        for i, lang in enumerate(("ru", "en")):
            row[lang + "Detail"] = "\n".join([
                ("Результат · ", "Result · ")[i] + result[i],
                ("Частая ошибка · ", "Common mistake · ")[i] + hint[i],
                mode[i],
            ])
    if hints:
        raise ValueError(f"Obsolete usage notes for {sorted(hints)}")
