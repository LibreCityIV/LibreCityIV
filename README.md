![LibreCity IV · Open code. Open city.](site/mark.svg)

# LibreCity IV

**Independent tools for studying GTA IV on Android.** Our first goal is to find out which settings keep motion smooth as a phone warms up. This private preview contains an audit, two sample runs and offline checks. No game, installer or mod files are included.

[Каталог модов](catalog/README.md)　·　[Методика](docs/audit.md)　·　[Замеры](profiles/README.md)　·　[Как помочь](CONTRIBUTING.md)

## С чего начать

| Хочу… | Открыть |
|---|---|
| Узнать, какие моды можно включить | [33 карточки с источниками и условиями](catalog/README.md) |
| Поискать по автору или файлу | [Локальный каталог](site/index.html) · открыть в браузере из копии репозитория |
| Понять, почему меняется освещение | [Шесть пересечений FusionFix и G5](docs/audit.md#light) |
| Проверить цифры на реальном примере | [День и ночь на одном устройстве](profiles/README.md) |
| Изучить прототипы и среду запуска | [Лаборатория](lab/README.md) |

**Подготовка к выпуску**　6 кандидатов в комплект · 6 автозагрузок у авторов · 8 установок с участием игрока · 13 отложено.

Выпуск игровых компонентов пока закрыт. В каталоге указаны предлагаемые способы получения. Для каждого файла нужно подтвердить происхождение, права и совместимость. Проект не связан с Rockstar Games. Для игры потребуется собственная копия GTA IV.

## Для разработчиков

Проверка из корня репозитория работает локально на Python 3.10+ без телефона, сети и дополнительных пакетов.

```sh
python3 tools/check.py
```

[Данные каталога](catalog/mods.json) · [Контрольные суммы](catalog/archives.json) · [Ведомость файлов](catalog/files.tsv) · [Границы распространения](docs/rights.md)
