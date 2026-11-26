Minimal stand-ins for the Arduino-ESP32 / ESP-IDF / library headers, used ONLY by
`make syntax` (a -fsyntax-only pass over main.cpp, audio_io.cpp, telemetry.cpp,
display.cpp). They mirror just the calls this project makes, so the check finds
typos and mismatches between the project's own files. It does NOT prove the code
builds against the real libraries -- only `pio run` does that.
