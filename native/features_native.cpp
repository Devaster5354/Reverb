// features_native.cpp
//
// Reads FEATURE_WINDOW_SAMPLES float32 samples (binary, oldest first)
// and prints the six slow features, the two fast features (last
// FAST_WINDOW_SAMPLES samples), and the classifier/gate headers' output
// (also a compile check for ml_models.h and gate.h).
// usage: features_native window.f32

#include <stdio.h>
#include <vector>
#include "anc_features.h"
#include "gate.h"
#include "ml_models.h"

int main(int argc, char** argv) {
    if (argc < 2) { fprintf(stderr, "usage: %s window.f32\n", argv[0]); return 2; }
    std::vector<float> w(FEATURE_WINDOW_SAMPLES);
    FILE* f = fopen(argv[1], "rb");
    if (!f) { perror("window"); return 2; }
    if (fread(w.data(), sizeof(float), w.size(), f) != w.size()) { fprintf(stderr, "short read\n"); return 2; }
    fclose(f);

    MlFeatures m;
    compute_features(w.data(), w.size(), &m);
    FastFeatures q;
    compute_fast_features(w.data() + (FEATURE_WINDOW_SAMPLES - FAST_WINDOW_SAMPLES),
                          FAST_WINDOW_SAMPLES, &q);

    printf("dominant_freq_hz %.9g\nspectral_flatness %.9g\nperiodicity_score %.9g\n"
           "band_energy_ratio %.9g\nrms_level %.9g\nmodulation_index %.9g\n"
           "speech_ratio %.9g\npeak_conc %.9g\n",
           m.dominant_freq_hz, m.spectral_flatness, m.periodicity_score,
           m.band_energy_ratio, m.rms_level, m.modulation_index, q.speech_ratio, q.peak_conc);

    const ClassificationResult r = classify(m);
    TwoTierGate gate;
    gate.update_fast(q.speech_ratio, q.peak_conc);
    gate.update_slow(r.class_id);
    printf("class %d\nconfidence %.6f\ngate_active %d\n", r.class_id, r.confidence, gate.active() ? 1 : 0);
    return 0;
}
