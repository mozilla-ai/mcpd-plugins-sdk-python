.PHONY: all help
all: help ## Default target
help: ## Show this help message
	@echo "Available targets:"
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-20s\033[0m %s\n", $$1, $$2}'

.PHONY: ensure-scripts-exec
ensure-scripts-exec: ## Make entry point scripts executable
	@# A sourced helper has no shebang and must stay non-executable, so that the mode
	@# git records keeps matching the working tree.
	@if [ -d scripts ]; then \
		for s in scripts/*.sh; do \
			if head -1 "$$s" 2>/dev/null | grep -q '^#!'; then chmod +x "$$s"; fi; \
		done; \
	fi

.PHONY: setup
setup: ensure-scripts-exec ## Setup development environment (installs uv and syncs dependencies)
	./scripts/setup_uv.sh

.PHONY: test
test: ## Run tests with pytest
	uv run pytest tests/ -v

.PHONY: lint
lint: ## Run pre-commit hooks on all files
	uv run pre-commit run --all-files

.PHONY: update-proto
update-proto: ensure-scripts-exec ## Vendor the proto for the ref in proto/PROTO_VERSION (override with PROTO_VERSION=vX.Y.Z)
	./scripts/update_proto.sh

.PHONY: generate-protos
generate-protos: ensure-scripts-exec ## Generate Python code from the vendored proto
	./scripts/generate_protos.sh

.PHONY: codegen-check
codegen-check: ensure-scripts-exec ## Fail when committed bindings do not match the vendored proto
	./scripts/codegen_check.sh

.PHONY: pin-check
pin-check: ensure-scripts-exec ## Fail when the vendored proto does not match its recorded ref upstream (needs network)
	./scripts/pin_check.sh

.PHONY: build-plugin
build-plugin: ensure-scripts-exec ## Build a plugin executable with PyInstaller (usage: make build-plugin PLUGIN=examples/simple_plugin)
	@if [ -z "$(PLUGIN)" ]; then \
		echo "Error: PLUGIN variable not set. Usage: make build-plugin PLUGIN=examples/simple_plugin"; \
		exit 1; \
	fi
	./scripts/build_plugin.sh $(PLUGIN)

.PHONY: build-plugin-prod
build-plugin-prod: ensure-scripts-exec ## Build a plugin with Nuitka for production (usage: make build-plugin-prod PLUGIN=examples/simple_plugin)
	@if [ -z "$(PLUGIN)" ]; then \
		echo "Error: PLUGIN variable not set. Usage: make build-plugin-prod PLUGIN=examples/simple_plugin"; \
		exit 1; \
	fi
	./scripts/build_plugin.sh $(PLUGIN) --nuitka

.PHONY: clean clean-build clean-caches clean-pyc
clean: clean-build clean-caches clean-pyc ## Clean generated files and caches

.PHONY: clean-build
clean-build: ## Clean build artifacts
	rm -rf build/ dist/ tmp/
	find . -type d -name "*.egg-info" -exec rm -rf {} + 2>/dev/null || true

.PHONY: clean-caches
clean-caches: ## Clean cache directories
	find . -type d -name ".pytest_cache" -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name ".ruff_cache" -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true

.PHONY: clean-pyc
clean-pyc: ## Clean Python bytecode files
	find . -type f -name "*.pyc" -delete
