#include "xmem.h"

#include <string.h>

#include "board.h"

static OSPI_HandleTypeDef h_ospi;
static uint32_t s_id, s_kb;

static void pins(void)
{
    GPIO_InitTypeDef g = {0};
    g.Mode = GPIO_MODE_AF_PP;
    g.Pull = GPIO_NOPULL;
    g.Speed = GPIO_SPEED_FREQ_VERY_HIGH;
    /* AF9: PF0-PF4 (IO0-3, CLK), PG0/PG1 (IO4/5), PG11 (IO7), PG15 (DQS) */
    g.Alternate = GPIO_AF9_OCTOSPIM_P2;
    g.Pin = GPIO_PIN_0 | GPIO_PIN_1 | GPIO_PIN_2 | GPIO_PIN_3 | GPIO_PIN_4;
    HAL_GPIO_Init(GPIOF, &g);
    g.Pin = GPIO_PIN_0 | GPIO_PIN_1 | GPIO_PIN_11 | GPIO_PIN_15;
    HAL_GPIO_Init(GPIOG, &g);
    /* AF3: PG10 (IO6), PG12 (NCS) - ST open pin data, STM32H72_gpio_v1_0 */
    g.Alternate = GPIO_AF3_OCTOSPIM_P2;
    g.Pin = GPIO_PIN_10 | GPIO_PIN_12;
    HAL_GPIO_Init(GPIOG, &g);
}

static bool init(void)
{
    OSPIM_CfgTypeDef m = {0};
    __HAL_RCC_OCTOSPIM_CLK_ENABLE();
    __HAL_RCC_OSPI1_CLK_ENABLE();
    pins();
    memset(&h_ospi, 0, sizeof(h_ospi));
    h_ospi.Instance = OCTOSPI1;
    h_ospi.Init.FifoThreshold = 4;
    h_ospi.Init.DualQuad = HAL_OSPI_DUALQUAD_DISABLE;
    h_ospi.Init.MemoryType = HAL_OSPI_MEMTYPE_MICRON;
    h_ospi.Init.DeviceSize = 26;                          /* up to 64 MB; refined by the device driver */
    h_ospi.Init.ChipSelectHighTime = 2;
    h_ospi.Init.FreeRunningClock = HAL_OSPI_FREERUNCLK_DISABLE;
    h_ospi.Init.ClockMode = HAL_OSPI_CLOCK_MODE_0;
    h_ospi.Init.WrapSize = HAL_OSPI_WRAP_NOT_SUPPORTED;
    h_ospi.Init.ClockPrescaler = 10;                      /* 250 MHz / 10 = 25 MHz for the probe */
    h_ospi.Init.SampleShifting = HAL_OSPI_SAMPLE_SHIFTING_HALFCYCLE;
    h_ospi.Init.DelayHoldQuarterCycle = HAL_OSPI_DHQC_DISABLE;
    h_ospi.Init.ChipSelectBoundary = 0;
    h_ospi.Init.DelayBlockBypass = HAL_OSPI_DELAY_BLOCK_BYPASSED;
    if (HAL_OSPI_Init(&h_ospi) != HAL_OK)
        return false;
    m.ClkPort = 2;
    m.DQSPort = 2;
    m.NCSPort = 2;
    m.IOLowPort = HAL_OSPIM_IOPORT_2_LOW;
    m.IOHighPort = HAL_OSPIM_IOPORT_2_HIGH;
    return HAL_OSPIM_Config(&h_ospi, &m, HAL_OSPI_TIMEOUT_DEFAULT_VALUE) == HAL_OK;
}

bool xmem_probe(void)
{
    OSPI_RegularCmdTypeDef c = {0};
    uint8_t id[3] = {0};
    s_id = s_kb = 0;
    if (!init())
        return false;
    c.OperationType = HAL_OSPI_OPTYPE_COMMON_CFG;
    c.FlashId = HAL_OSPI_FLASH_ID_1;
    c.Instruction = 0x9F;                                 /* READ JEDEC ID */
    c.InstructionMode = HAL_OSPI_INSTRUCTION_1_LINE;
    c.InstructionSize = HAL_OSPI_INSTRUCTION_8_BITS;
    c.AddressMode = HAL_OSPI_ADDRESS_NONE;
    c.AlternateBytesMode = HAL_OSPI_ALTERNATE_BYTES_NONE;
    c.DataMode = HAL_OSPI_DATA_1_LINE;
    c.NbData = 3;
    c.DummyCycles = 0;
    c.DQSMode = HAL_OSPI_DQS_DISABLE;
    c.SIOOMode = HAL_OSPI_SIOO_INST_EVERY_CMD;
    if (HAL_OSPI_Command(&h_ospi, &c, 10) != HAL_OK || HAL_OSPI_Receive(&h_ospi, id, 10) != HAL_OK)
        return false;
    s_id = (uint32_t)id[0] << 16 | (uint32_t)id[1] << 8 | id[2];
    if (s_id == 0 || s_id == 0xFFFFFFu) {
        s_id = 0;
        HAL_OSPI_DeInit(&h_ospi);
        return false;
    }
    if (id[2] >= 10 && id[2] <= 32)
        s_kb = 1u << (id[2] - 10);
    return true;
}

uint32_t xmem_jedec_id(void) { return s_id; }
uint32_t xmem_size_kb(void) { return s_kb; }
