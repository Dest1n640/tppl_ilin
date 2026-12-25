export FILE ?= tmp_file.glow
export DEVICE :=
export BAUD :=

.PHONY: help run sync test clean coverage

help:
	@printf '%s\n' \
	  'make help                      показать справку' \
	  'make run                       запустить tmp_file.glow в симуляции' \
	  'make run FILE=program.glow     запустить указанный файл' \
	  'make run DEVICE=/dev/ttyUSB0   отправить кадры на устройство' \
	  'make run DEVICE=/dev/ttyUSB0 BAUD=9600   задать скорость порта в бодах' \
	  'make sync                      синхронизировать зависимости через uv' \
	  'make test                      запустить тесты' \
	  'make coverage                  вывести покрытие' \
	  'make clean                     удалить данные покрытия'

run:
	@uv run --no-dev python main.py "$$FILE" $(if $(DEVICE),--device "$$DEVICE") $(if $(BAUD),--baud "$$BAUD")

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
