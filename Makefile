COMPOSE = docker compose

up:setup
	$(COMPOSE) up -d --build

ps:
	$(COMPOSE) ps

down:
	$(COMPOSE) down

logs:
	$(COMPOSE) logs -f

setup:
	sh scripts/first_start_setup.sh

.PHONY: up ps down logs setup