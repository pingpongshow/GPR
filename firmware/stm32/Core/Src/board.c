/* board.c - clocks, MPU, GPIO and peripheral initialisation for the GPR-1 main board. */
#include "board.h"

#include <string.h>

uint32_t board_hse_hz = 25000000u;
SPI_HandleTypeDef h_spi_rf, h_spi_esp, h_spi_imu, h_spi_exp;
UART_HandleTypeDef h_uart_esp, h_uart_gnss, h_uart_exp;
IWDG_HandleTypeDef h_iwdg;
I2C_HandleTypeDef h_i2c_sys, h_i2c_acc, h_i2c_exp;
ADC_HandleTypeDef h_adc1, h_adc2;
DMA_HandleTypeDef h_dma_adc, h_dma_gnss_rx, h_dma_esp_rx, h_dma_esp_spi_tx;
TIM_HandleTypeDef h_tim_adc, h_tim_settle, h_tim_time, h_tim_enc, h_tim_buzz;
TIM_HandleTypeDef h_tim_sync_out, h_tim_sync_in, h_tim_clkmon;
SD_HandleTypeDef h_sd;

void board_error(const char *where)
{
    (void)where;
    __disable_irq();
    /* red LED on, TX forced off */
    HAL_GPIO_WritePin(TX_EN_N_PORT, TX_EN_N_PIN, GPIO_PIN_SET);
    HAL_GPIO_WritePin(LED_R_PORT, LED_R_PIN, GPIO_PIN_RESET);
    for (;;) {
    }
}

#define CHECK_HAL(x, w)                                                                                             \
    do {                                                                                                          \
        if ((x) != HAL_OK)                                                                                        \
            board_error(w);                                                                                       \
    } while (0)

/* ---------------------------------------------------------------- clocks */
#define PLL_IN_HZ 5000000u   /* PLL1/PLL2 input after DIVM, independent of the reference frequency */

/* PLL1 (SYSCLK) and PLL2 (ADC kernel) from HSE = board_hse_hz. Both DIVM divide to 5 MHz so every derived
 * clock is identical for a 10 MHz or 25 MHz reference. */
static bool pll_setup(void)
{
    RCC_OscInitTypeDef o = {0};
    RCC_ClkInitTypeDef c = {0};
    RCC_PeriphCLKInitTypeDef p = {0};
    uint32_t m = board_hse_hz / PLL_IN_HZ;
    if (m < 1 || m > 63 || m * PLL_IN_HZ != board_hse_hz)
        return false;

    o.OscillatorType = RCC_OSCILLATORTYPE_HSE;
    o.HSEState = RCC_HSE_BYPASS;                            /* CMOS from the reference mux (H723: no HSEEXT) */
    o.PLL.PLLState = RCC_PLL_ON;
    o.PLL.PLLSource = RCC_PLLSOURCE_HSE;
    o.PLL.PLLM = m;                                          /* 5 MHz PFD */
    o.PLL.PLLN = 100;                                        /* VCO 500 MHz */
    o.PLL.PLLP = 1;                                          /* SYSCLK 500 MHz */
    o.PLL.PLLQ = 4;                                          /* 125 MHz: SPI/SDMMC kernel */
    o.PLL.PLLR = 2;
    o.PLL.PLLRGE = RCC_PLL1VCIRANGE_2;
    o.PLL.PLLVCOSEL = RCC_PLL1VCOWIDE;
    o.PLL.PLLFRACN = 0;
    if (HAL_RCC_OscConfig(&o) != HAL_OK)
        return false;

    c.ClockType = RCC_CLOCKTYPE_HCLK | RCC_CLOCKTYPE_SYSCLK | RCC_CLOCKTYPE_PCLK1 | RCC_CLOCKTYPE_PCLK2 |
                  RCC_CLOCKTYPE_D3PCLK1 | RCC_CLOCKTYPE_D1PCLK1;
    c.SYSCLKSource = RCC_SYSCLKSOURCE_PLLCLK;
    c.SYSCLKDivider = RCC_SYSCLK_DIV1;
    c.AHBCLKDivider = RCC_HCLK_DIV2;                         /* 250 MHz */
    c.APB3CLKDivider = RCC_APB3_DIV2;
    c.APB1CLKDivider = RCC_APB1_DIV2;                        /* 125 MHz, timers 250 MHz */
    c.APB2CLKDivider = RCC_APB2_DIV2;
    c.APB4CLKDivider = RCC_APB4_DIV2;
    if (HAL_RCC_ClockConfig(&c, FLASH_LATENCY_3) != HAL_OK)
        return false;

    /* PLL2: 5 MHz * 72 = 360 MHz VCO, P = 10 -> 36 MHz ADC kernel clock */
    p.PeriphClockSelection = RCC_PERIPHCLK_ADC | RCC_PERIPHCLK_SDMMC | RCC_PERIPHCLK_SPI123 | RCC_PERIPHCLK_SPI45 |
                             RCC_PERIPHCLK_USART16 | RCC_PERIPHCLK_USART234578 | RCC_PERIPHCLK_I2C123 |
                             RCC_PERIPHCLK_I2C4 | RCC_PERIPHCLK_OSPI | RCC_PERIPHCLK_RTC;
    p.PLL2.PLL2M = m;
    p.PLL2.PLL2N = 72;
    p.PLL2.PLL2P = 10;
    p.PLL2.PLL2Q = 4;
    p.PLL2.PLL2R = 4;
    p.PLL2.PLL2RGE = RCC_PLL2VCIRANGE_2;
    p.PLL2.PLL2VCOSEL = RCC_PLL2VCOMEDIUM;
    p.PLL2.PLL2FRACN = 0;
    p.AdcClockSelection = RCC_ADCCLKSOURCE_PLL2;
    p.SdmmcClockSelection = RCC_SDMMCCLKSOURCE_PLL;          /* PLL1Q 125 MHz */
    p.Spi123ClockSelection = RCC_SPI123CLKSOURCE_PLL;        /* PLL1Q */
    p.Spi45ClockSelection = RCC_SPI45CLKSOURCE_D2PCLK2;      /* 125 MHz: SPI4 (ESP32), SPI5 (expansion) */
    p.Usart16ClockSelection = RCC_USART16CLKSOURCE_D2PCLK2;  /* USART1 (ESP32), USART6 (expansion) */
    p.Usart234578ClockSelection = RCC_USART234578CLKSOURCE_D2PCLK1;
    p.I2c123ClockSelection = RCC_I2C123CLKSOURCE_D2PCLK1;
    p.I2c4ClockSelection = RCC_I2C4CLKSOURCE_D3PCLK1;        /* 125 MHz */
    p.OspiClockSelection = RCC_OSPICLKSOURCE_D1HCLK;         /* 250 MHz, OCTOSPI prescaler sets the bus clock */
    p.RTCClockSelection = RCC_RTCCLKSOURCE_LSE;
    return HAL_RCCEx_PeriphCLKConfig(&p) == HAL_OK;
}

void board_clock_init(void)
{
    RCC_OscInitTypeDef o = {0};
    HAL_PWREx_ConfigSupply(PWR_LDO_SUPPLY);                 /* H723: LDO supply */
    __HAL_PWR_VOLTAGESCALING_CONFIG(PWR_REGULATOR_VOLTAGE_SCALE0);
    while (!__HAL_PWR_GET_FLAG(PWR_FLAG_VOSRDY)) {
    }
    HAL_PWR_EnableBkUpAccess();
    __HAL_RCC_LSEDRIVE_CONFIG(RCC_LSEDRIVE_MEDIUMLOW);
    o.OscillatorType = RCC_OSCILLATORTYPE_LSE | RCC_OSCILLATORTYPE_HSI48 | RCC_OSCILLATORTYPE_HSI;
    o.LSEState = RCC_LSE_ON;
    o.HSI48State = RCC_HSI48_ON;
    o.HSIState = RCC_HSI_DIV1;                               /* kept on: fallback during reference switches */
    o.HSICalibrationValue = RCC_HSICALIBRATION_DEFAULT;
    o.PLL.PLLState = RCC_PLL_NONE;
    CHECK_HAL(HAL_RCC_OscConfig(&o), "osc");
    board_hse_hz = 25000000u;                                /* CLK_SEL low at reset: onboard XO */
    if (!pll_setup())
        board_error("pll");
    __HAL_RCC_RTC_ENABLE();
    HAL_RCC_EnableCSS();                                     /* HSE loss -> NMI -> HAL falls back to HSI */
}

bool board_clock_reconfigure(uint32_t hse_hz, bool external)
{
    RCC_ClkInitTypeDef c = {0};
    /* Not __disable_irq(): HAL_RCC_OscConfig times the HSE out against HAL_GetTick(), so with
     * interrupts off a dead or out-of-spec reference hangs here forever - inside the very code
     * meant to recover from losing the reference. BASEPRI 1 masks every peripheral IRQ (all are
     * 1..8) while leaving SysTick (priority 0) running, so the timeouts still expire. */
    uint32_t basepri = __get_BASEPRI();
    __set_BASEPRI(1u << (8u - __NVIC_PRIO_BITS));
    __DSB();
    __ISB();
    /* 1. run from HSI (64 MHz) while the reference mux and the PLLs change */
    c.ClockType = RCC_CLOCKTYPE_SYSCLK;
    c.SYSCLKSource = RCC_SYSCLKSOURCE_HSI;
    HAL_RCC_ClockConfig(&c, FLASH_LATENCY_3);
    __HAL_RCC_PLL_DISABLE();
    __HAL_RCC_PLL2_DISABLE();
    while (__HAL_RCC_GET_FLAG(RCC_FLAG_PLLRDY) || __HAL_RCC_GET_FLAG(RCC_FLAG_PLL2RDY)) {
    }
    __HAL_RCC_HSE_CONFIG(RCC_HSE_OFF);
    /* 2. select the source (the external frequency was measured by refclk.c beforehand) */
    HAL_GPIO_WritePin(CLK_SEL_PORT, CLK_SEL_PIN, external ? GPIO_PIN_SET : GPIO_PIN_RESET);
    board_hse_hz = hse_hz;
    bool ok = pll_setup();
    if (!ok) {                                               /* 3. no lock: back to the onboard XO */
        HAL_GPIO_WritePin(CLK_SEL_PORT, CLK_SEL_PIN, GPIO_PIN_RESET);
        board_hse_hz = 25000000u;
        __HAL_RCC_PLL_DISABLE();
        __HAL_RCC_PLL2_DISABLE();
        if (!pll_setup())
            board_error("pll-restore");
    }
    SystemCoreClockUpdate();
    HAL_InitTick(0);   /* see board_init: SysTick must stay above every peripheral IRQ */
    HAL_RCC_EnableCSS();
    __set_BASEPRI(basepri);
    return ok;
}

/* ---------------------------------------------------------------- MPU / caches */
void board_mpu_init(void)
{
    MPU_Region_InitTypeDef r = {0};
    HAL_MPU_Disable();
    /* D2 SRAM (DMA buffers): normal memory, non-cacheable, shareable */
    r.Enable = MPU_REGION_ENABLE;
    r.Number = MPU_REGION_NUMBER0;
    r.BaseAddress = 0x30000000;
    r.Size = MPU_REGION_SIZE_32KB;
    r.AccessPermission = MPU_REGION_FULL_ACCESS;
    r.IsBufferable = MPU_ACCESS_NOT_BUFFERABLE;
    r.IsCacheable = MPU_ACCESS_NOT_CACHEABLE;
    r.IsShareable = MPU_ACCESS_SHAREABLE;
    r.TypeExtField = MPU_TEX_LEVEL1;
    r.SubRegionDisable = 0;
    r.DisableExec = MPU_INSTRUCTION_ACCESS_DISABLE;
    HAL_MPU_ConfigRegion(&r);
    HAL_MPU_Enable(MPU_PRIVILEGED_DEFAULT);
    SCB_EnableICache();
    SCB_EnableDCache();
}

uint32_t board_uid_hash(void)
{
    const uint32_t *uid = (const uint32_t *)UID_BASE;
    uint32_t h = 2166136261u;
    for (int i = 0; i < 3; i++) {
        h ^= uid[i];
        h *= 16777619u;
    }
    return h;
}

/* ---------------------------------------------------------------- GPIO */
static void gpio_out(GPIO_TypeDef *port, uint16_t pin, GPIO_PinState init, uint32_t mode)
{
    GPIO_InitTypeDef g = {0};
    HAL_GPIO_WritePin(port, pin, init);
    g.Pin = pin;
    g.Mode = mode;
    g.Pull = GPIO_NOPULL;
    g.Speed = GPIO_SPEED_FREQ_MEDIUM;
    HAL_GPIO_Init(port, &g);
}

static void gpio_in(GPIO_TypeDef *port, uint16_t pin, uint32_t pull, uint32_t mode)
{
    GPIO_InitTypeDef g = {0};
    g.Pin = pin;
    g.Mode = mode;
    g.Pull = pull;
    HAL_GPIO_Init(port, &g);
}

static void gpio_af(GPIO_TypeDef *port, uint32_t pins, uint32_t af, uint32_t mode, uint32_t pull, uint32_t speed)
{
    GPIO_InitTypeDef g = {0};
    g.Pin = pins;
    g.Mode = mode;
    g.Pull = pull;
    g.Speed = speed;
    g.Alternate = af;
    HAL_GPIO_Init(port, &g);
}

static void board_gpio_init(void)
{
    __HAL_RCC_GPIOA_CLK_ENABLE();
    __HAL_RCC_GPIOB_CLK_ENABLE();
    __HAL_RCC_GPIOC_CLK_ENABLE();
    __HAL_RCC_GPIOD_CLK_ENABLE();
    __HAL_RCC_GPIOE_CLK_ENABLE();
    __HAL_RCC_GPIOF_CLK_ENABLE();
    __HAL_RCC_GPIOG_CLK_ENABLE();
    __HAL_RCC_GPIOH_CLK_ENABLE();

    /* power latch first: keep the regulators on */
    gpio_out(PWR_HOLD_PORT, PWR_HOLD_PIN, GPIO_PIN_SET, GPIO_MODE_OUTPUT_PP);
    /* safe RF state: TX gate disabled, amps off, all RF supplies off */
    gpio_out(TX_EN_N_PORT, TX_EN_N_PIN, GPIO_PIN_SET, GPIO_MODE_OUTPUT_PP);
    gpio_out(TXAMP_PD_PORT, TXAMP_PD_PIN, GPIO_PIN_SET, GPIO_MODE_OUTPUT_PP);
    gpio_out(LNA_PD_PORT, LNA_PD_PIN, GPIO_PIN_SET, GPIO_MODE_OUTPUT_PP);
    gpio_out(RF_EN_PORT, RF_EN_PIN, GPIO_PIN_RESET, GPIO_MODE_OUTPUT_PP);
    gpio_out(PLLT_EN_PORT, PLLT_EN_PIN, GPIO_PIN_RESET, GPIO_MODE_OUTPUT_PP);
    gpio_out(PLLL_EN_PORT, PLLL_EN_PIN, GPIO_PIN_RESET, GPIO_MODE_OUTPUT_PP);
    gpio_out(MIX_EN_PORT, MIX_EN_PIN, GPIO_PIN_RESET, GPIO_MODE_OUTPUT_PP);
    /* RF bus chip selects idle low (ADF4351/PE4312 latch on LE rising edge) */
    gpio_out(PLLT_LE_PORT, PLLT_LE_PIN, GPIO_PIN_RESET, GPIO_MODE_OUTPUT_PP);
    gpio_out(PLLL_LE_PORT, PLLL_LE_PIN, GPIO_PIN_RESET, GPIO_MODE_OUTPUT_PP);
    gpio_out(DSAT_LE_PORT, DSAT_LE_PIN, GPIO_PIN_RESET, GPIO_MODE_OUTPUT_PP);
    gpio_out(DSAR_LE_PORT, DSAR_LE_PIN, GPIO_PIN_RESET, GPIO_MODE_OUTPUT_PP);
    /* RF switches: default TX_A, RX_A, antenna path */
    gpio_out(TXSW_V1_PORT, TXSW_V1_PIN, GPIO_PIN_RESET, GPIO_MODE_OUTPUT_PP);
    gpio_out(TXSW_V2_PORT, TXSW_V2_PIN, GPIO_PIN_SET, GPIO_MODE_OUTPUT_PP);
    gpio_out(RXSW_V1_PORT, RXSW_V1_PIN, GPIO_PIN_RESET, GPIO_MODE_OUTPUT_PP);
    gpio_out(RXSW_V2_PORT, RXSW_V2_PIN, GPIO_PIN_SET, GPIO_MODE_OUTPUT_PP);
    gpio_out(CALSW_V1_PORT, CALSW_V1_PIN, GPIO_PIN_RESET, GPIO_MODE_OUTPUT_PP);
    gpio_out(CALSW_V2_PORT, CALSW_V2_PIN, GPIO_PIN_SET, GPIO_MODE_OUTPUT_PP);
    gpio_in(PLLT_LD_PORT, PLLT_LD_PIN, GPIO_PULLDOWN, GPIO_MODE_INPUT);
    gpio_in(PLLL_LD_PORT, PLLL_LD_PIN, GPIO_PULLDOWN, GPIO_MODE_INPUT);
    /* ESP32 */
    gpio_out(ESP_CS_PORT, ESP_CS_PIN, GPIO_PIN_SET, GPIO_MODE_OUTPUT_PP);
    gpio_out(ESP_EN_PORT, ESP_EN_PIN, GPIO_PIN_SET, GPIO_MODE_OUTPUT_OD);
    gpio_in(ESP_HS_PORT, ESP_HS_PIN, GPIO_PULLDOWN, GPIO_MODE_IT_RISING);
    /* GNSS */
    gpio_out(GNSS_RST_N_PORT, GNSS_RST_N_PIN, GPIO_PIN_SET, GPIO_MODE_OUTPUT_OD);
    gpio_in(GNSS_RTK_PORT, GNSS_RTK_PIN, GPIO_NOPULL, GPIO_MODE_INPUT);
    /* sensors / accessory */
    gpio_out(IMU_CS_PORT, IMU_CS_PIN, GPIO_PIN_SET, GPIO_MODE_OUTPUT_PP);
    gpio_in(IMU_INT_PORT, IMU_INT_PIN, GPIO_NOPULL, GPIO_MODE_IT_RISING);
    gpio_in(MAG_DRDY_PORT, MAG_DRDY_PIN, GPIO_NOPULL, GPIO_MODE_IT_RISING);
    gpio_out(ACC_PWR_EN_PORT, ACC_PWR_EN_PIN, GPIO_PIN_RESET, GPIO_MODE_OUTPUT_PP);
    gpio_in(ACC_INT_PORT, ACC_INT_PIN, GPIO_NOPULL, GPIO_MODE_IT_FALLING);
    gpio_out(ENC_PWR_EN_PORT, ENC_PWR_EN_PIN, GPIO_PIN_RESET, GPIO_MODE_OUTPUT_PP);
    gpio_in(SD_DET_PORT, SD_DET_PIN, GPIO_NOPULL, GPIO_MODE_INPUT);
    /* UI */
    gpio_out(LED_R_PORT, LED_R_PIN, GPIO_PIN_SET, GPIO_MODE_OUTPUT_PP);
    gpio_out(LED_G_PORT, LED_G_PIN, GPIO_PIN_SET, GPIO_MODE_OUTPUT_PP);
    gpio_out(LED_B_PORT, LED_B_PIN, GPIO_PIN_SET, GPIO_MODE_OUTPUT_PP);
    gpio_in(TRIG_N_PORT, TRIG_N_PIN, GPIO_NOPULL, GPIO_MODE_IT_RISING_FALLING);
    gpio_in(MARK_N_PORT, MARK_N_PIN, GPIO_NOPULL, GPIO_MODE_IT_FALLING);
    gpio_in(PWR_BTN_PORT, PWR_BTN_PIN, GPIO_NOPULL, GPIO_MODE_INPUT);
    gpio_in(CHG_INT_N_PORT, CHG_INT_N_PIN, GPIO_NOPULL, GPIO_MODE_IT_FALLING);
    gpio_in(PD_INT_N_PORT, PD_INT_N_PIN, GPIO_NOPULL, GPIO_MODE_IT_FALLING);
    /* expansion / reference clock control (safe states: accessory power off, onboard XO, CLK_OUT off) */
    gpio_out(EXP_PWR_EN_PORT, EXP_PWR_EN_PIN, GPIO_PIN_RESET, GPIO_MODE_OUTPUT_PP);
    gpio_out(EXP_CS0_PORT, EXP_CS0_PIN, GPIO_PIN_SET, GPIO_MODE_OUTPUT_PP);
    gpio_out(EXP_CS1_PORT, EXP_CS1_PIN, GPIO_PIN_SET, GPIO_MODE_OUTPUT_PP);
    gpio_out(CLK_SEL_PORT, CLK_SEL_PIN, GPIO_PIN_RESET, GPIO_MODE_OUTPUT_PP);
    gpio_out(CLK_OUT_EN_N_PORT, CLK_OUT_EN_N_PIN, GPIO_PIN_SET, GPIO_MODE_OUTPUT_PP);
    /* user GPIO on the expansion connector: inputs with pull-downs until configured by the app */
    gpio_in(EXP_IO0_PORT, EXP_IO0_PIN | EXP_IO1_PIN | EXP_IO2_PIN, GPIO_PULLDOWN, GPIO_MODE_INPUT);
    gpio_in(EXP_IO3_PORT, EXP_IO3_PIN | EXP_IO4_PIN | EXP_IO5_PIN, GPIO_PULLDOWN, GPIO_MODE_INPUT);

    /* EXTI priorities: trigger (deadman) highest among EXTIs */
    HAL_NVIC_SetPriority(EXTI3_IRQn, 1, 0);        /* TRIG_N */
    HAL_NVIC_EnableIRQ(EXTI3_IRQn);
    HAL_NVIC_SetPriority(EXTI4_IRQn, 6, 0);        /* MARK_N */
    HAL_NVIC_EnableIRQ(EXTI4_IRQn);
    HAL_NVIC_SetPriority(EXTI9_5_IRQn, 5, 0);      /* IMU INT1 (PB8), MAG DRDY (PB9), ACC_INT (PD7) */
    HAL_NVIC_EnableIRQ(EXTI9_5_IRQn);
    HAL_NVIC_SetPriority(EXTI15_10_IRQn, 6, 0);    /* ESP_HS (PE15), CHG_INT (PD12), PD_INT (PD13) */
    HAL_NVIC_EnableIRQ(EXTI15_10_IRQn);
}

/* ---------------------------------------------------------------- SPI */
static void spi_init(SPI_HandleTypeDef *h, SPI_TypeDef *inst, uint32_t presc, uint32_t cpol, uint32_t cpha,
                     uint32_t direction)
{
    memset(h, 0, sizeof(*h));
    h->Instance = inst;
    h->Init.Mode = SPI_MODE_MASTER;
    h->Init.Direction = direction;
    h->Init.DataSize = SPI_DATASIZE_8BIT;
    h->Init.CLKPolarity = cpol;
    h->Init.CLKPhase = cpha;
    h->Init.NSS = SPI_NSS_SOFT;
    h->Init.BaudRatePrescaler = presc;
    h->Init.FirstBit = SPI_FIRSTBIT_MSB;
    h->Init.TIMode = SPI_TIMODE_DISABLE;
    h->Init.CRCCalculation = SPI_CRCCALCULATION_DISABLE;
    h->Init.NSSPMode = SPI_NSS_PULSE_DISABLE;
    h->Init.MasterKeepIOState = SPI_MASTER_KEEP_IO_STATE_ENABLE; /* no floating lines between transfers */
    CHECK_HAL(HAL_SPI_Init(h), "spi");
}

static void board_spi_init(void)
{
    __HAL_RCC_SPI1_CLK_ENABLE();
    __HAL_RCC_SPI2_CLK_ENABLE();
    __HAL_RCC_SPI4_CLK_ENABLE();
    /* SPI1 RF bus: SCK/MOSI only, mode 0, 125 MHz / 16 = 7.8 MHz (PE4312 max 10 MHz) */
    gpio_af(GPIOA, RF_SCK_PIN | RF_MOSI_PIN, GPIO_AF5_SPI1, GPIO_MODE_AF_PP, GPIO_PULLDOWN, GPIO_SPEED_FREQ_HIGH);
    spi_init(&h_spi_rf, SPI1, SPI_BAUDRATEPRESCALER_16, SPI_POLARITY_LOW, SPI_PHASE_1EDGE, SPI_DIRECTION_2LINES_TXONLY);
    /* SPI2 IMU: mode 3, 7.8 MHz */
    gpio_af(GPIOB, GPIO_PIN_13 | GPIO_PIN_14 | GPIO_PIN_15, GPIO_AF5_SPI2, GPIO_MODE_AF_PP, GPIO_NOPULL,
            GPIO_SPEED_FREQ_HIGH);
    spi_init(&h_spi_imu, SPI2, SPI_BAUDRATEPRESCALER_16, SPI_POLARITY_HIGH, SPI_PHASE_2EDGE, SPI_DIRECTION_2LINES);
    /* SPI4 ESP32 link: mode 0, 125 MHz / 8 = 15.6 MHz */
    gpio_af(GPIOE, GPIO_PIN_12 | GPIO_PIN_13 | GPIO_PIN_14, GPIO_AF5_SPI4, GPIO_MODE_AF_PP, GPIO_NOPULL,
            GPIO_SPEED_FREQ_VERY_HIGH);
    spi_init(&h_spi_esp, SPI4, SPI_BAUDRATEPRESCALER_8, SPI_POLARITY_LOW, SPI_PHASE_1EDGE, SPI_DIRECTION_2LINES);
}

/* ---------------------------------------------------------------- UART */
static void uart_init(UART_HandleTypeDef *h, USART_TypeDef *inst, uint32_t baud)
{
    memset(h, 0, sizeof(*h));
    h->Instance = inst;
    h->Init.BaudRate = baud;
    h->Init.WordLength = UART_WORDLENGTH_8B;
    h->Init.StopBits = UART_STOPBITS_1;
    h->Init.Parity = UART_PARITY_NONE;
    h->Init.Mode = UART_MODE_TX_RX;
    h->Init.HwFlowCtl = UART_HWCONTROL_NONE;
    h->Init.OverSampling = UART_OVERSAMPLING_16;
    h->Init.OneBitSampling = UART_ONE_BIT_SAMPLE_ENABLE;
    h->Init.ClockPrescaler = UART_PRESCALER_DIV1;
    CHECK_HAL(HAL_UART_Init(h), "uart");
    HAL_UARTEx_SetRxFifoThreshold(h, UART_RXFIFO_THRESHOLD_1_8);
    HAL_UARTEx_EnableFifoMode(h);
}

static void dma_init(DMA_HandleTypeDef *h, DMA_Stream_TypeDef *s, uint32_t req, uint32_t dir, uint32_t palign,
                     uint32_t malign, uint32_t mode, uint32_t prio)
{
    memset(h, 0, sizeof(*h));
    h->Instance = s;
    h->Init.Request = req;
    h->Init.Direction = dir;
    h->Init.PeriphInc = DMA_PINC_DISABLE;
    h->Init.MemInc = DMA_MINC_ENABLE;
    h->Init.PeriphDataAlignment = palign;
    h->Init.MemDataAlignment = malign;
    h->Init.Mode = mode;
    h->Init.Priority = prio;
    h->Init.FIFOMode = DMA_FIFOMODE_DISABLE;
    CHECK_HAL(HAL_DMA_Init(h), "dma");
}

static void board_uart_init(void)
{
    __HAL_RCC_USART1_CLK_ENABLE();
    __HAL_RCC_USART2_CLK_ENABLE();
    __HAL_RCC_DMA1_CLK_ENABLE();
    __HAL_RCC_DMA2_CLK_ENABLE();
    gpio_af(GPIOA, GPIO_PIN_9 | GPIO_PIN_10, GPIO_AF7_USART1, GPIO_MODE_AF_PP, GPIO_PULLUP, GPIO_SPEED_FREQ_HIGH);
    uart_init(&h_uart_esp, USART1, 921600);
    gpio_af(GPIOA, GPIO_PIN_2 | GPIO_PIN_3, GPIO_AF7_USART2, GPIO_MODE_AF_PP, GPIO_PULLUP, GPIO_SPEED_FREQ_MEDIUM);
    uart_init(&h_uart_gnss, USART2, 38400); /* ZED-F9P factory default; raised to 460800 by gnss_init() */

    dma_init(&h_dma_gnss_rx, DMA1_Stream1, DMA_REQUEST_USART2_RX, DMA_PERIPH_TO_MEMORY, DMA_PDATAALIGN_BYTE,
             DMA_MDATAALIGN_BYTE, DMA_CIRCULAR, DMA_PRIORITY_MEDIUM);
    __HAL_LINKDMA(&h_uart_gnss, hdmarx, h_dma_gnss_rx);
    dma_init(&h_dma_esp_rx, DMA1_Stream2, DMA_REQUEST_USART1_RX, DMA_PERIPH_TO_MEMORY, DMA_PDATAALIGN_BYTE,
             DMA_MDATAALIGN_BYTE, DMA_CIRCULAR, DMA_PRIORITY_MEDIUM);
    __HAL_LINKDMA(&h_uart_esp, hdmarx, h_dma_esp_rx);
    dma_init(&h_dma_esp_spi_tx, DMA1_Stream3, DMA_REQUEST_SPI4_TX, DMA_MEMORY_TO_PERIPH, DMA_PDATAALIGN_BYTE,
             DMA_MDATAALIGN_BYTE, DMA_NORMAL, DMA_PRIORITY_LOW);
    __HAL_LINKDMA(&h_spi_esp, hdmatx, h_dma_esp_spi_tx);
    HAL_NVIC_SetPriority(DMA1_Stream1_IRQn, 7, 0);
    HAL_NVIC_EnableIRQ(DMA1_Stream1_IRQn);
    HAL_NVIC_SetPriority(DMA1_Stream2_IRQn, 7, 0);
    HAL_NVIC_EnableIRQ(DMA1_Stream2_IRQn);
    HAL_NVIC_SetPriority(DMA1_Stream3_IRQn, 6, 0);
    HAL_NVIC_EnableIRQ(DMA1_Stream3_IRQn);
    HAL_NVIC_SetPriority(SPI4_IRQn, 6, 0);
    HAL_NVIC_EnableIRQ(SPI4_IRQn);
    HAL_NVIC_SetPriority(USART1_IRQn, 7, 0);
    HAL_NVIC_EnableIRQ(USART1_IRQn);
    HAL_NVIC_SetPriority(USART2_IRQn, 7, 0);
    HAL_NVIC_EnableIRQ(USART2_IRQn);
}

/* ---------------------------------------------------------------- I2C */
static void i2c_init(I2C_HandleTypeDef *h, I2C_TypeDef *inst, uint32_t timing)
{
    memset(h, 0, sizeof(*h));
    h->Instance = inst;
    h->Init.Timing = timing;
    h->Init.AddressingMode = I2C_ADDRESSINGMODE_7BIT;
    h->Init.DualAddressMode = I2C_DUALADDRESS_DISABLE;
    h->Init.GeneralCallMode = I2C_GENERALCALL_DISABLE;
    h->Init.NoStretchMode = I2C_NOSTRETCH_DISABLE;
    CHECK_HAL(HAL_I2C_Init(h), "i2c");
    HAL_I2CEx_ConfigAnalogFilter(h, I2C_ANALOGFILTER_ENABLE);
}

static void board_i2c_init(void)
{
    __HAL_RCC_I2C1_CLK_ENABLE();
    __HAL_RCC_I2C2_CLK_ENABLE();
    gpio_af(GPIOB, GPIO_PIN_6 | GPIO_PIN_7, GPIO_AF4_I2C1, GPIO_MODE_AF_OD, GPIO_NOPULL, GPIO_SPEED_FREQ_LOW);
    gpio_af(GPIOB, GPIO_PIN_10 | GPIO_PIN_11, GPIO_AF4_I2C2, GPIO_MODE_AF_OD, GPIO_NOPULL, GPIO_SPEED_FREQ_LOW);
    /* I2C kernel 125 MHz, PRESC=3 (32 ns): 386 kHz on the system bus, ~80 kHz on the external pod cable */
    i2c_init(&h_i2c_sys, I2C1, 0x30321631u);
    i2c_init(&h_i2c_acc, I2C2, 0x3032C3C7u);
}

/* ---------------------------------------------------------------- ADC (dual regular simultaneous) */
static void board_adc_init(void)
{
    ADC_MultiModeTypeDef mm = {0};
    ADC_ChannelConfTypeDef ch = {0};
    __HAL_RCC_ADC12_CLK_ENABLE();
    /* analog pins: PC4/PC5 (ADC1 ch4 diff), PB0/PB1 (ADC2 ch5 diff), PC0 (VBAT_SENSE) */
    GPIO_InitTypeDef g = {0};
    g.Mode = GPIO_MODE_ANALOG;
    g.Pull = GPIO_NOPULL;
    g.Pin = GPIO_PIN_4 | GPIO_PIN_5 | GPIO_PIN_0;
    HAL_GPIO_Init(GPIOC, &g);
    g.Pin = GPIO_PIN_0 | GPIO_PIN_1;
    HAL_GPIO_Init(GPIOB, &g);

    ADC_HandleTypeDef *hs[2] = {&h_adc1, &h_adc2};
    ADC_TypeDef *inst[2] = {ADC1, ADC2};
    for (int i = 0; i < 2; i++) {
        ADC_HandleTypeDef *h = hs[i];
        memset(h, 0, sizeof(*h));
        h->Instance = inst[i];
        h->Init.ClockPrescaler = ADC_CLOCK_ASYNC_DIV1;       /* 36 MHz */
        h->Init.Resolution = ADC_RESOLUTION_16B;
        h->Init.ScanConvMode = ADC_SCAN_DISABLE;
        h->Init.EOCSelection = ADC_EOC_SINGLE_CONV;
        h->Init.LowPowerAutoWait = DISABLE;
        h->Init.ContinuousConvMode = DISABLE;
        h->Init.NbrOfConversion = 1;
        h->Init.DiscontinuousConvMode = DISABLE;
        h->Init.ExternalTrigConv = i == 0 ? ADC_EXTERNALTRIG_T6_TRGO : ADC_SOFTWARE_START;
        h->Init.ExternalTrigConvEdge = i == 0 ? ADC_EXTERNALTRIGCONVEDGE_RISING : ADC_EXTERNALTRIGCONVEDGE_NONE;
        h->Init.ConversionDataManagement = i == 0 ? ADC_CONVERSIONDATA_DMA_ONESHOT : ADC_CONVERSIONDATA_DR;
        h->Init.Overrun = ADC_OVR_DATA_OVERWRITTEN;
        h->Init.LeftBitShift = ADC_LEFTBITSHIFT_NONE;
        h->Init.OversamplingMode = DISABLE;
        CHECK_HAL(HAL_ADC_Init(h), "adc");
        ch.Channel = i == 0 ? ADC_CHANNEL_4 : ADC_CHANNEL_5;
        ch.Rank = ADC_REGULAR_RANK_1;
        ch.SamplingTime = ADC_SAMPLETIME_2CYCLES_5;          /* 47R + 1nF source, 16-bit: 11 cycles = 3.3 MS/s max */
        ch.SingleDiff = ADC_DIFFERENTIAL_ENDED;
        ch.OffsetNumber = ADC_OFFSET_NONE;
        ch.Offset = 0;
        CHECK_HAL(HAL_ADC_ConfigChannel(h, &ch), "adcch");
    }
    mm.Mode = ADC_DUALMODE_REGSIMULT;
    mm.DualModeData = ADC_DUALMODEDATAFORMAT_32_10_BITS;    /* CDR = ADC2 << 16 | ADC1 */
    mm.TwoSamplingDelay = ADC_TWOSAMPLINGDELAY_1CYCLE;
    CHECK_HAL(HAL_ADCEx_MultiModeConfigChannel(&h_adc1, &mm), "adcmm");
    CHECK_HAL(HAL_ADCEx_Calibration_Start(&h_adc1, ADC_CALIB_OFFSET_LINEARITY, ADC_DIFFERENTIAL_ENDED), "cal1");
    CHECK_HAL(HAL_ADCEx_Calibration_Start(&h_adc2, ADC_CALIB_OFFSET_LINEARITY, ADC_DIFFERENTIAL_ENDED), "cal2");

    dma_init(&h_dma_adc, DMA2_Stream0, DMA_REQUEST_ADC1, DMA_PERIPH_TO_MEMORY, DMA_PDATAALIGN_WORD,
             DMA_MDATAALIGN_WORD, DMA_NORMAL, DMA_PRIORITY_VERY_HIGH);
    __HAL_LINKDMA(&h_adc1, DMA_Handle, h_dma_adc);
    HAL_NVIC_SetPriority(DMA2_Stream0_IRQn, 2, 0);
    HAL_NVIC_EnableIRQ(DMA2_Stream0_IRQn);
}

/* ---------------------------------------------------------------- timers */
static void board_tim_init(void)
{
    TIM_MasterConfigTypeDef ms = {0};
    __HAL_RCC_TIM6_CLK_ENABLE();
    __HAL_RCC_TIM7_CLK_ENABLE();
    __HAL_RCC_TIM2_CLK_ENABLE();
    __HAL_RCC_TIM3_CLK_ENABLE();
    __HAL_RCC_TIM1_CLK_ENABLE();

    /* TIM6: 2.000 MHz ADC trigger (250 MHz / 125) */
    h_tim_adc.Instance = TIM6;
    h_tim_adc.Init.Prescaler = 0;
    h_tim_adc.Init.Period = TIMCLK_HZ / ADC_FS_HZ - 1;
    h_tim_adc.Init.CounterMode = TIM_COUNTERMODE_UP;
    h_tim_adc.Init.AutoReloadPreload = TIM_AUTORELOAD_PRELOAD_ENABLE;
    CHECK_HAL(HAL_TIM_Base_Init(&h_tim_adc), "tim6");
    ms.MasterOutputTrigger = TIM_TRGO_UPDATE;
    ms.MasterSlaveMode = TIM_MASTERSLAVEMODE_DISABLE;
    HAL_TIMEx_MasterConfigSynchronization(&h_tim_adc, &ms);

    /* TIM7: 1 MHz tick one-shot PLL settle timer */
    h_tim_settle.Instance = TIM7;
    h_tim_settle.Init.Prescaler = TIMCLK_HZ / 1000000u - 1;
    h_tim_settle.Init.Period = 100;
    h_tim_settle.Init.CounterMode = TIM_COUNTERMODE_UP;
    CHECK_HAL(HAL_TIM_Base_Init(&h_tim_settle), "tim7");
    HAL_TIM_OnePulse_Init(&h_tim_settle, TIM_OPMODE_SINGLE);
    HAL_NVIC_SetPriority(TIM7_IRQn, 2, 0);
    HAL_NVIC_EnableIRQ(TIM7_IRQn);

    /* TIM2: 32-bit 250 MHz time base; CH1 = PPS capture (PA0), CH2 = EXTINT pulse output (PA1) */
    gpio_af(GPIOA, GPIO_PIN_0 | GPIO_PIN_1, GPIO_AF1_TIM2, GPIO_MODE_AF_PP, GPIO_NOPULL, GPIO_SPEED_FREQ_HIGH);
    h_tim_time.Instance = TIM2;
    h_tim_time.Init.Prescaler = 0;
    h_tim_time.Init.Period = 0xFFFFFFFFu;
    h_tim_time.Init.CounterMode = TIM_COUNTERMODE_UP;
    CHECK_HAL(HAL_TIM_IC_Init(&h_tim_time), "tim2");
    TIM_IC_InitTypeDef ic = {TIM_ICPOLARITY_RISING, TIM_ICSELECTION_DIRECTTI, TIM_ICPSC_DIV1, 0};
    HAL_TIM_IC_ConfigChannel(&h_tim_time, &ic, TIM_CHANNEL_1);
    TIM_OC_InitTypeDef oc = {0};
    oc.OCMode = TIM_OCMODE_FORCED_INACTIVE;
    oc.OCPolarity = TIM_OCPOLARITY_HIGH;
    HAL_TIM_OC_ConfigChannel(&h_tim_time, &oc, TIM_CHANNEL_2);
    HAL_NVIC_SetPriority(TIM2_IRQn, 3, 0);
    HAL_NVIC_EnableIRQ(TIM2_IRQn);

    /* TIM3: quadrature encoder (PC6/PC7) */
    gpio_af(GPIOC, GPIO_PIN_6 | GPIO_PIN_7, GPIO_AF2_TIM3, GPIO_MODE_AF_PP, GPIO_NOPULL, GPIO_SPEED_FREQ_LOW);
    TIM_Encoder_InitTypeDef e = {0};
    h_tim_enc.Instance = TIM3;
    h_tim_enc.Init.Prescaler = 0;
    h_tim_enc.Init.Period = 0xFFFF;
    h_tim_enc.Init.CounterMode = TIM_COUNTERMODE_UP;
    e.EncoderMode = TIM_ENCODERMODE_TI12;
    e.IC1Polarity = TIM_ICPOLARITY_RISING;
    e.IC1Selection = TIM_ICSELECTION_DIRECTTI;
    e.IC1Filter = 6;
    e.IC2Polarity = TIM_ICPOLARITY_RISING;
    e.IC2Selection = TIM_ICSELECTION_DIRECTTI;
    e.IC2Filter = 6;
    CHECK_HAL(HAL_TIM_Encoder_Init(&h_tim_enc, &e), "tim3");

    /* TIM1 CH1: buzzer PWM 4 kHz (1 MHz tick) */
    gpio_af(GPIOA, GPIO_PIN_8, GPIO_AF1_TIM1, GPIO_MODE_AF_PP, GPIO_NOPULL, GPIO_SPEED_FREQ_LOW);
    h_tim_buzz.Instance = TIM1;
    h_tim_buzz.Init.Prescaler = TIMCLK_HZ / 1000000u - 1;
    h_tim_buzz.Init.Period = 249;
    h_tim_buzz.Init.CounterMode = TIM_COUNTERMODE_UP;
    CHECK_HAL(HAL_TIM_PWM_Init(&h_tim_buzz), "tim1");
    TIM_OC_InitTypeDef pwm = {0};
    pwm.OCMode = TIM_OCMODE_PWM1;
    pwm.Pulse = 0;
    pwm.OCPolarity = TIM_OCPOLARITY_HIGH;
    HAL_TIM_PWM_ConfigChannel(&h_tim_buzz, &pwm, TIM_CHANNEL_1);
}

/* ---------------------------------------------------------------- SDMMC1 */
static void board_sd_pins(void)
{
    __HAL_RCC_SDMMC1_CLK_ENABLE();
    gpio_af(GPIOC, GPIO_PIN_8 | GPIO_PIN_9 | GPIO_PIN_10 | GPIO_PIN_11 | GPIO_PIN_12, GPIO_AF12_SDMMC1,
            GPIO_MODE_AF_PP, GPIO_NOPULL, GPIO_SPEED_FREQ_VERY_HIGH);
    gpio_af(GPIOD, GPIO_PIN_2, GPIO_AF12_SDMMC1, GPIO_MODE_AF_PP, GPIO_NOPULL, GPIO_SPEED_FREQ_VERY_HIGH);
    h_sd.Instance = SDMMC1;
    h_sd.Init.ClockEdge = SDMMC_CLOCK_EDGE_RISING;
    h_sd.Init.ClockPowerSave = SDMMC_CLOCK_POWER_SAVE_DISABLE;
    h_sd.Init.BusWide = SDMMC_BUS_WIDE_4B;
    h_sd.Init.HardwareFlowControl = SDMMC_HARDWARE_FLOW_CONTROL_ENABLE;
    h_sd.Init.ClockDiv = 3; /* 125 MHz / (2*3) = 20.8 MHz */
    HAL_NVIC_SetPriority(SDMMC1_IRQn, 8, 0);
    HAL_NVIC_EnableIRQ(SDMMC1_IRQn);
}

/* ---------------------------------------------------------------- expansion bus, sync timers, clock monitor */
static void board_exp_init(void)
{
    __HAL_RCC_SPI5_CLK_ENABLE();
    __HAL_RCC_I2C4_CLK_ENABLE();
    __HAL_RCC_USART6_CLK_ENABLE();
    __HAL_RCC_TIM23_CLK_ENABLE();
    __HAL_RCC_TIM24_CLK_ENABLE();
    __HAL_RCC_TIM8_CLK_ENABLE();
    /* SPI5: 125 MHz / 16 = 7.8 MHz, mode 0 (reconfigurable by the accessory driver) */
    gpio_af(GPIOF, GPIO_PIN_7 | GPIO_PIN_8 | GPIO_PIN_9, GPIO_AF5_SPI5, GPIO_MODE_AF_PP, GPIO_PULLDOWN,
            GPIO_SPEED_FREQ_MEDIUM);
    spi_init(&h_spi_exp, SPI5, SPI_BAUDRATEPRESCALER_16, SPI_POLARITY_LOW, SPI_PHASE_1EDGE, SPI_DIRECTION_2LINES);
    /* I2C4: ~80 kHz for cabled accessories (same timing as the pod bus) */
    gpio_af(GPIOF, GPIO_PIN_14 | GPIO_PIN_15, GPIO_AF4_I2C4, GPIO_MODE_AF_OD, GPIO_NOPULL, GPIO_SPEED_FREQ_LOW);
    i2c_init(&h_i2c_exp, I2C4, 0x3032C3C7u);
    /* USART6: 115200 8N1 default */
    gpio_af(GPIOG, GPIO_PIN_14 | GPIO_PIN_9, GPIO_AF7_USART6, GPIO_MODE_AF_PP, GPIO_PULLUP, GPIO_SPEED_FREQ_LOW);
    uart_init(&h_uart_exp, USART6, 115200);

    /* TIM23 CH2 (PG13): SYNC_OUT one-pulse, 1 MHz tick, 10 us high starting 1 us after the software start */
    gpio_af(GPIOG, SYNC_OUT_PIN, GPIO_AF13_TIM23, GPIO_MODE_AF_PP, GPIO_NOPULL, GPIO_SPEED_FREQ_HIGH);
    h_tim_sync_out.Instance = TIM23;
    h_tim_sync_out.Init.Prescaler = TIMCLK_HZ / 1000000u - 1;
    h_tim_sync_out.Init.Period = 11;
    h_tim_sync_out.Init.CounterMode = TIM_COUNTERMODE_UP;
    CHECK_HAL(HAL_TIM_OnePulse_Init(&h_tim_sync_out, TIM_OPMODE_SINGLE), "tim23");
    TIM_OC_InitTypeDef oc = {0};
    oc.OCMode = TIM_OCMODE_PWM2;
    oc.Pulse = 1;
    oc.OCPolarity = TIM_OCPOLARITY_HIGH;
    HAL_TIM_PWM_ConfigChannel(&h_tim_sync_out, &oc, TIM_CHANNEL_2);
    HAL_TIM_PWM_Start(&h_tim_sync_out, TIM_CHANNEL_2);       /* armed; CEN is set per sweep */
    __HAL_TIM_DISABLE(&h_tim_sync_out);

    /* TIM24 CH1 (PF11): SYNC_IN capture, 32-bit free-running at 250 MHz (4 ns timestamps) */
    gpio_af(GPIOF, SYNC_IN_PIN, GPIO_AF14_TIM24, GPIO_MODE_AF_PP, GPIO_NOPULL, GPIO_SPEED_FREQ_LOW);
    h_tim_sync_in.Instance = TIM24;
    h_tim_sync_in.Init.Prescaler = 0;
    h_tim_sync_in.Init.Period = 0xFFFFFFFFu;
    h_tim_sync_in.Init.CounterMode = TIM_COUNTERMODE_UP;
    CHECK_HAL(HAL_TIM_IC_Init(&h_tim_sync_in), "tim24");
    TIM_IC_InitTypeDef ic = {TIM_ICPOLARITY_RISING, TIM_ICSELECTION_DIRECTTI, TIM_ICPSC_DIV1, 4};
    HAL_TIM_IC_ConfigChannel(&h_tim_sync_in, &ic, TIM_CHANNEL_1);
    HAL_NVIC_SetPriority(TIM24_IRQn, 1, 0);                  /* same urgency as the SCAN trigger */
    HAL_NVIC_EnableIRQ(TIM24_IRQn);

    /* TIM8: external clock mode 2 on ETR (PG8) = squared CLK_IN / 8, counted over a software gate */
    gpio_af(GPIOG, CLK_EXT_MON_PIN, GPIO_AF3_TIM8, GPIO_MODE_AF_PP, GPIO_NOPULL, GPIO_SPEED_FREQ_HIGH);
    h_tim_clkmon.Instance = TIM8;
    h_tim_clkmon.Init.Prescaler = 0;
    h_tim_clkmon.Init.Period = 0xFFFF;
    h_tim_clkmon.Init.CounterMode = TIM_COUNTERMODE_UP;
    CHECK_HAL(HAL_TIM_Base_Init(&h_tim_clkmon), "tim8");
    TIM_ClockConfigTypeDef ck = {0};
    ck.ClockSource = TIM_CLOCKSOURCE_ETRMODE2;
    ck.ClockPolarity = TIM_CLOCKPOLARITY_NONINVERTED;
    ck.ClockPrescaler = TIM_CLOCKPRESCALER_DIV8;             /* 25 MHz -> 3.125 MHz, below fTIM/4 */
    ck.ClockFilter = 0;
    HAL_TIM_ConfigClockSource(&h_tim_clkmon, &ck);
}

void board_init(void)
{
    board_mpu_init();
    HAL_Init();
    /* ST's template leaves TICK_INT_PRIORITY at 15, the lowest. Every peripheral IRQ here is 1..8,
     * so SysTick could not preempt any of them and HAL_GetTick() never advanced inside an ISR -
     * turning every HAL timeout reached from an ISR into an unbounded spin. Priority 0 makes them
     * bounded again, and lets BASEPRI mask peripherals without also freezing the tick. */
    HAL_InitTick(0);
    board_clock_init();
    board_gpio_init();
    board_spi_init();
    board_uart_init();
    board_i2c_init();
    board_adc_init();
    board_tim_init();
    board_sd_pins();
    board_exp_init();
    HAL_TIM_Base_Start_IT(&h_tim_time); /* update IRQ extends the 32-bit counter */
    HAL_TIM_IC_Start_IT(&h_tim_time, TIM_CHANNEL_1);
    HAL_TIM_Encoder_Start(&h_tim_enc, TIM_CHANNEL_ALL);
}

/* ---------------------------------------------------------------- independent watchdog
 * There was no watchdog anywhere in the tree, which made every remaining spin terminal. ~4 s at
 * the nominal 32 kHz LSI: far longer than the slowest super-loop pass (an SD flush), short enough
 * that a wedged instrument recovers before the operator has walked far.
 *
 * This is only useful once PWR_EN has hold-up capacitance: without it a reset releases PWR_HOLD
 * and the bucks shut down, so the watchdog would switch the unit off rather than reboot it. */
void board_watchdog_init(void)
{
    __HAL_DBGMCU_FREEZE_IWDG1();          /* do not bite while halted on a breakpoint */
    h_iwdg.Instance = IWDG1;
    h_iwdg.Init.Prescaler = IWDG_PRESCALER_64;   /* 32 kHz / 64 = 500 Hz */
    h_iwdg.Init.Reload = 2000u;                  /* 2000 / 500 Hz = 4 s */
    h_iwdg.Init.Window = IWDG_WINDOW_DISABLE;
    if (HAL_IWDG_Init(&h_iwdg) != HAL_OK)
        board_error("iwdg");
}

void board_watchdog_kick(void)
{
    HAL_IWDG_Refresh(&h_iwdg);
}

