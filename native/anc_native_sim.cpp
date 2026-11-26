// anc_native_sim.cpp
//
// Runs the firmware AncController through the same closed-loop duct
// simulation as anc_core.pipeline.simulate_closed_loop (no mic noise),
// on a case file written by tools/compare_native.py, and writes the
// true residual so Python can compare sample by sample.
//
// case file (text): N Dp Lc Ls_true Ls_hat horizon use_guard base_ref base_err
//                   then s_true[Ls_true], s_hat[Ls_hat], x[N], en[N]
// usage: anc_native_sim case.txt out.txt

#include <stdio.h>
#include <stdlib.h>
#include <vector>
#include "anc_controller.h"

int main(int argc, char** argv) {
    if (argc < 3) { fprintf(stderr, "usage: %s case.txt out.txt\n", argv[0]); return 2; }
    FILE* f = fopen(argv[1], "r");
    if (!f) { perror("case"); return 2; }

    int N, Dp, Lc, Lt, Lh, H, guard;
    double base_ref, base_err;
    if (fscanf(f, "%d %d %d %d %d %d %d %lf %lf", &N, &Dp, &Lc, &Lt, &Lh, &H, &guard,
               &base_ref, &base_err) != 9) return 2;

    std::vector<float> s_true(Lt), s_hat(Lh), x(N);
    std::vector<int> en(N);
    double v;
    for (int i = 0; i < Lt; i++) { if (fscanf(f, "%lf", &v) != 1) return 2; s_true[i] = (float)v; }
    for (int i = 0; i < Lh; i++) { if (fscanf(f, "%lf", &v) != 1) return 2; s_hat[i] = (float)v; }
    for (int i = 0; i < N;  i++) { if (fscanf(f, "%lf", &v) != 1) return 2; x[i] = (float)v; }
    for (int i = 0; i < N;  i++) { int e; if (fscanf(f, "%d", &e) != 1) return 2; en[i] = e; }
    fclose(f);

    AncParams p;
    p.predictor_horizon = (size_t)H;
    p.use_guard = guard != 0;

    AncController ctrl(s_hat.data(), s_hat.size(), p);
    if (base_ref > 0.0 && base_err > 0.0) ctrl.set_baseline((float)base_ref, (float)base_err);

    FixedFIR plant(s_true.data(), s_true.size());
    std::vector<float> line(Lc > 0 ? Lc : 1, 0.0f);
    int pos = 0;

    FILE* out = fopen(argv[2], "w");
    if (!out) { perror("out"); return 2; }

    AncStatus st = {};
    for (int i = 0; i < N; i++) {
        const float d = (i >= Dp) ? x[i - Dp] : 0.0f;
        ctrl.set_enabled(en[i] != 0);
        const float y = ctrl.compute_output(x[i]);

        float delayed = y;
        if (Lc > 0) { delayed = line[pos]; line[pos] = y; pos = (pos + 1) % Lc; }

        const float e = d + plant.process(delayed);
        st = ctrl.adapt(e);
        fprintf(out, "%.9g\n", e);
    }
    fprintf(out, "# trips=%u fault=%d percent=%.6f atten_db=%.6f\n",
            st.guard_trips, st.fault ? 1 : 0, st.percent_cancelled, st.attenuation_db);
    fclose(out);
    return 0;
}
