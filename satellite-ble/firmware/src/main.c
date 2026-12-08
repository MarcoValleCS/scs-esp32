/*
 * Satellite vocale BLE per Home Assistant su Seeed XIAO nRF54L15 Sense.
 *
 * Microfono PDM a 16 kHz -> parola di attivazione "hey jarvis" sul chip ->
 * audio IMA ADPCM in notifica BLE verso l'integrazione ble_voice_satellite di
 * Home Assistant, che fa il resto (Speech-to-Phrase, intenti, luci).
 */
#include <math.h>
#include <string.h>

#include <zephyr/audio/dmic.h>
#include <zephyr/device.h>
#include <zephyr/drivers/gpio.h>
#include <zephyr/kernel.h>
#include <zephyr/logging/log.h>
#include <zephyr/sys/atomic.h>

#include "adpcm.h"
#include "ble.h"
#include "version.h"
#include "wakeword.h"

LOG_MODULE_REGISTER(main, LOG_LEVEL_INF);

#define SAMPLE_RATE      16000
#define BLOCK_SAMPLES    160 /* 10 ms */
#define BLOCK_BYTES      (BLOCK_SAMPLES * sizeof(int16_t))
#define BLOCK_COUNT      12
#define STREAM_MAX_MS    8000
#define STATS_PERIOD_MS  10000
#define WORD_BUTTON      0xFF

K_MEM_SLAB_DEFINE_STATIC(mic_slab, BLOCK_BYTES, BLOCK_COUNT, 4);

static const struct device *const mic = DEVICE_DT_GET(DT_NODELABEL(dmic_dev));
static const struct gpio_dt_spec led = GPIO_DT_SPEC_GET(DT_ALIAS(led0), gpios);
#if DT_NODE_HAS_STATUS(DT_ALIAS(sw0), okay)
#define HAVE_BUTTON 1
static const struct gpio_dt_spec button = GPIO_DT_SPEC_GET(DT_ALIAS(sw0), gpios);
static struct gpio_callback button_cb;
#endif

/* ---------------------------------------------------------------- LED --- */

enum led_mode {
	LED_IDLE,
	LED_LISTENING,
	LED_PROCESSING,
	LED_OK,
	LED_ERROR,
};

static atomic_t led_mode = ATOMIC_INIT(LED_IDLE);
static int64_t led_since;

static void led_set(enum led_mode mode)
{
	led_since = k_uptime_get();
	atomic_set(&led_mode, mode);
}

static void led_thread(void *a, void *b, void *c)
{
	ARG_UNUSED(a);
	ARG_UNUSED(b);
	ARG_UNUSED(c);

	for (;;) {
		int64_t now = k_uptime_get();
		int64_t t = now - led_since;
		bool on = false;

		switch (atomic_get(&led_mode)) {
		case LED_LISTENING:
			on = true;
			break;
		case LED_PROCESSING:
			on = (t / 100) % 2 == 0;
			break;
		case LED_OK: /* due lampi */
			on = t < 80 || (t >= 200 && t < 280);
			if (t > 500) {
				atomic_set(&led_mode, LED_IDLE);
			}
			break;
		case LED_ERROR: /* cinque lampi rapidi */
			on = t < 500 && (t / 50) % 2 == 0;
			if (t > 700) {
				atomic_set(&led_mode, LED_IDLE);
			}
			break;
		default: /* scollegato: lampo breve ogni 2 s; collegato: spento */
			on = ble_connections() == 0 && (now % 2000) < 40;
			break;
		}
		gpio_pin_set_dt(&led, on);
		k_sleep(K_MSEC(20));
	}
}

K_THREAD_DEFINE(led_tid, 768, led_thread, NULL, NULL, NULL, 10, 0, 0);

/* ----------------------------------------------------------- comandi --- */

static atomic_t req_start;
static atomic_t req_stop;

static void on_command(const uint8_t *data, size_t len)
{
	switch (data[0]) {
	case CMD_STOP_AUDIO:
		atomic_set(&req_stop, 1);
		break;
	case CMD_START_AUDIO:
		atomic_set(&req_start, 1);
		break;
	case CMD_STATE:
		if (len >= 2) {
			static const enum led_mode map[] = {
				LED_IDLE, LED_LISTENING, LED_PROCESSING, LED_OK, LED_ERROR,
			};
			if (data[1] < ARRAY_SIZE(map)) {
				led_set(map[data[1]]);
			}
		}
		break;
	default:
		break;
	}
}

#ifdef HAVE_BUTTON
static void button_pressed(const struct device *dev, struct gpio_callback *cb, uint32_t pins)
{
	ARG_UNUSED(dev);
	ARG_UNUSED(cb);
	ARG_UNUSED(pins);
	atomic_set(&req_start, 1);
}
#endif

/* ---------------------------------------------------------- streaming --- */

static bool streaming;
static int64_t stream_deadline;
static struct adpcm_state enc;
static uint8_t seq;
static size_t pkt_samples;
static int16_t acc[2 * (AUDIO_MAX_PAYLOAD - AUDIO_HEADER)];
static size_t acc_n;
static uint32_t pkt_sent, pkt_dropped;

/*
 * Controllo automatico del guadagno sull'audio inviato a Home Assistant: il
 * microfono PDM della XIAO dà livelli bassi (voce a 1-2 m: picchi ~100-500).
 * Scende subito se il blocco da 10 ms andrebbe oltre AGC_CEIL, risale piano
 * (+2% ogni 10 ms) finché il picco resta sotto AGC_FLOOR.
 */
#define AGC_MAX   ((float)CONFIG_SAT_AGC_MAX_GAIN)
#define AGC_START ((float)CONFIG_SAT_AGC_START_GAIN)
#define AGC_CEIL  20000.0f
#define AGC_FLOOR 8000.0f

static float agc_gain = AGC_START;
static float agc_min_seen = 1e9f, agc_max_seen;

static void send_packet(size_t n)
{
	uint8_t pkt[AUDIO_MAX_PAYLOAD];

	n &= ~(size_t)1;
	if (n == 0) {
		return;
	}
	pkt[0] = seq++;
	pkt[1] = (uint8_t)(enc.predictor & 0xFF);
	pkt[2] = (uint8_t)((uint16_t)enc.predictor >> 8);
	pkt[3] = enc.index;
	adpcm_encode(&enc, acc, n, &pkt[AUDIO_HEADER]);

	if (ble_send_audio(pkt, AUDIO_HEADER + n / 2) == 0) {
		pkt_sent++;
	} else {
		pkt_dropped++;
	}
	acc_n -= n;
	memmove(acc, &acc[n], acc_n * sizeof(int16_t));
}

static void stream_start(uint8_t word, uint8_t score)
{
	size_t payload = ble_audio_payload();

	if (payload == 0) {
		LOG_WRN("nessun client collegato: niente streaming");
		led_set(LED_ERROR);
		return;
	}
	pkt_samples = (payload - AUDIO_HEADER) * 2;
	adpcm_reset(&enc);
	seq = 0;
	acc_n = 0;
	pkt_sent = 0;
	pkt_dropped = 0;
	agc_gain = AGC_START;
	agc_min_seen = 1e9f;
	agc_max_seen = 0.0f;
	atomic_set(&req_stop, 0);

	uint8_t evt[3] = {EVT_WAKE, word, score};

	ble_send_ctrl(evt, sizeof(evt));
	streaming = true;
	stream_deadline = k_uptime_get() + STREAM_MAX_MS;
	led_set(LED_LISTENING);
	LOG_INF("streaming avviato (%s, %u/255), %u campioni per pacchetto",
		word == WORD_BUTTON ? "comando" : "hey jarvis", score, (unsigned)pkt_samples);
}

static void stream_push(const int16_t *pcm, size_t n)
{
	int32_t peak = 1;

	for (size_t i = 0; i < n; i++) {
		peak = MAX(peak, pcm[i] < 0 ? -(int32_t)pcm[i] : pcm[i]);
	}
	if (peak * agc_gain > AGC_CEIL) {
		agc_gain = MAX(AGC_CEIL / (float)peak, 1.0f);
	} else if (peak * agc_gain < AGC_FLOOR) {
		agc_gain = MIN(agc_gain * 1.02f, AGC_MAX);
	}
	agc_min_seen = MIN(agc_min_seen, agc_gain);
	agc_max_seen = MAX(agc_max_seen, agc_gain);

	for (size_t i = 0; i < n; i++) {
		int32_t v = lroundf(pcm[i] * agc_gain);

		acc[acc_n++] = (int16_t)CLAMP(v, INT16_MIN, INT16_MAX);
		if (acc_n == pkt_samples) {
			send_packet(acc_n);
		}
	}
}

static void stream_stop(uint8_t reason)
{
	send_packet(acc_n);

	uint8_t evt[2] = {EVT_AUDIO_END, reason};

	ble_send_ctrl(evt, sizeof(evt));
	streaming = false;
	wakeword_reset();
	if (reason != END_REQUESTED) {
		led_set(LED_IDLE);
	} else if (atomic_get(&led_mode) == LED_LISTENING) {
		led_set(LED_PROCESSING);
	}
	LOG_INF("streaming fermato (motivo %u): %u pacchetti, %u scartati, guadagno %d-%d", reason,
		pkt_sent, pkt_dropped, (int)agc_min_seen, (int)agc_max_seen);
}

/* ------------------------------------------------------------ audio --- */

static uint32_t isqrt64(uint64_t v)
{
	uint64_t r = 0, bit = 1ULL << 62;

	while (bit > v) {
		bit >>= 2;
	}
	while (bit) {
		if (v >= r + bit) {
			v -= r + bit;
			r = (r >> 1) + bit;
		} else {
			r >>= 1;
		}
		bit >>= 2;
	}
	return (uint32_t)r;
}

/* Filtro passa-alto ~25 Hz per togliere la componente continua del PDM.
 * In virgola mobile: con gli interi lo shift a destra arrotonda sempre verso
 * il basso e lascia uno scostamento fisso di circa -50. */
static float dc_x1, dc_y1;

static void dc_block(int16_t *pcm, size_t n)
{
	for (size_t i = 0; i < n; i++) {
		float x = pcm[i];
		float y = x - dc_x1 + 0.99f * dc_y1;

		dc_x1 = x;
		dc_y1 = y;
		pcm[i] = (int16_t)CLAMP(lroundf(y), INT16_MIN, INT16_MAX);
	}
}

static int mic_start(void)
{
	struct pcm_stream_cfg stream = {
		.pcm_rate = SAMPLE_RATE,
		.pcm_width = 16,
		.block_size = BLOCK_BYTES,
		.mem_slab = &mic_slab,
	};
	struct dmic_cfg cfg = {
		.io = {
			.min_pdm_clk_freq = 1000000,
			.max_pdm_clk_freq = 3250000,
			.min_pdm_clk_dc = 40,
			.max_pdm_clk_dc = 60,
		},
		.streams = &stream,
		.channel = {
			.req_num_streams = 1,
			.req_num_chan = 1,
		},
	};

	cfg.channel.req_chan_map_lo = dmic_build_channel_map(0, 0, PDM_CHAN_LEFT);

	if (!device_is_ready(mic)) {
		LOG_ERR("microfono non pronto");
		return -ENODEV;
	}
	int err = dmic_configure(mic, &cfg);

	if (err) {
		LOG_ERR("dmic_configure: %d", err);
		return err;
	}
	err = dmic_trigger(mic, DMIC_TRIGGER_START);
	if (err) {
		LOG_ERR("dmic_trigger: %d", err);
	}
	return err;
}

int main(void)
{
	LOG_INF("Satellite vocale BLE %d.%d.%d (XIAO nRF54L15 Sense)", FW_VERSION_MAJOR,
		FW_VERSION_MINOR, FW_VERSION_PATCH);

	gpio_pin_configure_dt(&led, GPIO_OUTPUT_INACTIVE);
#ifdef HAVE_BUTTON
	if (gpio_is_ready_dt(&button) && gpio_pin_configure_dt(&button, GPIO_INPUT) == 0) {
		gpio_pin_interrupt_configure_dt(&button, GPIO_INT_EDGE_TO_ACTIVE);
		gpio_init_callback(&button_cb, button_pressed, BIT(button.pin));
		gpio_add_callback(button.port, &button_cb);
	}
#endif

	if (wakeword_init() != 0 || ble_init(on_command) != 0 || mic_start() != 0) {
		led_set(LED_ERROR);
		LOG_ERR("avvio fallito");
		return 0;
	}

	int64_t next_stats = k_uptime_get() + STATS_PERIOD_MS;
	int32_t peak = 0;
	uint64_t sumsq = 0;
	uint32_t nsamp = 0, read_errors = 0;

	for (;;) {
		void *buf;
		size_t size;
		int err = dmic_read(mic, 0, &buf, &size, 1000);

		if (err) {
			if (++read_errors % 10 == 1) {
				LOG_WRN("dmic_read: %d", err);
			}
			continue;
		}

		int16_t *pcm = buf;
		size_t n = size / sizeof(int16_t);

		dc_block(pcm, n);
		for (size_t i = 0; i < n; i++) {
			int32_t a = pcm[i] < 0 ? -pcm[i] : pcm[i];

			peak = MAX(peak, a);
			sumsq += (uint64_t)((int32_t)pcm[i] * pcm[i]);
		}
		nsamp += n;

		if (!streaming) {
			uint8_t score = 0;

			if (atomic_cas(&req_start, 1, 0)) {
				stream_start(WORD_BUTTON, 0);
			} else if (wakeword_process(pcm, n, &score)) {
				LOG_INF("HEY JARVIS (%u/255)", score);
				if (ble_audio_ready()) {
					stream_start(0, score);
				} else {
					LOG_WRN("riconosciuta ma nessun client collegato");
					led_set(LED_ERROR);
					wakeword_reset();
				}
			}
		} else if (atomic_cas(&req_stop, 1, 0)) {
			stream_stop(END_REQUESTED);
		} else if (k_uptime_get() > stream_deadline) {
			stream_stop(END_TIMEOUT);
		} else if (!ble_audio_ready()) {
			stream_stop(END_NO_CLIENT);
		} else {
			stream_push(pcm, n);
		}
		k_mem_slab_free(&mic_slab, buf);

		if (k_uptime_get() >= next_stats) {
			struct wakeword_stats ws;
			uint32_t rms = isqrt64(nsamp ? sumsq / nsamp : 0);

			wakeword_get_stats(&ws, true);
			LOG_INF("audio picco %d rms %u | inferenze %u media %u us max %u us | "
				"prob max %u | conn %d",
				peak, rms, ws.inferences, ws.inferences ? ws.total_us / ws.inferences : 0,
				ws.max_us, ws.max_prob, ble_connections());
			peak = 0;
			sumsq = 0;
			nsamp = 0;
			next_stats = k_uptime_get() + STATS_PERIOD_MS;
		}
	}
	return 0;
}
