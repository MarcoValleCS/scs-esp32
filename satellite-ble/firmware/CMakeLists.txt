# Satellite vocale BLE per Home Assistant - Seeed XIAO nRF54L15 Sense
cmake_minimum_required(VERSION 3.20.0)

# TFLite Micro non fa parte dell'nRF Connect SDK: è il modulo opzionale di
# Zephyr (zephyrproject-rtos/tflite-micro). Percorso da -DTFLM_DIR=... oppure
# variabile d'ambiente TFLM_DIR (vedi README).
if(NOT DEFINED TFLM_DIR)
  if(DEFINED ENV{TFLM_DIR})
    set(TFLM_DIR $ENV{TFLM_DIR})
  else()
    message(FATAL_ERROR "Manca TFLM_DIR: cartella di zephyrproject-rtos/tflite-micro")
  endif()
endif()
list(APPEND ZEPHYR_EXTRA_MODULES ${TFLM_DIR})

find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})
project(satellite_ble)

target_sources(app PRIVATE
  src/main.c
  src/ble.c
  src/adpcm.c
  src/wakeword.cc
)

# Front-end audio di microWakeWord (TFLite Micro "microfrontend"): il modulo
# Zephyr non lo compila, lo aggiungiamo noi.
set(MFE ${TFLM_DIR}/tensorflow/lite/experimental/microfrontend/lib)
target_sources(app PRIVATE
  ${MFE}/fft.cc
  ${MFE}/fft_util.cc
  ${MFE}/kiss_fft_int16.cc
  ${MFE}/filterbank.c
  ${MFE}/filterbank_util.c
  ${MFE}/frontend.c
  ${MFE}/frontend_util.c
  ${MFE}/log_lut.c
  ${MFE}/log_scale.c
  ${MFE}/log_scale_util.c
  ${MFE}/noise_reduction.c
  ${MFE}/noise_reduction_util.c
  ${MFE}/pcan_gain_control.c
  ${MFE}/pcan_gain_control_util.c
  ${MFE}/window.c
  ${MFE}/window_util.c
)
target_include_directories(app PRIVATE ${TFLM_DIR} ${TFLM_DIR}/third_party_static/kissfft)

# Modello hey_jarvis.tflite (microWakeWord v2, Apache-2.0) incluso come array
set(gen_dir ${ZEPHYR_BINARY_DIR}/include/generated)
generate_inc_file_for_target(app model/hey_jarvis.tflite ${gen_dir}/hey_jarvis.inc)
