IMAGE_REGISTRY ?= quay.io
IMAGE_REPO ?= $(IMAGE_REGISTRY)/$(USER)/oran-must-gather
IMAGE_TAG ?= latest
IMAGE ?= $(IMAGE_REPO):$(IMAGE_TAG)

# Target platform. Defaults to linux/amd64 (what OpenShift hubs run), even when
# building on an arm64 Mac. Use `make build-arm64` for a native arm64 image.
PLATFORM ?= linux/amd64

.PHONY: build push clean build-amd64 build-arm64 push-amd64 push-arm64

build:
	podman build --platform $(PLATFORM) --no-cache -f Containerfile -t $(IMAGE) .

push: build
	podman push $(IMAGE)

# Explicit per-architecture images: <tag> for amd64, <tag>-arm64 for arm64.
build-amd64:
	$(MAKE) build PLATFORM=linux/amd64

build-arm64:
	$(MAKE) build PLATFORM=linux/arm64 IMAGE_TAG=$(IMAGE_TAG)-arm64

push-amd64: build-amd64
	podman push $(IMAGE)

push-arm64: build-arm64
	podman push $(IMAGE_REPO):$(IMAGE_TAG)-arm64

clean:
	podman rmi $(IMAGE) $(IMAGE_REPO):$(IMAGE_TAG)-arm64 2>/dev/null || true
