#include "pod.h"

#include <string.h>

#include "board.h"
#include "link.h"

#define EE_ADDR (0x50 << 1)
#define EE_EUI48 0xFA            /* 24AA025E48: factory EUI-48 in 0xFA..0xFF (write protected) */
#define EE_MAGIC 0x31445050u     /* "PPD1" */

typedef struct __attribute__((packed)) {
    uint32_t magic;
    gpr_pod_info_t info;         /* eui48 filled from the protected area */
    uint16_t crc;
} pod_header_t;

static gpr_pod_info_t s_info;
static bool s_present;
static volatile bool s_int;

static uint16_t crc16(const uint8_t *d, uint32_t n)
{
    return gpr_crc16(d, n, 0xFFFF);
}

bool pod_probe(void)
{
    PIN_SET(ACC_PWR_EN);
    HAL_Delay(5);
    s_present = false;
    if (HAL_I2C_IsDeviceReady(&h_i2c_acc, EE_ADDR, 2, 5) != HAL_OK)
        return false;
    pod_header_t h;
    if (HAL_I2C_Mem_Read(&h_i2c_acc, EE_ADDR, 0x00, 1, (uint8_t *)&h, sizeof(h), 20) != HAL_OK)
        return false;
    if (h.magic != EE_MAGIC || crc16((const uint8_t *)&h, sizeof(h) - 2) != h.crc) {
        memset(&s_info, 0, sizeof(s_info));
        strncpy(s_info.name, "unprogrammed", sizeof(s_info.name) - 1);
    } else {
        s_info = h.info;
    }
    HAL_I2C_Mem_Read(&h_i2c_acc, EE_ADDR, EE_EUI48, 1, s_info.eui48, 6, 10);
    s_present = true;
    link_send(GPR_MSG_POD_INFO, &s_info, sizeof(s_info));
    return true;
}

const gpr_pod_info_t *pod_info(void)
{
    return s_present ? &s_info : NULL;
}

bool pod_write(const uint8_t *d, uint16_t len)
{
    /* page writes of 16 bytes, 5 ms write cycle; the protected area (>= 0x80 on 24AA025E48) is refused */
    if (len < 2 || !s_present)
        return false;
    uint8_t off = d[0];
    d++;
    len--;
    if ((uint16_t)off + len > 0x80)
        return false;
    while (len) {
        uint8_t n = (uint8_t)(16 - (off & 15));
        if (n > len)
            n = (uint8_t)len;
        if (HAL_I2C_Mem_Write(&h_i2c_acc, EE_ADDR, off, 1, (uint8_t *)d, n, 20) != HAL_OK)
            return false;
        HAL_Delay(6);
        off = (uint8_t)(off + n);
        d += n;
        len = (uint16_t)(len - n);
    }
    return pod_probe();
}

void pod_on_int(void)
{
    s_int = true;
}

void pod_poll(void)
{
    if (s_int) { /* pod plugged / unplugged */
        s_int = false;
        HAL_Delay(20);
        pod_probe();
    }
}
