/* Codifica IMA ADPCM a 4 bit (16 kHz -> 64 kbit/s). */
#pragma once

#include <stddef.h>
#include <stdint.h>

struct adpcm_state {
	int16_t predictor;
	uint8_t index;
};

static inline void adpcm_reset(struct adpcm_state *s)
{
	s->predictor = 0;
	s->index = 0;
}

/* Codifica n campioni (n pari) in n/2 byte, prima il nibble basso. */
void adpcm_encode(struct adpcm_state *s, const int16_t *in, size_t n, uint8_t *out);
