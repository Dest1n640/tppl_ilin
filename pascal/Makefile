export FILE ?= tmp_file.pas

.PHONY: help run sync test clean coverage

help:
	@printf '%s\n' \
	  'make help                  показать справку' \
	  'make run                   запустить tmp_file.pas' \
	  'make run FILE=program.pas   запустить указанный файл' \
	  'make sync                  синхронизировать зависимости через uv' \
	  'make test                  запустить тесты' \
	  'make coverage              вывести покрытие' \
	  'make clean                 удалить данные покрытия'

run:
	@uv run --no-dev python main.py "$$FILE"

sync:
	uv sync

test:
	uv run python -m pytest -q

clean:
	uv run python -m coverage erase

coverage:
	uv run python -m coverage run -m pytest -q
	uv run python -m coverage report -m

ifneq ($(filter clean,$(MAKECMDGOALS)),)
coverage: clean
endif
