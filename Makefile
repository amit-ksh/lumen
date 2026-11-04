.PHONY: help doctor infra-up infra-down api web dev test lint build db-migrate seed-demo zeek-replay forwarder test-e2e
help:
	python scripts/mg.py --help
doctor infra-up infra-down api web test lint build db-migrate seed-demo zeek-replay forwarder test-e2e:
	python scripts/mg.py $@
dev:
	@echo "Run make api and make web in separate terminals."
