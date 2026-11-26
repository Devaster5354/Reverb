# Native (laptop) build of the firmware DSP core, for parity testing
# against the Python reference. No ESP32 toolchain needed.
#   make            build both test binaries into ./build (or BUILD=/some/dir)
#   make syntax     compile-check the ESP-only files against stub headers
#   make clean
# Normally driven by:  python tools/compare_native.py

CXX      ?= g++
CXXFLAGS ?= -O2 -std=c++17 -Wall -Wextra -I../firmware/src
SRC_DIR   = ../firmware/src
BUILD    ?= build

all: $(BUILD)/anc_native_sim $(BUILD)/features_native

$(BUILD):
	mkdir -p $(BUILD)

$(BUILD)/anc_native_sim: anc_native_sim.cpp $(SRC_DIR)/dsp_filters.cpp $(SRC_DIR)/anc_controller.cpp | $(BUILD)
	$(CXX) $(CXXFLAGS) -o $@ $^ -lm

$(BUILD)/features_native: features_native.cpp $(SRC_DIR)/anc_features.cpp | $(BUILD)
	$(CXX) $(CXXFLAGS) -o $@ $^ -lm

# Syntax/consistency check of the ESP-only files (main, audio_io,
# telemetry, display) against minimal STUB headers. This is NOT a real
# build -- the stubs only mirror the API calls these files make -- but it
# catches typos and mismatches between the project's own headers.
# -std=gnu++11 mimics the older toolchain Arduino-ESP32 2.x ships.
syntax:
	for f in main audio_io telemetry display; do \
	  $(CXX) -std=gnu++11 -fsyntax-only -Wall -Wextra -DARDUINO=1 -DBOARD_HAS_PSRAM \
	    -Istubs -I../firmware/src ../firmware/src/$$f.cpp || exit 1; done
	for f in dsp_filters anc_controller anc_features; do \
	  $(CXX) -std=gnu++11 -fsyntax-only -Wall -Wextra -I../firmware/src ../firmware/src/$$f.cpp || exit 1; done
	@echo "syntax check passed"

clean:
	rm -rf build
