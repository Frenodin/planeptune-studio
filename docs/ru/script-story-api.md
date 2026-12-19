# C# API для заданий, разговоров и ADV

Заказ в журнале, отдельное окно выбора на карте и вставка в существующую сцену работают через три разных адаптера. Ниже три независимых примера на тему ночной смены. Сохраните нужный JSON внутри `Resources` и подключите [соответствующую DLL](script-adapters.md). Регистрацию вызывайте в методе `Start` [игрового плагина](script-plugin.md).

## Заказ на сбор предметов

`Svs.Quests.QuestApi.RegisterCollection(context, "supply", "supply.json")` возвращает строковый ключ заказа. Адаптер создаёт запись `DbTweetOrder` с целью `ITEM_COLLECTION`. Для прогресса без штатного журнала можно использовать [задания Lua](script-quests.md).

```json
{
  "id": 8210005,
  "account": 1046,
  "nameId": 9210008,
  "commentId": 9210009,
  "name": "Restock the post",
  "comment": "Bring two energy lumps for the night shift.",
  "requireQuest": 2170,
  "map": 108001,
  "objective": {"item": 100016, "count": 2},
  "reward": {"item": 100014, "count": 1}
}
```

Пример требует завершения задания `2170`. В Вестибюле `108001` нужны два **Сгустка бодрости** `100016`. Награда — **Осколок жизни** `100014`. Номер учётной записи `1046` проверен в `DbTweetAccount`. В базовых данных `8210005` свободен в `DbTweetOrder`, а `9210008` и `9210009` — в `StrTweet`. Сверьте эти номера с другими модами.

Обе строки должны быть непустыми. Название и комментарий получают разные текстовые ID. Количества в `objective` и `reward` — целые от 1 до 2 147 483 647. Нужны существующие номера карты, задания, учётной записи и обоих предметов. Поддерживается одна предметная цель и одна награда.

- `QuestApi.AcceptInField(string key)` возвращает `bool`. Нужны указанная карта, готовый интерфейс, окончание штатного события, выполненное условие и разрешение игры на принятие.
- `QuestApi.ReportInField(string key)` возвращает `bool` для принятого, ещё не сданного заказа при готовности игры к сдаче.
- При загрузке таблиц проверяйте `quest.bound`, `quest.available` и `quest.rejected`. Регистрация сама по себе не принимает заказ.

## Разговор с запоминанием двух ответов

`Svs.Dialogues.DialogueApi.Register(context, "shelf", "shelf.json")` возвращает ключ. `DialogueApi.Open(key)` вызывается позже и сообщает об открытии через `bool`. Нужны правильная карта, выполненное `requireQuest`, готовое поле без управляемого меню, текущего диалога и паузы.

В примере `memory = 248` — учебный индекс для разбора формата. Перед применением найдите свободную ячейку в своём проекте. Выбор записывается в глобальную память игры. Сам индекс примера не зарезервирован.

```json
{
  "title": "Night shift",
  "map": 108001,
  "requireQuest": 2170,
  "memory": 248,
  "intro": {"speaker": "Porter", "text": "The last crate is here."},
  "question": {"speaker": "Porter", "text": "Which shelf?"},
  "branches": [
    {
      "value": 41,
      "answer": "Left",
      "reply": {"speaker": "Courier", "text": "Near the door."},
      "outcome": {"speaker": "Porter", "text": "Left shelf marked."},
      "recall": {"speaker": "Porter", "text": "Your crate is on the left."}
    },
    {
      "value": 42,
      "answer": "Right",
      "reply": {"speaker": "Courier", "text": "By the window."},
      "outcome": {"speaker": "Porter", "text": "Right shelf marked."},
      "recall": {"speaker": "Porter", "text": "Your crate is on the right."}
    }
  ]
}
```

1. На первом открытии появляется `intro`. Нажмите `Enter` для перехода к вопросу. Клавиши `1` и `2` выбирают ветвь. Значение `41` или `42` записывается сразу при выборе.
2. За `reply` следует `outcome`. Нажимайте `Enter` для перехода. `Esc` закрывает окно. Закрытие после выбора сохраняет принятый ответ.
3. При следующем открытии выбранная ветвь даст `recall`. Если в ячейке стоит неизвестное ненулевое значение, открытие отклоняется. Два активных диалога не могут совместно использовать одну ячейку.

Диапазон `memory` от 0 до 255. Нужны ровно две ветви с различными положительными значениями и разными непустыми ответами. У всех реплик обязательны `speaker` и `text`. Во время диалога адаптер приостанавливает игровое время. Свойство `DialogueApi.IsOpen` показывает наличие окна. `DialogueApi.AllowFieldInput()` ложно во время разговора и в кадре его закрытия.

## Вставка реплики перед строкой ADV

`Svs.Scenarios.ScenarioApi.RegisterDialogue(context, "night", "night.json")` регистрирует ресурс без возвращаемого значения. Для работы нужен загруженный слот PC с файлом `.sav`. Пример показывает структуру вставки с технической привязкой к прочитанной версии `scenario_00020170.csv` из `Game/Event/Scenario`.

```json
{
  "format": 1,
  "scenario": 20170,
  "assetSha256": "24c071ec667b349d96440ea8d7bae7eae7c0a95016b18291c4945f36d1903af4",
  "beforeRow": 13,
  "anchorVoice": "000020170130001",
  "speaker": "Dispatcher",
  "message": "The night shift has checked in."
}
```

Сверяйте `assetSha256` по исходным байтам `TextAsset` своей версии, включая BOM и окончания строк. `beforeRow` — номер строки с единицы до любых вставок. У указанной строки `eTALK_SET_ALL` четвёртое поле должно в точности совпасть с `anchorVoice`. Ведущие нули важны. Второй ресурс с той же парой сцены и строки отклоняется.

Адаптер добавляет беззвучную строку, сохраняя расположение актёров исходной реплики. В `DialogueEvent.Expand` текст записывается в ячейку с индексом `8`. Пример рассчитан на вариант с запятыми. В английском варианте этой же сцены отличается хеш, а редактор читает текст из ячейки `10`. Подмена хеша не решит различие раскладки. Проверяйте поддержку конкретного исходного файла.

Формат `1` использует одно поле `message` и отмечает завершение. Формат `2` заменяет его объектами `if` с полем `completed` вида `studio.routewatch:night`, `then` и `else`. У каждой ветви свои `message` и `recordCompletion` типа `bool` для отметки выполнения. При состоянии `done` выбирается `then`, иначе `else`. Не используйте в текстовых ячейках запятые, точки с запятой, двойные кавычки, переводы строк и нулевой символ.

Состояние событий хранится рядом с сохранением в `.svs-events/<slot name without extension>/`. При несовпадении привязки проверьте `scenario.asset-skipped` и `scenario.error`. За форматы отвечают [QuestApi.cs](https://github.com/Frenodin/planeptune-studio/blob/v0.1-beta.1/runtime-sdk/Quests/1.0.0/Adapter/QuestApi.cs), [DialogueDefinition.cs](https://github.com/Frenodin/planeptune-studio/blob/v0.1-beta.1/runtime-sdk/Dialogues/1.0.0/Adapter/DialogueDefinition.cs) и [DialogueEvent.cs](https://github.com/Frenodin/planeptune-studio/blob/v0.1-beta.1/runtime-sdk/Scenario/1.2.0/Adapter/DialogueEvent.cs).
