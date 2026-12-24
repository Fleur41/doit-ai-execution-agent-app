TEST = docker compose -f docker-compose.test.yml

ADB ?= $(or $(shell command -v adb),$(HOME)/Library/Android/sdk/platform-tools/adb)

.PHONY: setup up down logs test lint migration google mobile mobile-test mic mic-off
setup: ; ./scripts/setup-env.sh
up: setup ; docker compose up --build -d
# make google FILE=~/Downloads/client_secret_….json   (see docs/google.md)
google: ; ./scripts/setup-google.sh "$(FILE)" && docker compose up -d backend worker beat
down: ; docker compose down
logs: ; docker compose logs -f backend worker beat

test: ; $(TEST) build -q backend && $(TEST) run --rm backend pytest $(ARGS); s=$$?; $(TEST) down -v; exit $$s
lint: ; $(TEST) run --rm --no-deps backend ruff check .
# make migration m="add something"
migration: ; $(TEST) run --rm backend sh -c 'alembic upgrade head && alembic revision --autogenerate -m "$(m)"'

# Installs and opens the Android app on the connected phone or emulator. Run `make up` first.
mobile:
	$(ADB) reverse tcp:$(or $(BACKEND_PORT),8000) tcp:$(or $(BACKEND_PORT),8000)
	$(ADB) reverse tcp:$(or $(FRONTEND_PORT),3000) tcp:$(or $(FRONTEND_PORT),3000)  # Google sends the phone back here
	cd mobile && ./gradlew installDebug -PdoitServer=http://localhost:$(or $(BACKEND_PORT),8000)
	$(ADB) shell am start -n com.fleur41.doit/.MainActivity
# An emulator hears only silence until the computer's microphone is connected to it.
mic: ; $(ADB) -e emu avd hostmicon
mic-off: ; $(ADB) -e emu avd hostmicoff
mobile-test: ; cd mobile && ./gradlew testDebugUnitTest
