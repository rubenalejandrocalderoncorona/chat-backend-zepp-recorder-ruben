VERSION := 0.1-$(shell date '+%Y%m%d')

all:
	docker compose build

test:
	docker compose up --build

release: all
	docker tag registry.vpn/ai-chat-backend:latest registry.vpn/ai-chat-backend:$(VERSION)
	docker push registry.vpn/ai-chat-backend:$(VERSION)
	# ---
	# READY: registry.vpn/ai-chat-backend:$(VERSION)
