#include "sdlog.h"

#include <stdio.h>
#include <string.h>

#include "board.h"
#include "ff.h"
#include "../nav/gnss.h"

#define RING 65536u                  /* 64 KB in AXI SRAM */
#define CHUNK 16384u

static FATFS s_fs;
static FIL s_file;
static bool s_mounted, s_open;
static uint8_t s_ring[RING];
static volatile uint32_t s_head, s_tail;
static uint32_t s_dropped, s_last_sync;
static uint32_t s_free_mb;
static uint8_t s_chunk[CHUNK];

void sdlog_init(void)
{
    s_mounted = f_mount(&s_fs, "", 1) == FR_OK;
    if (s_mounted) {
        f_mkdir("GPR");
        DWORD fre;
        FATFS *fs;
        if (f_getfree("", &fre, &fs) == FR_OK)
            s_free_mb = (uint32_t)((uint64_t)fre * fs->csize / 2048u);
    }
}

bool sdlog_active(void)
{
    return s_open;
}

uint32_t sdlog_free_mb(void)
{
    return s_free_mb;
}

bool sdlog_start(const char *name)
{
    if (!s_mounted)
        sdlog_init();
    if (!s_mounted)
        return false;
    if (s_open)
        sdlog_stop();
    char path[48];
    if (name && name[0]) {
        snprintf(path, sizeof(path), "GPR/%.30s.GPR", name);
    } else {
        const ubx_pvt_t *p = gnss_pvt();
        snprintf(path, sizeof(path), "GPR/R%04u%02u%02u_%02u%02u%02u.GPR", p->year, p->month, p->day, p->hour,
                 p->min, p->sec);
    }
    if (f_open(&s_file, path, FA_CREATE_ALWAYS | FA_WRITE) != FR_OK)
        return false;
    static const uint8_t hdr[16] = {'G', 'P', 'R', '1', 'L', 'O', 'G', 0, 1, 0, 0, 0, 0, 0, 0, 0};
    UINT bw;
    f_write(&s_file, hdr, sizeof(hdr), &bw);
    s_head = s_tail = 0;
    s_open = true;
    return true;
}

void sdlog_stop(void)
{
    if (!s_open)
        return;
    s_open = false;
    /* flush remaining data */
    while (s_head != s_tail) {
        uint32_t n = (s_head - s_tail) & (RING - 1);
        if (n > CHUNK)
            n = CHUNK;
        for (uint32_t i = 0; i < n; i++)
            s_chunk[i] = s_ring[(s_tail + i) & (RING - 1)];
        UINT bw;
        f_write(&s_file, s_chunk, n, &bw);
        s_tail = (s_tail + n) & (RING - 1);
    }
    f_close(&s_file);
}

void sdlog_write(const uint8_t *d, uint32_t len)
{
    if (!s_open)
        return;
    uint32_t used = (s_head - s_tail) & (RING - 1);
    if (len >= RING - 1 - used) {
        s_dropped++;
        return;
    }
    uint32_t h = s_head;
    for (uint32_t i = 0; i < len; i++)
        s_ring[(h + i) & (RING - 1)] = d[i];
    s_head = (h + len) & (RING - 1);
}

void sdlog_poll(void)
{
    if (!s_open)
        return;
    uint32_t used = (s_head - s_tail) & (RING - 1);
    if (used >= CHUNK) {
        for (uint32_t i = 0; i < CHUNK; i++)
            s_chunk[i] = s_ring[(s_tail + i) & (RING - 1)];
        UINT bw;
        if (f_write(&s_file, s_chunk, CHUNK, &bw) != FR_OK || bw != CHUNK) {
            s_open = false;
            f_close(&s_file);
            return;
        }
        s_tail = (s_tail + CHUNK) & (RING - 1);
    }
    if (HAL_GetTick() - s_last_sync > 5000) { /* bound data loss on power failure */
        s_last_sync = HAL_GetTick();
        f_sync(&s_file);
    }
}
