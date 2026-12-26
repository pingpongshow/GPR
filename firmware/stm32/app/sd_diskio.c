/* FatFs disk I/O for the microSD on SDMMC1 (polling transfers through an aligned bounce buffer in D2 RAM). */
#include "board.h"
#include "diskio.h"
#include "ff.h"
#include "../nav/gnss.h"

static volatile DSTATUS s_stat = STA_NOINIT;
DMA_BUF static uint8_t s_bounce[512];

static int wait_ready(uint32_t ms)
{
    uint32_t t0 = HAL_GetTick();
    while (HAL_SD_GetCardState(&h_sd) != HAL_SD_CARD_TRANSFER)
        if (HAL_GetTick() - t0 > ms)
            return 0;
    return 1;
}

DSTATUS disk_initialize(BYTE pdrv)
{
    if (pdrv)
        return STA_NOINIT;
    if (PIN_READ(SD_DET)) { /* detect switch open = no card */
        s_stat = STA_NOINIT | STA_NODISK;
        return s_stat;
    }
    HAL_SD_DeInit(&h_sd);
    if (HAL_SD_Init(&h_sd) != HAL_OK) {
        s_stat = STA_NOINIT;
        return s_stat;
    }
    HAL_SD_ConfigWideBusOperation(&h_sd, SDMMC_BUS_WIDE_4B);
    s_stat = 0;
    return s_stat;
}

DSTATUS disk_status(BYTE pdrv)
{
    return pdrv ? STA_NOINIT : s_stat;
}

DRESULT disk_read(BYTE pdrv, BYTE *buff, LBA_t sector, UINT count)
{
    if (pdrv || (s_stat & STA_NOINIT))
        return RES_NOTRDY;
    for (UINT i = 0; i < count; i++) {
        if (HAL_SD_ReadBlocks(&h_sd, s_bounce, (uint32_t)(sector + i), 1, 100) != HAL_OK || !wait_ready(100))
            return RES_ERROR;
        for (int k = 0; k < 512; k++)
            buff[i * 512 + k] = s_bounce[k];
    }
    return RES_OK;
}

DRESULT disk_write(BYTE pdrv, const BYTE *buff, LBA_t sector, UINT count)
{
    if (pdrv || (s_stat & STA_NOINIT))
        return RES_NOTRDY;
    for (UINT i = 0; i < count; i++) {
        for (int k = 0; k < 512; k++)
            s_bounce[k] = buff[i * 512 + k];
        if (HAL_SD_WriteBlocks(&h_sd, s_bounce, (uint32_t)(sector + i), 1, 250) != HAL_OK || !wait_ready(250))
            return RES_ERROR;
    }
    return RES_OK;
}

DRESULT disk_ioctl(BYTE pdrv, BYTE cmd, void *buff)
{
    if (pdrv || (s_stat & STA_NOINIT))
        return RES_NOTRDY;
    HAL_SD_CardInfoTypeDef ci;
    switch (cmd) {
    case CTRL_SYNC:
        return wait_ready(500) ? RES_OK : RES_ERROR;
    case GET_SECTOR_COUNT:
        HAL_SD_GetCardInfo(&h_sd, &ci);
        *(LBA_t *)buff = ci.LogBlockNbr;
        return RES_OK;
    case GET_SECTOR_SIZE:
        *(WORD *)buff = 512;
        return RES_OK;
    case GET_BLOCK_SIZE:
        HAL_SD_GetCardInfo(&h_sd, &ci);
        *(DWORD *)buff = ci.LogBlockSize / 512;
        return RES_OK;
    default:
        return RES_PARERR;
    }
}

/* FAT time stamp from GNSS (UTC) when available */
DWORD get_fattime(void)
{
    const ubx_pvt_t *p = gnss_pvt();
    if (!(p->valid & 0x03) || p->year < 2020)
        return ((DWORD)(2026 - 1980) << 25) | (1u << 21) | (1u << 16);
    return ((DWORD)(p->year - 1980) << 25) | ((DWORD)p->month << 21) | ((DWORD)p->day << 16) |
           ((DWORD)p->hour << 11) | ((DWORD)p->min << 5) | ((DWORD)p->sec >> 1);
}
