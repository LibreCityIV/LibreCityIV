# Газетный автомат после одного удара

**Первым проверить `cj_ny_pap_disp_1` в чистой IV, без замены модели и новой физики.** Цель — при наезде один раз разлетаются газеты, при следующем касании пачки уже нет, корпус по-прежнему мешает. [Разлёт описан для IV](https://www.grandtheftwiki.com/The_Liberty_Tree), но номер модели и коллизия в этом описании неизвестны. Если IV уже даёт всю сцену, ничего добавлять не нужно.

## Почему именно этот автомат

В [обзоре улицы](mods-and-destruction.ru.md#evidence) у `bm_ny_paper_disp` всего одна группа. У `cj_ny_pap_disp_1` в `.tune` три группы и семь дочерних записей. Только у пачки `PAP_DISP_1_bundle` есть `disappearsWhenDead`. Её метка по [Sollumz](motion-fragments.ru.md#effects) совпала с единственной для этой модели записью `DST_NEWSPAPER_BUNDLE` в `amenitie.ide`, имя есть в `entityFx.dat`. У похожего `cj_ny_pap_disp_7` метка нулевая и группа одна. **В первых секциях 38 отдельных WPL размещений этих автоматов не найдено.** Загруженная модель, доступность пачки снаружи и порядок контактов неизвестны.

## Что исполнила IV

Mac arm64, база `76af1c9`, PC CE 1.2.0.59 x86 в Unicorn. Из [двух тестовых сфер](../fold8/checks/motion_fragment.py) одна служила опорой. Второй по очереди задавал порог, прочность, признак удаления и метку группы. Массы оставил тестовыми. В точку пересечения луча со второй сферой подал импульс из `impact/depleted` (60 × 2). Сохранил состояние, повторил лучи в обе стороны и намеренно подал устаревшее событие по тому же номеру.

| Вторая сфера | Коллизия после первого удара | Поиски эффекта за два события |
| --- | --- | --- |
| Пачка | Форма снята, масса сборки 6 → 5 | 1 + 0 |
| Та же пачка с меткой эффекта от автомата № 2 | Снята | 0 + 0 |
| Та же пачка без признака удаления | Осталась при нулевой прочности | 0 + 0 |
| Дверца, отдельный прогон | Осталась при нулевой прочности | 0 + 0 |
| [Окно остановки](motion-objects.ru.md#scope) `bm_busstop7` | Осталось, прочность 5250 → 5130 | 0 + 0 |

Опора сохранилась во всех случаях. Когда на целый образец перенёс только позу после разрушения, лучи по-прежнему попадали в обе формы. Клип не проигрывался. Словарь частиц пуст. Снятие локальной формы доказано. Отделение самостоятельного тела, звук, частицы и столкновение на карте не проверялись.

В [Source SDK](https://github.com/ValveSoftware/source-sdk-2013/blob/master/src/game/server/func_break.cpp#L994-L1048) число обломков можно свести к нулю, сохранив снятие коллизии. Вариант с принудительным разрушением по примеру [команды V](https://github.com/citizenfx/natives/blob/master/OBJECT/BreakObjectFragmentChild.md) пропустил бы главный вопрос — до какой части дошёл штатный удар IV.

## Решающий заезд

На чистой IV подтвердить экземпляр и его [WFT](https://openrage.dev/gta-iv/#collisions). Сравнить скользящее касание корпуса и один прямой наезд на свежий автомат. До и после проверить попадания по пачке и корпусу с двух сторон **в текущих координатах предмета**. Автомат может уехать целиком. Сверить первый переход группы, вид, звук и повторный контакт. Если у пачки нет отдельной доступной формы или модель не встречается, снять кандидата. Не усиливать [общий урон](motion-objects.ru.md#power).

Только если пачка исчезает без разлёта, сравнить с отключаемым вариантом — вызвать штатный эффект один раз при подтверждённом снятии части, если IV ещё не вызвала его сама. По умолчанию выключить. На ARM64 у исходного варианта нет добавочной работы. Цена опции — проверка события и отрисовка листов, без опроса улицы и новых физических тел. Время на устройстве не измерялось.

По архивному `MODS-PLAN` (`84b26627`) сверил [пакет SDK6](../fold8/mods/archives.tsv). Подстановка отдельных файлов сохранила настройки и привязку. В `Ash_HiRes_Misc_IV.img` есть словарь текстур `cj_paper_box_red.wtd`. Файла `cj_ny_pap_disp_1.wft` там и в двух проверенных IMG FusionFix (общем и IV) нет. С [Props Restoration](https://www.nexusmods.com/gta4/mods/834) и [Various Fixes](https://github.com/valentyn-l/GTAIV.EFLC.Various.Fixes/blob/verified_2.5/README.md) заново сверить экземпляр и группу. При подмене или повторном использовании адреса сбросить привязку. Совместный запуск не проверялся.

<details>
<summary>Повтор на Mac с личной CE и Sollumz dab5499</summary>

Python 3.14, pefile 2024.8.26, Unicorn 2.1.4. Для сравнения отдельных файлов повторить первую команду с `--update "$UPDATE"`. Вторая команда использует исходные 147 проверок и их готовые запросы. Четвёртая координата ответа луча равна нулю, поэтому для точки импульса взяты только XYZ с сохранением четвёртой координаты входа.

```sh
python3 -B fold8/checks/fragment_survey.py "$IV_ROOT" --sollumz "$SOLLUMZ" \
  --model cj_ny_pap_disp_1 --model cj_ny_pap_disp_7 --model bm_ny_paper_disp
PYTHONPATH="fold8/checks${PYTHONPATH:+:$PYTHONPATH}" python3 -B - "$IV_ROOT/GTAIV.exe" <<'PY'
import struct, sys
import motion_fragment as f

image = f.ce_jit.read_image(sys.argv[1])
cases = {c["name"]: c for c, result in f.check(image)}
impact = cases["impact/depleted"]

def rays(mem, gone):
    for direction in (1, -1):
        for x, expected in ((.25, 0), (.314, -1 if gone else 1), (.42, -1)):
            c = cases[f"paired/0/{direction}/{x}"]
            query = {p: c["mem"][p] for p in (f.RAY, f.RAY + 0x9A0, f.HIT)}
            r = f.reference(dict(c, mem={**mem, **query}), image)
            hit, = r["out"]
            assert (struct.unpack_from("<H", hit, 82)[0] if r["eax"] else -1) == expected
            if direction == 1 and x == .314:
                xyz = hit[16:28]
    return xyz

for label, bone, fx, remove, gate, health, gone in (
    ("bundle", 32700, 32700, 1, .01, .01, True),
    ("other FX", 32700, 3754, 1, .01, .01, True),
    ("flag off", 32700, 32700, 0, .01, .01, False),
    ("flap", 38001, 32700, 0, 10, 100, False),
    ("window", 27181, 27181, 1, 100, 5250, False),
):
    m = impact["mem"].copy()
    leaf, slot = f.LEAF + 0x10C, f.FX + 0x120
    m[leaf] = m[leaf][:7] + bytes([remove]) + f.floats(gate, health)
    m[f.HEALTH] = f.floats(5250, health)
    m[f.BONES + 0xF6] = struct.pack("<H", bone)
    m[slot] = m[slot][:8] + f.words(fx) + m[slot][12:]
    event = m[f.EVENT][:16] + rays(m, False) + m[f.EVENT][28:]
    for i in range(2):
        m[f.EVENT] = event
        r = f.reference(dict(impact, mem=m, out=[(f.RANDOM, 8), (f.DATA, 0x100000)]), image)
        rng, state = r["out"]
        assert struct.unpack_from("<f", state, f.CACHE + 0x3C - f.DATA)[0] == (5 if gone else 6)
        shapes = struct.unpack_from("<2I", state, f.SHAPES - f.DATA)
        assert shapes == (f.SPHERE, 0 if gone else f.SPHERE + 0x200)
        if label == "bundle" and i == 0:
            p = f.MATRICES - f.DATA
            pose = state[p:p+128]
            assert pose != m[f.MATRICES]
            rays({**m, f.MATRICES: pose}, False)
        m = {p: b for p, b in m.items() if p < f.DATA}
        m.update({f.RANDOM: rng, f.DATA: state})
        rays(m, gone)
        count = r["path"].count(f.LOOKUP)
        assert count == int(gone and bone == fx and i == 0)
        print(label, i + 1, struct.unpack_from("<f", state, f.HEALTH + 4 - f.DATA)[0], count)
PY
```

</details>
