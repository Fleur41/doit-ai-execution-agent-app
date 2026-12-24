TEST = docker compose -f docker-compose.test.yml

.PHONY: setup up down logs test lint migration
setup: ; ./scripts/setup-env.sh
up: setup ; docker compose up --build -d
down: ; docker compose down
logs: ; docker compose logs -f backend worker beat

test: ; $(TEST) build -q backend && $(TEST) run --rm backend pytest $(ARGS); s=$$?; $(TEST) down -v; exit $$s
lint: ; $(TEST) run --rm --no-deps backend ruff check .
# make migration m="add something"
migration: ; $(TEST) run --rm backend sh -c 'alembic upgrade head && alembic revision --autogenerate -m "$(m)"'
