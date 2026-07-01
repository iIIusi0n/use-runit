IMAGE_PREFIX ?= use-runit
BENCHMARK_ITERATIONS ?= 5

.PHONY: build smoke benchmark clean

build:
	IMAGE_PREFIX="$(IMAGE_PREFIX)" ./scripts/build.sh

smoke: build
	IMAGE_PREFIX="$(IMAGE_PREFIX)" ./scripts/smoke.sh

benchmark: build
	IMAGE_PREFIX="$(IMAGE_PREFIX)" ./scripts/benchmark.py --iterations "$(BENCHMARK_ITERATIONS)"

clean:
	-docker rm -f use-runit-smoke-runit use-runit-smoke-supervisord >/dev/null 2>&1
	-docker rm -f use-runit-bench-runit use-runit-bench-supervisord >/dev/null 2>&1

