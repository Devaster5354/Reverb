#pragma once
#include <stddef.h>
#include <stdint.h>
#include "config.h"

// Two I2S peripherals:
//   RX  (stereo): left slot = reference mic, right slot = error mic
//   TX  (stereo): the SAME anti-noise sample in both slots, so the
//                 MAX98357A output level doesn't depend on its
//                 SD_MODE channel-select state
bool audio_io_init();

// Blocking: returns when `n` frames (<= DMA_BUF_LEN) have been read.
size_t audio_io_read_block(int32_t* ref, int32_t* err, size_t n);

// Blocking: may wait for DMA space. `mono` is 32-bit left-justified.
void audio_io_write_block(const int32_t* mono, size_t n);

// Hardware mute: MAX98357A SD_MODE low = shutdown.
void audio_io_amp_enable(bool on);
