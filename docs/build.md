# Сборка и проверка

[Инструкция игроку](start.md) · [Изменить профиль](../CONTRIBUTING.md)

Для разработки нужны Go 1.25+ и Python 3.10+. Сам помощник запускается без них. Для чтения 7z используется github.com/bodgit/sevenzip, для RAR — github.com/nwaples/rardecode/v2. [Лицензии зависимостей](dependencies.txt) встроены в интерфейс. Браузер открывает локальную страницу на случайном порту `127.0.0.1`. Доступ к операциям требует ключ текущего запуска. Android показывает ту же страницу через WebView без сетевого доступа из JavaScript. Файлы выбираются системным диалогом.

```sh
python3 -B tools/check.py
go test ./...
go run .
```

После изменения [интерфейса](../site/player.html), [менеджера](../site/manager.js), [моделей](../profiles/devices.json), [профиля](../profiles/graphics.json), текста истории в [README](../README.md) или каталога выполните `python3 -B tools/check.py --write`. Это обновит `site/index.html` и `site/catalog.html`. Открытый отдельно HTML показывает описание. Операции с папками доступны из запущенного приложения.

| Задача | Где менять |
|---|---|
| Подбор модели и графики | [Профили устройств](../profiles/README.md), [поиск](../devices.go), [автоопределение](../android/src/iv/librecity/Hardware.java) |
| Повторное открытие и правки | [Профиль папки](../manager.go), [редактор](../config_editor.go), [проверки](../manager_test.go) |
| Разрешение, графика, лимит | [Профиль](../profiles/graphics.json) и [настройки](../profile.go) и [проверка версии](../version.go) |
| Проверка папки, перенос, памятка | [Компьютер](../desktop.go) и [Android](../android/src/iv/librecity/GameTree.java) |
| Окно и действия пользователя | [Страница](../site/player.html), [локальный сервер](../main.go), [связь с Android](../bridge_android.go) |
| Выбор модов, конфликты и проверка архивов | [План изменений](../plan.go) и [установка](../packs.go) |
| Защита от неполных копий и конфликтов | [Файловые операции](../prepare_test.go) и [проверки версий](../version_test.go) |

Для интеграционных тестов положите подлинные архивы из [каталога](../catalog/archives.json) в одну локальную папку с именами `fusion.zip`, `legacy.zip`, `menu.zip`, `vol.7z`, `console-fences.zip`, `console-vegetation.zip`, `console-anims.zip`, `console-peds.zip`, `rain.zip` и `various-1.zip`, `various-2.zip`, `various-3.zip` (соответственно .001, .002 и .003). Укажите эту папку в `LIBRECITY_ARCHIVES` и выполните `go test -count=1 ./...`. Без неё тесты с архивами пропускаются. Для необязательной проверки чтения версии 1.2.0.59 задайте `LIBRECITY_CHECK_EXE`. Тесты ничего не запускают из архивов или из игры.

### Логотип и значки

В [шапке](../site/mark.svg) приложения и README используется один SVG. [Значок](../site/icon.svg) попадает в браузер, macOS и Windows. После правок выполните `python3 -B tools/check.py --write`. Для значка EXE нужен `llvm-windres` из PATH или Android NDK в `$ANDROID_HOME/ndk`. У Android свой [векторный ресурс](../android/res/drawable/city.xml).

Исходники для GitHub — [аватар](brand/avatar.svg) и [обложка ссылки](brand/social.svg). Рядом лежат готовые PNG.

### Как изменить профиль

1. Для изменения автоподбора отредактируйте `levels` в [devices.json](../profiles/devices.json). Список допустимых разрешений находится в [graphics.json](../profiles/graphics.json). Для изменения состава посмотрите [список пакетов](../packs.go) и условия для конкретных версий в [плане](../plan.go).
2. После смены архива, карты путей или полей `ini` пересоберите [хеши результатов](../profiles/required.json) командой `python3 tools/lock_profile.py ПАПКА_АРХИВОВ` на macOS с bsdtar. Скрипт проверяет происхождение файлов по закреплённым хешам. Проверьте разницу в Git. Изменения зависимостей Go требуют обновления уведомлений через `python3 tools/notices.py`.
3. Выполните обе проверки из начала документа и повторите тест с архивами. В коде и репозитории сохраняются только метаданные. Загружать комплект игры или модов в Git не нужно.

### Как добавить необязательный мод

1. Укажите страницу автора в [каталоге](../catalog/mods.json). Сверьте нужные пути и хеши в [ведомости](../catalog/files.tsv).
2. В [списке Nexus](../profiles/nexus.json) укажите идентификатор, обязательные имена файлов в нижнем регистре и ограничения версии. Для варианта со сверкой всех хешей добавьте `"strict": true`. Проверьте неоднозначные имена и конфликты с автоматическими пакетами в [импортёре](../addons.go).
3. Обновите README и тесты. Выполните `python3 -B tools/check.py --write` и обе проверки из начала документа. При изменении зависимостей запустите `python3 tools/notices.py` перед обновлением страницы.

## Какая версия подходит?

Нужна ваша полная PC-установка GTA IV с папками `common` и `pc`. [FusionFix](https://fusionfix.io/games/gtaiv/) отдельно указывает поддерживаемые старые версии. У [Console Select Menu IV](https://github.com/gennariarmando/iv-console-select-menu) есть ограничение по изданию.

| Что найдено в GTAIV.exe | Что установится |
|---|---|
| 1.2.0.x · Complete Edition | Базовый профиль и Console Select Menu IV |
| 1.0.7.0 или 1.0.8.0 | Базовый профиль и [Legacy Addon](https://github.com/ThirteenAG/GTAIV.EFLC.FusionFix/releases/tag/v5.1.2) с `xlive.dll` и `plugins/XLivelessAddon.asi`. Меню для Complete Edition пропускается |
| Другая версия или номер не прочитан | После вашего подтверждения — подготовка папки и графики без новых модов. Установленные дополнения можно сохранить или исключить |

В режиме точного совпадения каждый импортируемый файл сверяется с ведомостью. Исполняемые плагины проверяются независимо от режима. Для Liberty Loadout 0.23.0 и Proper Grass 1.2.1 поддержаны 1.0.8.0, 1.2.0.43 и 1.2.0.59. Проверяется исходный ASI для Proper Cover and Drive-By 1.1. Для Solitude 3 нужен основной архив 1.1.5.

## Сборки для выпуска

На macOS запустите [tools/desktop.sh](../tools/desktop.sh) для архивов Windows x64, Linux x64 и универсальной macOS. Нужны Command Line Tools. Для своей системы можно собрать отдельный исполняемый файл командой `go build -o LibreCityIV .`. Действие переноса в корзину доступно только в упакованных сборках.

Для [android/build.sh](../android/build.sh) задайте `ANDROID_HOME`. Используются JDK 17, Android SDK 36, Build Tools 36.0.0 и NDK 28.2.13676358. Сборка создаёт ключ закрытого предпросмотра в `private/`. Не добавляйте его в Git. Для совместимого обновления нужен тот же ключ. Архивы и APK попадают в `dist/`. Подпись macOS локальная, Windows без подписи издателя. Лицензия [MIT](../LICENSE) распространяется на код LibreCity IV. У игры, модов, эмулятора и сторонних материалов свои условия.

В помощник не включаются архивы модов, содержимое игры, сохранения и активаторы. Помощник проверяет размер и SHA-256 [официальных архивов](https://github.com/ThirteenAG/GTAIV.EFLC.FusionFix/releases/tag/v5.1.2), затем хеши подготовленных файлов. Загрузчик выбирается по версии игры. Библиотеки DXVK остаются у контейнера. Карточка в каталоге сама по себе не включает мод в установку.

## Передача в эмулятор

- [Системная установка](../android/src/iv/librecity/WinlatorInstaller.java) получает оригинальный APK из [релиза разработчика](https://github.com/StevenMXZ/Winlator-Ludashi/releases/tag/v5-0-h). Выбран вариант с идентификатором `com.winlator.vanilla`. В дистрибутив LibreCity IV он не включается. Перед сменой источника сверь размер, SHA-256, подпись, пакет, архитектуру и экспортируемые Activity. Подтверждение установки остаётся у Android.
- [Адаптер запуска](../android/src/iv/librecity/Winlator.java) проверяет пакет и Activity. В [совместимой сборке](https://github.com/StevenMXZ/Winlator-Ludashi/blob/94a4009f599ad56b930f7380529e54362e372096/app/src/main/java/com/winlator/cmod/XServerDisplayActivity.java) используются `container_id`, `shortcut_path` и `shortcut_name`. [Ярлык](../android/src/iv/librecity/LaunchSpec.java) хранится в общей папке Download/LibreCity IV. На Android 9 открывается главное меню. [Обычная сборка](https://github.com/brunodev85/winlator-app/blob/dce5d3f6486ad36981ec0d74e780f99e5a0a4530/app/src/main/java/com/winlator/MainActivity.java) с поддержкой `start_path` получает путь к папке. В других случаях доступно ручное открытие.
- Для теста на отдельном эмуляторе проверь загрузку, паузу, отказ в разрешении, подтверждение, возврат к сохранённой папке и повторный запуск. Используй тестовые файлы. Убедись, что вторая попытка с теми же настройками не создаёт дубликат ярлыка.
- При изменении ссылки Android в README запусти [генератор QR](../tools/phone_qr.py) с установленным `segno`, затем `python3 -B tools/check.py --write`. Проверь ссылку сканером перед отправкой сборок. В QR зашита только ссылка на APK.
