# Интерпретатор упрощённого Pascal

Запускайте команды из каталога `pascal`. Исходный файл должен быть в UTF-8.

```bash
make help
make run
make run FILE=program.pas
uv run --no-project --python 3.12 main.py tmp_file.pas
```

По умолчанию `make run` выполняет `tmp_file.pas` и выводит `{"x": 5, "y": 2.5}`.
При успехе программа выводит одну строку JSON с переменными внешнего блока
и завершает работу с кодом `0`. Ошибки выводятся в `stderr`, код возврата — `1`.

```bash
make sync
make test
make coverage
make clean
```

`make sync` синхронизирует окружение `uv`, включая `pytest` и `coverage`.
`make clean` удаляет данные покрытия, а `make clean coverage` пересчитывает
отчёт с нуля. Из отчёта исключены `main.py` и тесты.
