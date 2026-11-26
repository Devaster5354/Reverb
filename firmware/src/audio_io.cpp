#include "audio_io.h"
#include <Arduino.h>
#include "driver/i2s.h"

static const i2s_port_t RX_PORT = I2S_NUM_0;
static const i2s_port_t TX_PORT = I2S_NUM_1;

// Config structs are filled field by field (not with an initializer
// list) so this builds regardless of field order / extra fields across
// ESP-IDF versions. Written for the legacy driver of Arduino-ESP32 2.x
// (platform espressif32 6.x, ESP-IDF 4.4), which platformio.ini pins.

bool audio_io_init() {
    pinMode(PIN_AMP_SD, OUTPUT);
    digitalWrite(PIN_AMP_SD, LOW);                // muted until the audio task enables it

    // ---- RX: INMP441 pair ----
    i2s_config_t rx = {};
    rx.mode = (i2s_mode_t)(I2S_MODE_MASTER | I2S_MODE_RX);
    rx.sample_rate = SAMPLE_RATE_HZ;
    rx.bits_per_sample = I2S_BITS_PER_SAMPLE_32BIT;
    rx.channel_format = I2S_CHANNEL_FMT_RIGHT_LEFT;
    rx.communication_format = I2S_COMM_FORMAT_STAND_I2S;
    rx.intr_alloc_flags = ESP_INTR_FLAG_LEVEL1;
    rx.dma_buf_count = DMA_BUF_COUNT;
    rx.dma_buf_len = DMA_BUF_LEN;
    rx.use_apll = false;                          // the ESP32-S3 has no audio PLL
    rx.tx_desc_auto_clear = false;
    rx.fixed_mclk = 0;

    i2s_pin_config_t rx_pins = {};
    rx_pins.mck_io_num = I2S_PIN_NO_CHANGE;
    rx_pins.bck_io_num = PIN_MIC_BCLK;
    rx_pins.ws_io_num = PIN_MIC_WS;
    rx_pins.data_out_num = I2S_PIN_NO_CHANGE;
    rx_pins.data_in_num = PIN_MIC_SD;

    if (i2s_driver_install(RX_PORT, &rx, 0, NULL) != ESP_OK) return false;
    if (i2s_set_pin(RX_PORT, &rx_pins) != ESP_OK) return false;

    // ---- TX: MAX98357A ----
    i2s_config_t tx = {};
    tx.mode = (i2s_mode_t)(I2S_MODE_MASTER | I2S_MODE_TX);
    tx.sample_rate = SAMPLE_RATE_HZ;
    tx.bits_per_sample = I2S_BITS_PER_SAMPLE_32BIT;
    tx.channel_format = I2S_CHANNEL_FMT_RIGHT_LEFT;
    tx.communication_format = I2S_COMM_FORMAT_STAND_I2S;
    tx.intr_alloc_flags = ESP_INTR_FLAG_LEVEL1;
    tx.dma_buf_count = DMA_BUF_COUNT;
    tx.dma_buf_len = DMA_BUF_LEN;
    tx.use_apll = false;
    tx.tx_desc_auto_clear = true;                 // underrun -> silence, not a repeat
    tx.fixed_mclk = 0;

    i2s_pin_config_t tx_pins = {};
    tx_pins.mck_io_num = I2S_PIN_NO_CHANGE;
    tx_pins.bck_io_num = PIN_SPK_BCLK;
    tx_pins.ws_io_num = PIN_SPK_WS;
    tx_pins.data_out_num = PIN_SPK_DOUT;
    tx_pins.data_in_num = I2S_PIN_NO_CHANGE;

    if (i2s_driver_install(TX_PORT, &tx, 0, NULL) != ESP_OK) return false;
    if (i2s_set_pin(TX_PORT, &tx_pins) != ESP_OK) return false;
    return true;
}

size_t audio_io_read_block(int32_t* ref, int32_t* err, size_t n) {
    static int32_t raw[DMA_BUF_LEN * 2];          // interleaved L,R
    if (n > DMA_BUF_LEN) n = DMA_BUF_LEN;
    size_t bytes = 0;
    i2s_read(RX_PORT, raw, n * 2 * sizeof(int32_t), &bytes, portMAX_DELAY);
    const size_t frames = bytes / (2 * sizeof(int32_t));
    for (size_t i = 0; i < frames; i++) {
#if SWAP_MIC_CHANNELS
        ref[i] = raw[2 * i + 1];
        err[i] = raw[2 * i];
#else
        ref[i] = raw[2 * i];                      // L/R pin low  -> left  -> reference
        err[i] = raw[2 * i + 1];                  // L/R pin high -> right -> error
#endif
    }
    return frames;
}

void audio_io_write_block(const int32_t* mono, size_t n) {
    static int32_t stereo[DMA_BUF_LEN * 2];
    if (n > DMA_BUF_LEN) n = DMA_BUF_LEN;
    for (size_t i = 0; i < n; i++) {
        stereo[2 * i] = mono[i];
        stereo[2 * i + 1] = mono[i];
    }
    size_t written = 0;
    i2s_write(TX_PORT, stereo, n * 2 * sizeof(int32_t), &written, portMAX_DELAY);
}

void audio_io_amp_enable(bool on) {
    digitalWrite(PIN_AMP_SD, on ? HIGH : LOW);
}
