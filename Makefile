.DEFAULT_GOAL := run

IMAGE := gaming-video-crew
TOPIC ?= Best Games of 2026
export TOPIC

.PHONY: build script run

build:
	docker build -t $(IMAGE) .

script: build
	mkdir -p outputs
	docker run --rm --env-file .env \
		-v "$(CURDIR)/outputs:/app/outputs" \
		$(IMAGE) "$$TOPIC"

run: build
	mkdir -p outputs
	docker run --rm --env-file .env \
		-v "$(CURDIR)/outputs:/app/outputs" \
		$(IMAGE) --full "$$TOPIC"
