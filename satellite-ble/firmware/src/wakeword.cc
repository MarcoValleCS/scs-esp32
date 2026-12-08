/*
 * Parola di attivazione con microWakeWord.
 *
 * Stessa catena di ESPHome (micro_wake_word): front-end audio di TFLite Micro
 * (finestra 30 ms, passo 10 ms, 40 bande 125-7500 Hz, riduzione rumore, PCAN,
 * scala logaritmica), conversione in int8 e modello "streaming" che riceve
 * 3 finestre (30 ms) per volta e restituisce una probabilità 0-255.
 * Parametri del modello hey_jarvis v2: soglia 0.97, finestra mobile di 5.
 */
#include "wakeword.h"

#include <string.h>

#include <zephyr/kernel.h>
#include <zephyr/logging/log.h>

#include "tensorflow/lite/experimental/microfrontend/lib/frontend.h"
#include "tensorflow/lite/experimental/microfrontend/lib/frontend_util.h"
#include "tensorflow/lite/micro/micro_allocator.h"
#include "tensorflow/lite/micro/micro_interpreter.h"
#include "tensorflow/lite/micro/micro_mutable_op_resolver.h"
#include "tensorflow/lite/micro/micro_resource_variable.h"
#include "tensorflow/lite/schema/schema_generated.h"

LOG_MODULE_REGISTER(wakeword, LOG_LEVEL_INF);

namespace {

/* Modello hey_jarvis.tflite incluso al momento della compilazione */
alignas(16) const uint8_t model_data[] = {
#include "hey_jarvis.inc"
};

constexpr int kFeatures = 40;
constexpr int kStride = 3;           /* finestre per inferenza */
constexpr int kSlidingWindow = 5;    /* hey_jarvis.json */
constexpr int kCutoff = 247;         /* 0.97 * 255 */
constexpr int kIgnoreAfterReset = 50; /* inferenze (1,5 s) prima di poter scattare */
constexpr size_t kArenaSize = 32 * 1024; /* il modello ne chiede 22860 */

alignas(16) uint8_t arena[kArenaSize];

FrontendState fe_state;
const tflite::Model *model;
tflite::MicroInterpreter *interpreter;
tflite::MicroMutableOpResolver<12> resolver;

int8_t features[kStride][kFeatures];
int n_features;
uint8_t probs[kSlidingWindow];
int prob_pos;
int ignore_left;

struct wakeword_stats stats;

void run_inference(uint8_t *window_avg, bool *detected)
{
	TfLiteTensor *input = interpreter->input(0);

	memcpy(input->data.int8, features, sizeof(features));

	uint32_t t0 = k_cycle_get_32();

	if (interpreter->Invoke() != kTfLiteOk) {
		LOG_ERR("Invoke fallito");
		return;
	}
	uint32_t us = k_cyc_to_us_floor32(k_cycle_get_32() - t0);
	uint8_t p = interpreter->output(0)->data.uint8[0];

	stats.inferences++;
	stats.total_us += us;
	stats.max_us = MAX(stats.max_us, us);
	stats.max_prob = MAX(stats.max_prob, p);

	probs[prob_pos] = p;
	prob_pos = (prob_pos + 1) % kSlidingWindow;

	if (ignore_left > 0) {
		ignore_left--;
		return;
	}

	int sum = 0;

	for (int i = 0; i < kSlidingWindow; i++) {
		sum += probs[i];
	}
	int avg = sum / kSlidingWindow;

	if (avg > kCutoff) {
		*window_avg = (uint8_t)avg;
		*detected = true;
	}
}

} // namespace

extern "C" int wakeword_init(void)
{
	FrontendConfig cfg;

	cfg.window.size_ms = 30;
	cfg.window.step_size_ms = 10;
	cfg.filterbank.num_channels = kFeatures;
	cfg.filterbank.lower_band_limit = 125.0f;
	cfg.filterbank.upper_band_limit = 7500.0f;
	cfg.noise_reduction.smoothing_bits = 10;
	cfg.noise_reduction.even_smoothing = 0.025f;
	cfg.noise_reduction.odd_smoothing = 0.06f;
	cfg.noise_reduction.min_signal_remaining = 0.05f;
	cfg.pcan_gain_control.enable_pcan = 1;
	cfg.pcan_gain_control.strength = 0.95f;
	cfg.pcan_gain_control.offset = 80.0f;
	cfg.pcan_gain_control.gain_bits = 21;
	cfg.log_scale.enable_log = 1;
	cfg.log_scale.scale_shift = 6;

	if (!FrontendPopulateState(&cfg, &fe_state, 16000)) {
		LOG_ERR("front-end audio non inizializzato");
		return -ENOMEM;
	}

	model = tflite::GetModel(model_data);
	if (model->version() != TFLITE_SCHEMA_VERSION) {
		LOG_ERR("versione del modello %u non supportata", (unsigned)model->version());
		return -EINVAL;
	}

	resolver.AddCallOnce();
	resolver.AddVarHandle();
	resolver.AddReshape();
	resolver.AddReadVariable();
	resolver.AddStridedSlice();
	resolver.AddConcatenation();
	resolver.AddAssignVariable();
	resolver.AddConv2D();
	resolver.AddDepthwiseConv2D();
	resolver.AddFullyConnected();
	resolver.AddLogistic();
	resolver.AddQuantize();

	static tflite::MicroAllocator *allocator = tflite::MicroAllocator::Create(arena, kArenaSize);
	static tflite::MicroResourceVariables *vars =
		tflite::MicroResourceVariables::Create(allocator, 20);
	static tflite::MicroInterpreter interp(model, resolver, allocator, vars);

	interpreter = &interp;
	if (interpreter->AllocateTensors() != kTfLiteOk) {
		LOG_ERR("AllocateTensors fallito");
		return -ENOMEM;
	}

	TfLiteTensor *in = interpreter->input(0);
	TfLiteTensor *out = interpreter->output(0);

	if (in->type != kTfLiteInt8 || in->dims->size != 3 || in->dims->data[1] != kStride ||
	    in->dims->data[2] != kFeatures || out->type != kTfLiteUInt8) {
		LOG_ERR("forma del modello inattesa");
		return -EINVAL;
	}

	LOG_INF("hey jarvis pronto, arena usata %u byte su %u",
		(unsigned)interpreter->arena_used_bytes(), (unsigned)kArenaSize);
	wakeword_reset();
	return 0;
}

extern "C" void wakeword_reset(void)
{
	FrontendReset(&fe_state);
	interpreter->Reset();
	memset(features, 0, sizeof(features));
	memset(probs, 0, sizeof(probs));
	n_features = 0;
	prob_pos = 0;
	ignore_left = kIgnoreAfterReset;
}

extern "C" bool wakeword_process(const int16_t *samples, size_t n, uint8_t *score)
{
	bool detected = false;

	while (n > 0) {
		size_t used = 0;
		struct FrontendOutput out = FrontendProcessSamples(&fe_state, samples, n, &used);

		samples += used;
		n -= used;
		if (used == 0) {
			break;
		}
		if (out.size == 0) {
			continue;
		}

		for (size_t i = 0; i < out.size && i < (size_t)kFeatures; i++) {
			/* come ESPHome: (valore / 25.6 / 26.0) * 256 - 128 in interi */
			int32_t v = ((int32_t)out.values[i] * 256 + 333) / 666 - 128;

			features[n_features][i] = (int8_t)CLAMP(v, -128, 127);
		}
		if (++n_features == kStride) {
			n_features = 0;
			run_inference(score, &detected);
		}
	}
	return detected;
}

extern "C" void wakeword_get_stats(struct wakeword_stats *s, bool clear)
{
	*s = stats;
	if (clear) {
		memset(&stats, 0, sizeof(stats));
	}
}
