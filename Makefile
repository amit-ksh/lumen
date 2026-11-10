.PHONY: help doctor infra-up infra-down infra-test-up infra-test-down api web dev test test-db lint build db-migrate seed-demo zeek-replay forwarder worker worker-follow test-e2e api-generate api-check
help:
	python scripts/mg.py --help
doctor infra-up infra-down infra-test-up infra-test-down api web test test-db lint build db-migrate seed-demo zeek-replay forwarder worker worker-follow test-e2e api-generate api-check:
	python scripts/mg.py $@
dev:
	@echo "Run make api, make worker-follow and make web in separate terminals."
