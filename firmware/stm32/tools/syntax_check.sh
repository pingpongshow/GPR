#!/usr/bin/env bash
# Cross syntax/type check of the STM32 firmware with clang (no arm-none-eabi toolchain needed).
# Fetches the pinned ST/Arm packages into $DEPS (default: ./.deps) and uses a tiny libc stub.
set -u
cd "$(dirname "$0")/.."
DEPS=${DEPS:-.deps}
mkdir -p "$DEPS"
clone() { [ -d "$DEPS/$1" ] || git clone -q --depth 1 -b "$3" "$2" "$DEPS/$1"; }
clone cmsis_device_h7 https://github.com/STMicroelectronics/cmsis_device_h7 v1.10.7
clone stm32h7xx_hal_driver https://github.com/STMicroelectronics/stm32h7xx_hal_driver v1.11.6
clone CMSIS_5 https://github.com/ARM-software/CMSIS_5 5.9.0
clone stm32_mw_fatfs https://github.com/STMicroelectronics/stm32_mw_fatfs r0.15_stm32cube_20260403
GEN="$DEPS/gen"; STUB="$DEPS/libcstub"; mkdir -p "$GEN" "$STUB/sys"
cp "$DEPS/stm32h7xx_hal_driver/Inc/stm32h7xx_hal_conf_template.h" "$GEN/stm32h7xx_hal_conf.h"
cat > "$STUB/string.h" <<'H'
#pragma once
#include <stddef.h>
void *memset(void*,int,size_t); void *memcpy(void*,const void*,size_t); void *memmove(void*,const void*,size_t);
int memcmp(const void*,const void*,size_t); size_t strlen(const char*); char *strncpy(char*,const char*,size_t);
int strcmp(const char*,const char*); char *strchr(const char*,int); char *strcpy(char*,const char*);
H
cat > "$STUB/stdio.h" <<'H'
#pragma once
#include <stddef.h>
#include <stdarg.h>
int snprintf(char*,size_t,const char*,...); int vsnprintf(char*,size_t,const char*,va_list);
H
cat > "$STUB/math.h" <<'H'
#pragma once
float sqrtf(float); float atan2f(float,float); float cosf(float); float sinf(float); float fabsf(float); long lrintf(float);
float asinf(float); float fmaxf(float,float); float fminf(float,float); double floor(double); double cos(double);
double sin(double); double sqrt(double); double log(double); long long llround(double); double fabs(double);
H
printf '#pragma once\n#include <stddef.h>\nvoid *malloc(size_t); void free(void*); int abs(int);\n' > "$STUB/stdlib.h"
printf '#pragma once\nextern int errno;\n#define ENOMEM 12\n#define EINVAL 22\n' > "$STUB/errno.h"
printf '#pragma once\nstruct stat { unsigned st_mode; };\n#define S_IFCHR 0020000\n' > "$STUB/sys/stat.h"
FLAGS=(--target=thumbv7em-none-eabihf -mcpu=cortex-m7 -mfloat-abi=hard -mfpu=fpv5-d16 -ffreestanding -fsyntax-only
  -std=c11 -Wall -Wextra -Wno-unused-parameter -Wno-unknown-attributes -DSTM32H723xx -DUSE_HAL_DRIVER -include Core/Inc/board_hse.h -DLSE_VALUE=32768
  -isystem "$STUB" -ICore/Inc -Iapp -Iradar -Inav -I../common -I"$GEN" -I"$DEPS/stm32h7xx_hal_driver/Inc"
  -I"$DEPS/cmsis_device_h7/Include" -I"$DEPS/CMSIS_5/CMSIS/Core/Include" -I"$DEPS/stm32_mw_fatfs/source")
rc=0
for f in Core/Src/*.c radar/*.c nav/*.c app/*.c; do
  out=$(clang "${FLAGS[@]}" "$f" 2>&1) || rc=1
  [ -n "$out" ] && echo "$out"
done
echo "syntax check: $([ $rc = 0 ] && echo PASS || echo FAIL)"
exit $rc
