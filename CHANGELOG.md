# LibreCity IV

[По-русски](#ru) · [Project overview](README.md) · [Test log](fold8/STATUS.md)

## Builder 0.1.0

- **Desktop Builder** — released [ready-to-run builds](https://github.com/LibreCityIV/LibreCityIV/releases/tag/builder-v0.1.0) for macOS on Apple silicon, Windows x64 and Linux x64. Builder checks the PC installation, compiles ARM64 code, signs the APK locally and verifies it. Game files stay separate.
- **Mod selection** — added [19 optional mods](builder/MODS.md), automatic downloads from author releases, archive checks and a local cache. Changing the selection can reuse the compiled game library.
- **Compatibility** — combined the three shared object tables when Various Fixes and More Visible Interiors are selected together. Builder uses 29 Various Fixes files, leaving IV’s pedestrian reaction distances intact. FusionFix supplies its shared IMG archive only.

## Android source tree

- **Shader constants** — added four-register comparisons with ARM64 NEON and direct traversal of changed D3D9 ranges. DXVK reuses the window-size function while still reading the current dimensions each frame.
- **Resume and exit** — moved audio restart off the UI thread, stopped periodic wakeups of an idle worker and fixed shutdown during the startup splash.

- **Rendering** — Bundled Turnip, enabled persistent Mesa and DXVK shader caches and moved screen rotation into the final Vulkan pass. Fixed depth writes leaking between materials.
- **Frame delivery** — Renewed the 60 Hz request after a surface change. Fixed presentation timing after a pause and kept synchronization objects valid while the surface is replaced.
- **World streaming** — Replaced a 10 ms polling loop with a data-ready signal. Fixed a deadlock between overlapping world queries and a timeout on exit.
- **Memory** — Shared file descriptors across views of the same file. Made thread stacks reusable after allocation failures and removed clock reads from immediate single-object polls.
- **Recompilation** — Fixed jump table bounds, x87 rounding, atomic exchange and multi-object waits. The character table now covers 2,344 entries including Cyrillic.
- **Audio** — Kept active DirectSound buffers in place on repeated playback requests and stopped reads that made no progress at the end of a buffer.
- **Weather** — Added optional local rain gusts and footstep ripples that follow puddle edges and slopes. Both use the original IV shaders.

[Weather switches](fold8/mods/README.md) · [Thread storage](fold8/STATUS.md#thread-storage) · [World queries](fold8/STATUS.md#query-overlap) · [Exit](fold8/STATUS.md#lab-exit-default) · [Audio](fold8/STATUS.md#lab-dma)

<a id="lab"></a>
## Android test builds

- **Fullscreen resume** — in two paired menu tests the first fullscreen frame appeared after 52–55 ms, down from 169–170 ms. [Timing chart](https://librecityiv.github.io/LibreCityIV/results.html#resume) · [Run log](fold8/STATUS.md#lab-resume-dma)

<img src="site/arm64.svg" width="49%" alt="CPU time per displayed frame in two paired tests"> <img src="site/ps12.svg" width="49%" alt="Texture samples in one PS12 pass">

- **ARM64** — Kept x86 register values local while preserving memory access order in 22,545 game functions. CPU time per displayed frame fell by 10.5% and 8.6% in two paired tests.
- **Compiler** — Added profile-guided builds of game code. On the training route, CPU time fell by 6.6% and 4.7% relative to the register optimization alone. Separate builds keep XMM transfers in vectors and share checks across scalar SSE operations.
- **Post-processing** — Reduced 25 texture samples to 3 when PS12 selects the centre pixel. The pass matched pixel for pixel in three daylight frames and three rainy night frames. Estimated GPU cycles per displayed frame fell by 8.2% and 8.7% in two driving comparisons.
- **Frame pacing** — Added a fixed display schedule for short submission stalls and a limiter that sleeps until a deadline. The latter reduced CPU time but missed more display deadlines on the road.
- **DXVK and D3D9** — Fixed command alignment after indexed draws, removed duplicate texture binding checks and freed 116 KiB of tracking tables.
- **Audio** — Fixed mixer rounding and replay of previously consumed audio after an underrun. A shorter queue reduced the time from DirectSound write to OpenAL completion from 163–175 ms to about 80 ms. Speaker latency remains unmeasured.

[CPU runs](fold8/evidence/ordered-cpu.csv) used High textures in A–B–B–A order. Each sample covers 170 seconds and sums CPU time across threads per displayed interval. The tests used different routes and clocks. Each percentage applies to its own comparison.

[Daylight](fold8/STATUS.md#lab-post) · [Rainy night](fold8/STATUS.md#lab-wet) · [GPU cycles](fold8/STATUS.md#lab-blocks) · [Limiter](fold8/STATUS.md#lab-road-sleep)

<a id="early"></a>
## Earlier ARM64 builds and community mods

- **FusionFix 5.1.2** — Adapted selected code and shaders for CHSS shadows, ambient occlusion, SMAA, fog and sun shafts. Tested reading scene depth directly for ambient occlusion.
- **Various Fixes 2.5** — Verified that the base game opened all 30 relevant files. Preserved map and interior edits in three shared files.
- **City details** — Verified archive loading for Project Glass, More Visible Interiors, Better Tree LODs, Restored Graffiti and Restored Vegetation.
- **Our rendering fixes** — Corrected the night shadow setting, eliminating seven extra passes in a captured frame. Removed a dark stripe on the car body while keeping its road shadow. Fixed blotches on Lombank windows.

[Original authors and integration checks](fold8/mods/README.md#community) · [Current Builder selection](builder/MODS.md)

## Motion Lab on Mac

- **Movement** — added tests for braking after a run, stepping off a curb and settling into a fighting stance. Head attachments follow the adjusted pose.
- **Wet streets** — varied tyre spray with speed and road wetness and tested how a passing vehicle disturbs steam over street vents. These are isolated Mac experiments.

- **Animation** — Smoothed the switch from a right counterpunch to a physics-driven fall in one tested sequence. Also tried a feint into guard, a manual counter and an opponent’s high block.

<a id="ru"></a>
## Builder 0.1.0 для компьютера

- **Builder** — выпустили [готовые сборки](https://github.com/LibreCityIV/LibreCityIV/releases/tag/builder-v0.1.0) для macOS на Apple silicon, Windows x64 и Linux x64. Builder проверяет папку игры, компилирует код под ARM64, подписывает и проверяет APK на компьютере. Данные игры переносятся отдельно.
- **Выбор модов** — добавили [19 модов](builder/MODS.md), загрузку из релизов авторов, проверку архивов и локальный кэш. При смене набора можно использовать уже собранную библиотеку игры.
- **Совместимость** — объединили правки трёх общих таблиц объектов для Various Fixes и More Visible Interiors. Из Various Fixes берём 29 файлов, сохраняя исходные радиусы реакций прохожих. Из FusionFix подключаем только общий IMG-архив.

## Код Android в репозитории

- **Константы шейдеров** — добавили сравнение четырёх регистров за раз через ARM64 NEON и обход изменённых диапазонов D3D9. DXVK сохраняет адрес функции запроса размера окна и считывает актуальный размер на каждом кадре.
- **Возврат и выход** — вынесли перезапуск звука из потока интерфейса, убрали периодические пробуждения простаивающего потока и исправили зависание при закрытии игры на заставке.

- **Графика** — встроили Turnip, включили дисковый кэш шейдеров Mesa и DXVK. Перенесли поворот экрана в финальный проход Vulkan. Исправили запись глубины при смене материала.
- **Вывод кадра** — добавили повторный запрос 60 Гц при пересоздании поверхности. Исправили расчёт времени показа после паузы и синхронизацию Vulkan при смене поверхности.
- **Подгрузка мира** — заменили опрос каждые 10 мс сигналом о готовности данных. Устранили взаимную блокировку запросов к игровому миру и зависание при выходе.
- **Память** — объединили дескрипторы для нескольких отображений одного файла. Вернули в оборот стеки потоков после сбоев выделения памяти. Убрали чтение часов при мгновенной проверке одного объекта.
- **Рекомпиляция** — исправили границы таблиц переходов, округление x87, атомарный обмен и ожидание группы событий. Восстановили 2 344 записи таблицы обработки символов, включая кириллицу.
- **Звук** — повторное воспроизведение больше не перематывает активный буфер DirectSound. Устранили зацикливание при чтении последнего звукового отсчёта.
- **Погода** — добавили локальные порывы ветра во время дождя и рябь от шагов с учётом уклона и края лужи. Оба эффекта включаются отдельно и используют штатные шейдеры IV.

[Погода](fold8/mods/README.md) · [Память потоков](fold8/STATUS.md#thread-storage) · [Запросы к миру](fold8/STATUS.md#query-overlap) · [Выход](fold8/STATUS.md#lab-exit-default) · [Звук](fold8/STATUS.md#lab-dma)

<a id="lab-ru"></a>
## Тестовые сборки Android

- **Возврат из меню** — в двух парных тестах первый полноэкранный кадр появился через 52–55 мс вместо 169–170 мс. [График](https://librecityiv.github.io/LibreCityIV/results.html#resume) · [Условия проверки](fold8/STATUS.md#lab-resume-dma)

<img src="site/arm64.svg" width="49%" alt="Время CPU на показанный кадр в двух парах заездов"> <img src="site/ps12.svg" width="49%" alt="Выборки текстуры в одном проходе PS12">

- **ARM64** — в 22 545 функциях игры сохранили значения регистров x86 локально без изменения порядка обращений к памяти. В двух парах заездов время CPU на показанный кадр снизилось на 10,5% и 8,6%.
- **Компилятор** — добавили сборку игрового кода по профилю заезда. На тренировочном маршруте время CPU снизилось на 6,6% и 4,7% относительно версии с оптимизацией регистров. Отдельно проверили передачу XMM целыми векторами и общие проверки для цепочек операций SSE.
- **Постобработка** — сократили 25 выборок текстуры до 3, когда шейдер PS12 выбирает центральный пиксель. Результат прохода совпал пиксель в пиксель на трёх дневных кадрах и трёх кадрах дождливой ночью. В двух дорожных тестах расчётное число тактов GPU на показанный кадр снизилось на 8,2% и 8,7%.
- **Ритм кадров** — сохранили расписание показа при коротких задержках и добавили ожидание до заданного момента. Во втором режиме CPU работал меньше, но в движении участились пропуски сроков показа.
- **DXVK и D3D9** — исправили выравнивание команд отрисовки, убрали повторные проверки привязки текстур и освободили 116 КиБ служебных таблиц.
- **Звук** — исправили округление в микшере и повтор уже проигранных данных при опустошении очереди. В короткой очереди от записи DirectSound до отметки OpenAL проходило около 80 мс вместо 163–175 мс. Задержку до динамика не измеряли.

[Замеры CPU](fold8/evidence/ordered-cpu.csv) проводили с текстурами High в порядке А–Б–Б–А. Для каждого заезда брали 170 секунд и суммировали время всех потоков на интервал между показами кадров. Маршруты и частоты различались. Проценты из отдельных сравнений складывать нельзя.

[Дневные кадры](fold8/STATUS.md#lab-post) · [Дождливая ночь](fold8/STATUS.md#lab-wet) · [Такты GPU](fold8/STATUS.md#lab-blocks) · [Ограничитель кадров](fold8/STATUS.md#lab-road-sleep)

<a id="early-ru"></a>
## Ранние сборки ARM64 и моды сообщества

- **FusionFix 5.1.2** — адаптировали код и шейдеры мягких теней CHSS, контактного затенения, сглаживания SMAA, тумана и солнечных лучей. Для затенения отдельно проверили чтение глубины сцены.
- **Various Fixes 2.5** — подтвердили загрузку всех 30 файлов для основной игры. В трёх общих файлах сохранили правки карты и интерьеров.
- **Детали города** — проверили загрузку архивов Project Glass, More Visible Interiors, Better Tree LODs, Restored Graffiti и Restored Vegetation.
- **Наши правки графики** — исправили выбор настройки ночных теней и убрали семь лишних проходов в контрольном кадре. Убрали полосу на кузове машины, сохранив тень на дороге. Устранили пятна на окнах Lombank.

[Авторы модов и проверка интеграции](fold8/mods/README.md#community) · [Текущий каталог Builder](builder/MODS.md)

## Motion Lab на Mac

- **Движение** — добавили проверки остановки после бега, шага с бордюра и перехода в боевую стойку. Головные уборы следуют за движением головы.
- **Мокрая улица** — связали размер брызг из-под колёс со скоростью и влажностью дороги. Проверили, как проезжающая машина отклоняет пар из люков. Эти эксперименты доступны только на Mac.

- **Анимация** — смягчили рывок руки при переходе от правого контрудара к падению под действием физики в одной проверенной сцене. Отдельно опробовали финт с уходом в защиту, контрудар после блока и высокий блок соперника.

[Обзор проекта](docs/ru.md) · [Журнал испытаний](fold8/STATUS.md)
