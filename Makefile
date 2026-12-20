.PHONY: install run test lint format migrate up down

install:
	python -m pip install -e ".[dev]"

run:
	uvicorn app.main:app --reload

test:
	coverage run -m pytest
	coverage report --show-missing --fail-under=80

lint:
	ruff check .
	ruff format --check .

format:
	ruff check --fix .
	ruff format .

migrate:
	alembic upgrade head

up:
	docker compose up --build

down:
	docker compose down
