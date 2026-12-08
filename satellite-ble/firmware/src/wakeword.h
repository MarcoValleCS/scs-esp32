/* Parola di attivazione "hey jarvis" con microWakeWord (TFLite Micro). */
#pragma once

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

struct wakeword_stats {
	uint32_t inferences;
	uint32_t max_us;      /* inferenza più lenta dall'ultimo azzeramento */
	uint32_t total_us;
	uint8_t max_prob;     /* probabilità massima (0-255) dall'ultimo azzeramento */
};

int wakeword_init(void);

/* Elabora campioni a 16 kHz. Restituisce true quando riconosce la parola;
 * *score riceve la media della finestra (0-255). */
bool wakeword_process(const int16_t *samples, size_t n, uint8_t *score);

/* Svuota lo stato (dopo un riconoscimento o dopo lo streaming). */
void wakeword_reset(void);

void wakeword_get_stats(struct wakeword_stats *out, bool clear);

#ifdef __cplusplus
}
#endif
