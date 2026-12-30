#!/bin/bash
# Run from the checkout or a pinned tool bundle. All private paths are
# supplied by the local launcher. Each visit uses its own writable copy.
set -eu
umask 077
: "${MACPROFILE:?set the private Mac visual config}"
: "${CITY_BINS:?set the directory of the four Mac builds}"
: "${CITY_PACKS:?set the directory of the CE overlays}"
: "${CITY_RUNS:?set the parent of visit directories}"
test -f tools/motion/duel.py && test -d "$CITY_RUNS" || exit 1
export PYTHONPATH="$PWD/fold8/checks:$PWD/tools/motion:$PWD:${PYTHONPATH:-}"
export LC_ALL=en_US.UTF-8
export PYTHONDONTWRITEBYTECODE=1
echo
echo 'LIBERTY CITY    /    Брокер, Дюкс и Бохан  ·  06'
echo 'Подключите геймпад. После загрузки сделайте окно игры активным.'
echo 'Четыре нажатия Enter дают пять минут свободной игры в Remake.'
echo '1    Vanilla        Обычная IV в порте'
echo '2    Enhanced       FusionFix №2 и Various Fixes'
echo '3    Experimental   IV с изменениями поведения'
echo '4    Remake         Моды и изменения поведения'
echo
echo 'Любая версия запускается в 540p с высокими текстурами IV.'
echo 'Добавьте к номеру * для усиленной фильтрации, - для прежних текстур.'
echo 'Например, 4* запустит Remake с фильтрацией. Изменения действуют на один сеанс.'
read -r -p 'Версия [4]  ' choice
own=0
pack=0
opts=()
case "$choice" in
  [1-4]-) choice=${choice%?} ;;
  [1-4]\*) choice=${choice%?}; opts+=(--street-detail both) ;;
  *) opts+=(--street-detail textures) ;;
esac
case "${choice:-4}" in
  1) layer=vanilla ;;
  2) layer=enhanced; pack=1 ;;
  3) layer=experimental; own=1 ;;
  4) layer=remake; pack=1; own=1 ;;
  *) exit 1 ;;
esac
echo
echo '12   Свободная игра в Брокере, пешком или на машине'
echo '13   За руль у перекрёстка, одна минута'
echo '11   Гидрант под эстакадой, закат'
echo '1    Ночная улица в Брокере, одна минута пешком'
echo '2    Разбег и остановка'
echo '3    Вывеска на тротуаре'
echo '4    Уличный бой'
echo '5    Остановка в Дюксе под дождём'
echo '6    Машина, брызги и щит'
echo '7    Перекрёсток без щита'
echo '8    Мокрая дорожка в Бохане'
echo '9    Остановка на закате, бросок в стекло'
echo '10   Вход в бой с разбега'
read -r -p 'Место [12]  ' choice
host=iv
if (( pack )); then host=ff; fi
street=along
rules=stock
place=${choice:-12}
case "$place" in
  13) scene=parked; mode=$((own*7))
      echo 'Пустой Sultan стоит чуть левее впереди. Подойдите к правой двери.'
      echo 'Xbox   нажмите Y и дождитесь посадки. RT разгон, отпустите RT, тормозите LT.'
      echo 'После остановки отпустите LT и нажмите Y для выхода.'
      echo 'У светофора удерживайте X, чтобы переключить фары. Посмотрите на люк у левого колеса.' ;;
  12) scene=avenue; mode=$((own*7))
      read -r -p 'Сколько минут играть?  1, 5 или 15 [5]  ' minutes
      case "${minutes:-5}" in 1|5|15) opts+=(--roam-minutes "${minutes:-5}") ;; *) exit 1 ;; esac
      echo 'Пешеходы, машины и розыск работают по правилам IV. Можно сесть за руль.'
      echo 'Сеанс закончится при начале миссии, гибели или попадании в воду.' ;;
  11) scene=hydrant; mode=$own; opts+=(--sunset)
      if (( pack )); then opts+=(--scene-clock); fi
      echo 'Подождите, пока красная машина проедет. Затем подойдите к гидранту у банка.'
      echo 'Если он остался цел, попробуйте другой заезд.' ;;
  1) scene=avenue; mode=$((own*7))
     echo 'Пройдите до следующего светофора. Машины и прохожих выбирает сама игра.' ;;
  2) scene=stride; mode=$((own*15)); opts+=(--sunset)
     echo 'Разгонитесь с места, резко отпустите стик, развернитесь и перейдите через бордюр.' ;;
  3) scene=sign; mode=$((3-own)); opts+=(--sunset)
     echo 'Пройдите вплотную к краю щита. Отойдите и заденьте его ещё раз.' ;;
  4|10) scene=play
     echo '1    Рабочий'
     echo '2    Вышибала'
     echo '3    Строитель'
     if (( own )); then
       echo 'После обычного уклона в обе стороны можно ответить коротким хуком.'
       echo 'Для сравнения добавьте к номеру соперника - или +.'
       echo '3-   Строитель, только левый хук как в версии 05'
       echo '3+   Тот же вариант с коротким левым вместо добивания на Y'
     fi
     read -r -p 'Противник [2]  ' actor
     if (( own )); then
       case "$actor" in
         [1-3]-) actor=${actor%?}; rules=contact ;;
         [1-3]+) actor=${actor%?}; rules=contact-y ;;
         *) rules=contact-both ;;
       esac
     fi
     case "${actor:-2}" in
       1) npc=factory ;;
       2) npc=bouncer; street=across ;;
       3) npc=builder ;;
       *) exit 1 ;;
     esac
     arms=11
     if [[ "$place" == 10 ]]; then
       opts+=(--run-in); arms=15
       echo 'Начните с разбега. Перед первым ударом возьмите цель на LT.'
     fi
     if (( own )); then host=$host-fight; opts+=(--left-only --guard-motion "$arms" --sleeve); fi
     opts+=(--opponent "$npc")
     echo 'Xbox   LT захват цели   A защита и уклон   B и Y удары'
     echo 'Нажмите A в момент замаха. Если ушли в сторону, через полсекунды нажмите B или Y.'
     if (( own )); then echo 'После блока попробуйте отпустить A и сразу ответить.'; fi ;;
  5|9) scene=dukes; mode=1
     if [[ "$place" == 9 ]]; then
       opts+=(--sunset)
       if (( pack )); then opts+=(--scene-clock); fi
     elif (( own )); then mode=3; fi
     echo 'Кирпич чуть впереди справа. На Xbox подойдите к нему и нажмите LB.'
     echo 'Прицельтесь LT в стекло справа над перекладиной, бросьте RT.'
     if (( own )); then
       opts+=(--display-glass)
       echo 'Попробуйте выбить одну секцию. Результат зависит от силы удара и угла попадания.'
     else
       echo 'Стекло обычной прочности. Посмотрите, куда отскочит кирпич.'
     fi ;;
  6) scene=crossing; mode=$((own*15))
     echo 'Останьтесь на тротуаре. Проследите за машиной у щита и реакцией пешехода.' ;;
  8) scene=puddle; mode=$((own*2))
     echo 'Идите прямо по мокрой дорожке между скамейками. Развернитесь и пройдите по краю.' ;;
  7) scene=rain; mode=$((own*15))
     echo 'Идите по мокрому тротуару. Через несколько секунд мимо пешехода проедет машина.' ;;
  *) exit 1 ;;
esac
if (( own )) && [[ $scene == avenue || $scene == crossing || $scene == parked ]]; then
    host=$host-fight; rules=contact; opts+=(--left-only)
fi
if [[ $scene != play ]]; then opts+=(--hands-on --city-mode "$mode"); fi
if (( pack )); then
  wet=0
  if [[ $scene == rain || $scene == avenue || $scene == crossing || $scene == parked ]]; then
    wet=1
    echo '1    Облегчённый FF №2 с исправлением светофоров'
  else
    echo '1    Облегчённый FF №2'
  fi
  echo '2    Тот же профиль со SMAA'
  echo '3    Тот же профиль с FXAA'
  echo '4    Гамма Xbox 360, темнее в тенях'
  echo '5    Объёмный туман'
  if (( wet )); then
    echo '6    Дождь в свете фар, 4096 частиц'
    echo '7    Более густой дождь, 8192 частицы'
    echo '8    Ливень, 16 384 частицы'
  fi
  echo '9    Рассеянные тени (AO)'
  sunset=0
  if [[ $place == 2 || $place == 3 || $place == 9 || $place == 11 ]]; then
    sunset=1
    echo '10   Солнечные лучи на закате'
  fi
  echo '11   Отражения и грязь на кузове в стиле PC'
  echo '12   Экспозиция PC'
  echo '13   Объёмный туман до 1500 м'
  echo '14   Чёткие края теней'
  if [[ $scene != play ]]; then
    echo '15   Очень высокие тени с фильтром CHSS'
    echo '16   Очень высокие тени без CHSS'
  fi
  if (( wet )); then echo '17   Для сравнения с 1, прежний FF №2 без исправления светофоров'; fi
  approach=0
  if [[ $scene == avenue || $scene == parked ]]; then
    approach=1
    echo '18   Как в 1, с прежней адаптацией к свету при выходе на улицу'
    echo '19   Как в 1, с тенями от фонарей и без теней от фар'
  fi
  read -r -p 'Графика [1]  ' gfx
  case "${gfx:-1}" in
    1) preset=shaders ;;
    2) preset=smaa ;;
    3) preset=fxaa ;;
    4) preset=xenon ;;
    5) preset=fog ;;
    6) ((wet)) || exit 1; preset=rain-bright ;;
    7) ((wet)) || exit 1; preset=rain-8192 ;;
    8) ((wet)) || exit 1; preset=rain-16384 ;;
    9) preset=ao ;;
    10) ((sunset)) || exit 1; preset=sun ;;
    11) preset=pc-cars ;;
    12) preset=pc-exposure ;;
    13) preset=fog-1500 ;;
    14) preset=sharp ;;
    15|16) [[ $scene != play ]] || exit 1
        preset=sharp
        if [[ $gfx == 15 ]]; then preset=chss; fi
        opts+=(--high-shadows) ;;
    17) ((wet)) || exit 1; preset=shaders ;;
    18) ((approach)) || exit 1; preset=shaders ;;
    19) ((approach)) || exit 1; preset=night-lamps ;;
    *) exit 1 ;;
  esac
  if (( wet )) && [[ ${gfx:-1} != 17 ]]; then opts+=(--ff-emissive); fi
  if (( approach )) && [[ ${gfx:-1} != 18 ]]; then opts+=(--ff-meter); fi
  opts+=(--mod-pack "$CITY_PACKS/ce-$preset-both")
fi
if [[ $place != 12 && $place != 13 ]]; then
  echo 'На этой улице оставайтесь пешком. Для машины выберите 12 или 13.'
fi
echo 'Загрузка занимает около минуты. Для выхода закройте окно.'
echo 'Используется новая копия сохранения. Запись изображения и звука выключена.'
# Respect an active capture. The Mac host also locks before starting.
python3 -B - <<'PY'
import fcntl,subprocess
from pathlib import Path
guard=Path(subprocess.check_output(["getconf","DARWIN_USER_TEMP_DIR"],text=True).strip())/"gta4-visual-session.lock"
if guard.is_file() and not guard.is_symlink():
    with guard.open("rb") as f:
        try:
            fcntl.flock(f,fcntl.LOCK_SH|fcntl.LOCK_NB)
        except BlockingIOError:
            print("Уже идёт игра на Mac. Дождусь её завершения.",flush=True)
            fcntl.flock(f,fcntl.LOCK_SH)
PY
DIR=$(mktemp -d "$CITY_RUNS/play.XXXXXXXX")
python3 -B tools/motion/duel.py --host "$CITY_BINS/$host/mac_visual" --config "$MACPROFILE" --out "$DIR/take" --input "$scene" --profile "$rules" --street "$street" --layer "$layer" "${opts[@]}" || {
  if grep -Fqs VK_ERROR_DEVICE_LOST "$DIR/take/main.log"; then
    echo 'Видеодрайвер прервал вывод. Сеанс остановлен. Журнал оставлен в папке запуска.'
  else
    echo 'Сеанс прерван. Подробности сохранены в папке запуска.'
  fi
  echo "$DIR"
  exit 1
}
echo 'Игра завершена. Все изменения остались в отдельной копии.'
