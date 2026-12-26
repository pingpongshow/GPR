# GPR-1 radar controller firmware (STM32H723ZGT6, LQFP-144)
#   cmake -B build -G Ninja -DCMAKE_TOOLCHAIN_FILE=cmake/gcc-arm-none-eabi.cmake -DCMAKE_BUILD_TYPE=Release
#   cmake --build build            -> build/gpr_stm32.elf / .bin / .hex
cmake_minimum_required(VERSION 3.22)
set(CMAKE_EXPORT_COMPILE_COMMANDS ON)
project(gpr_stm32 C ASM)
set(CMAKE_C_STANDARD 11)

include(FetchContent)
# Pinned vendor packages (STMicroelectronics / Arm official repositories)
FetchContent_Declare(cmsis_device_h7 GIT_REPOSITORY https://github.com/STMicroelectronics/cmsis_device_h7 GIT_TAG v1.10.7 GIT_SHALLOW TRUE)
FetchContent_Declare(stm32h7_hal GIT_REPOSITORY https://github.com/STMicroelectronics/stm32h7xx_hal_driver GIT_TAG v1.11.6 GIT_SHALLOW TRUE)
FetchContent_Declare(cmsis5 GIT_REPOSITORY https://github.com/ARM-software/CMSIS_5 GIT_TAG 5.9.0 GIT_SHALLOW TRUE)
FetchContent_Declare(fatfs GIT_REPOSITORY https://github.com/STMicroelectronics/stm32_mw_fatfs GIT_TAG r0.15_stm32cube_20260403 GIT_SHALLOW TRUE)
FetchContent_Populate(cmsis_device_h7)
FetchContent_Populate(stm32h7_hal)
FetchContent_Populate(cmsis5)
FetchContent_Populate(fatfs)

# HAL configuration: ST template with all modules; HSE/LSE values set below
configure_file(${stm32h7_hal_SOURCE_DIR}/Inc/stm32h7xx_hal_conf_template.h
               ${CMAKE_BINARY_DIR}/generated/stm32h7xx_hal_conf.h COPYONLY)

set(HAL_MODULES hal hal_cortex hal_rcc hal_rcc_ex hal_pwr hal_pwr_ex hal_gpio hal_dma hal_dma_ex hal_mdma
    hal_flash hal_flash_ex hal_spi hal_spi_ex hal_uart hal_uart_ex hal_i2c hal_i2c_ex hal_adc hal_adc_ex
    hal_tim hal_tim_ex hal_sd hal_sd_ex ll_sdmmc ll_delayblock hal_exti hal_ospi)
set(HAL_SRCS "")
foreach(m ${HAL_MODULES})
  list(APPEND HAL_SRCS ${stm32h7_hal_SOURCE_DIR}/Src/stm32h7xx_${m}.c)
endforeach()

set(APP_SRCS
  Core/Src/main.c Core/Src/board.c Core/Src/stm32h7xx_it.c Core/Src/syscalls.c
  radar/adf4351.c radar/freqplan.c radar/dsp.c radar/frontend.c radar/sweep.c
  nav/ubx.c nav/ekf.c nav/gnss.c nav/navtask.c
  app/timebase.c app/link.c app/cmd.c app/ui.c app/charger.c app/pdsink.c app/gauge.c app/refclk.c
  app/expansion.c app/xmem.c app/pod.c app/sdlog.c app/sd_diskio.c
  ${fatfs_SOURCE_DIR}/source/ff.c ${fatfs_SOURCE_DIR}/source/ffunicode.c
  ${cmsis_device_h7_SOURCE_DIR}/Source/Templates/system_stm32h7xx.c
  ${cmsis_device_h7_SOURCE_DIR}/Source/Templates/gcc/startup_stm32h723xx.s)

add_executable(${PROJECT_NAME}.elf ${APP_SRCS} ${HAL_SRCS})
target_include_directories(${PROJECT_NAME}.elf PRIVATE
  Core/Inc app radar nav ../common ${CMAKE_BINARY_DIR}/generated
  ${stm32h7_hal_SOURCE_DIR}/Inc ${cmsis_device_h7_SOURCE_DIR}/Include ${cmsis5_SOURCE_DIR}/CMSIS/Core/Include
  ${fatfs_SOURCE_DIR}/source)
# HSE_VALUE is a run-time variable (reference mux: 25 MHz XO or external 10/25 MHz), see Core/Inc/board_hse.h
target_compile_definitions(${PROJECT_NAME}.elf PRIVATE STM32H723xx USE_HAL_DRIVER LSE_VALUE=32768
  HSE_STARTUP_TIMEOUT=100)
# -include must be C-only: the startup file is built with -x assembler-with-cpp, and prepending
# board_hse.h (and with it <stdint.h>) to assembly fails on the first typedef, losing the vector
# table and Reset_Handler.
target_compile_options(${PROJECT_NAME}.elf PRIVATE
  $<$<COMPILE_LANGUAGE:C>:-include ${CMAKE_SOURCE_DIR}/Core/Inc/board_hse.h>
  $<$<CONFIG:Release>:-O2> $<$<CONFIG:Debug>:-Og -g3>)
target_link_options(${PROJECT_NAME}.elf PRIVATE -T${CMAKE_SOURCE_DIR}/STM32H723ZGTX_FLASH.ld
  -Wl,-Map=${PROJECT_NAME}.map -u _printf_float)
target_link_libraries(${PROJECT_NAME}.elf PRIVATE m)

add_custom_command(TARGET ${PROJECT_NAME}.elf POST_BUILD
  COMMAND ${CMAKE_OBJCOPY} -O binary ${PROJECT_NAME}.elf ${PROJECT_NAME}.bin
  COMMAND ${CMAKE_OBJCOPY} -O ihex ${PROJECT_NAME}.elf ${PROJECT_NAME}.hex
  COMMAND ${CMAKE_SIZE} ${PROJECT_NAME}.elf)
