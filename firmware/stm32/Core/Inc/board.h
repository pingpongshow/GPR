/* board.h - GPR-1 main board rev A pin map (mirrors hardware/GPR-main schematic sheet "MCU", STM32H723ZGT6
 * LQFP-144). Keep in sync with tools/schgen/sheets/mcu.py (the generator's PINS table). */
#ifndef BOARD_H
#define BOARD_H

#include <stdbool.h>

#include "stm32h7xx_hal.h"

#define BOARD_REV 'A'
#define FW_VERSION_MAJOR 0
#define FW_VERSION_MINOR 10

/* ---------------------------------------------------------------- clocks
 * HSE (bypass) = reference mux output: onboard 25 MHz XO, or an external 10/25 MHz reference (CLK_SEL).
 * PLL1 is always fed 5 MHz (M = HSE / 5 MHz) -> 500 MHz SYSCLK, 250 MHz HCLK, 125 MHz APBx, 250 MHz timers.
 * TIM6 at 250 MHz / 125 = 2.000 MHz ADC trigger: coherent with the 200 kHz IF whatever the reference.
 * HSE_VALUE is the runtime variable board_hse_hz (see board_hse.h, force-included by the build). */
#define SYSCLK_HZ 500000000u
#define TIMCLK_HZ 250000000u
#define ADC_FS_HZ 2000000u

/* ---------------------------------------------------------------- RF control (SPI1 bus + GPIO) */
#define RF_SCK_PORT GPIOA
#define RF_SCK_PIN GPIO_PIN_5      /* SPI1_SCK  AF5, 330R series on board */
#define RF_MOSI_PORT GPIOA
#define RF_MOSI_PIN GPIO_PIN_7     /* SPI1_MOSI AF5 */
#define PLLT_LE_PORT GPIOA
#define PLLT_LE_PIN GPIO_PIN_4
#define PLLL_LE_PORT GPIOA
#define PLLL_LE_PIN GPIO_PIN_6
#define DSAT_LE_PORT GPIOB
#define DSAT_LE_PIN GPIO_PIN_2
#define DSAR_LE_PORT GPIOE
#define DSAR_LE_PIN GPIO_PIN_7
#define PLLT_LD_PORT GPIOE
#define PLLT_LD_PIN GPIO_PIN_8
#define PLLL_LD_PORT GPIOE
#define PLLL_LD_PIN GPIO_PIN_9
#define PLLT_EN_PORT GPIOD
#define PLLT_EN_PIN GPIO_PIN_8
#define PLLL_EN_PORT GPIOD
#define PLLL_EN_PIN GPIO_PIN_9
#define RF_EN_PORT GPIOD
#define RF_EN_PIN GPIO_PIN_10
#define MIX_EN_PORT GPIOD
#define MIX_EN_PIN GPIO_PIN_11
#define TXAMP_PD_PORT GPIOD
#define TXAMP_PD_PIN GPIO_PIN_14   /* high = TX amp off (10k pull-up) */
#define LNA_PD_PORT GPIOD
#define LNA_PD_PIN GPIO_PIN_15     /* high = LNA off */
#define TX_EN_N_PORT GPIOE
#define TX_EN_N_PIN GPIO_PIN_6     /* low = allow TX (AND trigger held, hardware NOR) */
#define TXSW_V1_PORT GPIOE
#define TXSW_V1_PIN GPIO_PIN_0
#define TXSW_V2_PORT GPIOE
#define TXSW_V2_PIN GPIO_PIN_1
#define RXSW_V1_PORT GPIOE
#define RXSW_V1_PIN GPIO_PIN_2
#define RXSW_V2_PORT GPIOE
#define RXSW_V2_PIN GPIO_PIN_3
#define CALSW_V1_PORT GPIOE
#define CALSW_V1_PIN GPIO_PIN_4
#define CALSW_V2_PORT GPIOE
#define CALSW_V2_PIN GPIO_PIN_5

/* ---------------------------------------------------------------- ADC (dual simultaneous, differential) */
/* ADC1 ch4: PC4 (+) / PC5 (-)  = REF IF ;  ADC2 ch5: PB1 (+) / PB0 (-) = MEAS IF ; PC0 = VBAT_SENSE (ADC1 inp10) */

/* ---------------------------------------------------------------- ESP32 link */
#define ESP_SPI SPI4               /* PE12 SCK, PE13 MISO, PE14 MOSI (AF5), PE11 CS (GPIO) */
#define ESP_CS_PORT GPIOE
#define ESP_CS_PIN GPIO_PIN_11
#define ESP_HS_PORT GPIOE
#define ESP_HS_PIN GPIO_PIN_15     /* ESP ready (EXTI15) */
#define ESP_EN_PORT GPIOD
#define ESP_EN_PIN GPIO_PIN_0      /* open-drain, low = hold ESP32 in reset */
#define ESP_UART USART1            /* PA9 TX / PA10 RX (AF7) - also STM32 ROM bootloader port */

/* ---------------------------------------------------------------- GNSS */
#define GNSS_UART USART2           /* PA2 TX / PA3 RX (AF7) */
#define GNSS_RST_N_PORT GPIOD
#define GNSS_RST_N_PIN GPIO_PIN_5
#define GNSS_RTK_PORT GPIOD
#define GNSS_RTK_PIN GPIO_PIN_6
/* PA0 TIM2_CH1 = PPS capture, PA1 TIM2_CH2 = EXTINT pulse (AF1) */

/* ---------------------------------------------------------------- sensors */
#define IMU_SPI SPI2               /* PB13 SCK, PB14 MISO, PB15 MOSI (AF5) */
#define IMU_CS_PORT GPIOB
#define IMU_CS_PIN GPIO_PIN_12
#define IMU_INT_PORT GPIOB
#define IMU_INT_PIN GPIO_PIN_8
#define MAG_DRDY_PORT GPIOB
#define MAG_DRDY_PIN GPIO_PIN_9
#define SYS_I2C I2C1               /* PB6 SCL / PB7 SDA (AF4): LIS2MDL 0x1E, BQ25792 0x6B, STUSB4500 0x28,
                                      BQ34Z100 0x55 */
#define ACC_I2C I2C2               /* PB10 SCL / PB11 SDA (AF4): antenna pod EEPROM 0x50 */
#define ACC_PWR_EN_PORT GPIOE
#define ACC_PWR_EN_PIN GPIO_PIN_10
#define ACC_INT_PORT GPIOD
#define ACC_INT_PIN GPIO_PIN_7

/* ---------------------------------------------------------------- wheel encoder */
#define ENC_TIM TIM3               /* PC6 CH1 / PC7 CH2 (AF2) */
#define ENC_PWR_EN_PORT GPIOC
#define ENC_PWR_EN_PIN GPIO_PIN_1

/* ---------------------------------------------------------------- storage */
#define SD_DET_PORT GPIOD
#define SD_DET_PIN GPIO_PIN_1      /* low = card present */

/* ---------------------------------------------------------------- UI / power */
#define LED_R_PORT GPIOA
#define LED_R_PIN GPIO_PIN_15      /* active low */
#define LED_G_PORT GPIOB
#define LED_G_PIN GPIO_PIN_4
#define LED_B_PORT GPIOB
#define LED_B_PIN GPIO_PIN_5
#define BUZZER_TIM TIM1            /* PA8 TIM1_CH1 (AF1) */
#define TRIG_N_PORT GPIOD
#define TRIG_N_PIN GPIO_PIN_3      /* SCAN trigger, low = held */
#define MARK_N_PORT GPIOD
#define MARK_N_PIN GPIO_PIN_4
#define PWR_BTN_PORT GPIOC
#define PWR_BTN_PIN GPIO_PIN_13    /* high = power button pressed (divider from VBAT | VSYS) */
#define PWR_HOLD_PORT GPIOH
#define PWR_HOLD_PIN GPIO_PIN_1    /* high = keep regulators on */
#define CHG_INT_N_PORT GPIOD
#define CHG_INT_N_PIN GPIO_PIN_12
#define PD_INT_N_PORT GPIOD
#define PD_INT_N_PIN GPIO_PIN_13     /* STUSB4500 ALERT (open drain, 10k pull-up) */

/* ---------------------------------------------------------------- expansion connector (J1101)
 * SPI5 PF7 SCK / PF8 MISO / PF9 MOSI (AF5), CS0 PF6, CS1 PF10 (GPIO); I2C4 PF14 SCL / PF15 SDA (AF4);
 * USART6 PG14 TX / PG9 RX (AF7); ADC3 INP0 (PC2_C) / INP1 (PC3_C); all signals 33R + TPD4E05U06 ESD. */
#define EXP_SPI SPI5
#define EXP_CS0_PORT GPIOF
#define EXP_CS0_PIN GPIO_PIN_6
#define EXP_CS1_PORT GPIOF
#define EXP_CS1_PIN GPIO_PIN_10
#define EXP_I2C I2C4
#define EXP_UART USART6
#define EXP_PWR_EN_PORT GPIOG
#define EXP_PWR_EN_PIN GPIO_PIN_3    /* high = VSYS_EXP eFuse (1 A) + +3V3_EXP load switch on */
#define EXP_IO0_PORT GPIOF
#define EXP_IO0_PIN GPIO_PIN_12      /* TIM24_CH2 / ADC1_INP6 */
#define EXP_IO1_PORT GPIOF
#define EXP_IO1_PIN GPIO_PIN_13      /* TIM24_CH3 / ADC2_INP2 */
#define EXP_IO2_PORT GPIOF
#define EXP_IO2_PIN GPIO_PIN_5       /* ADC3_INP4 */
#define EXP_IO3_PORT GPIOG
#define EXP_IO3_PIN GPIO_PIN_4
#define EXP_IO4_PORT GPIOG
#define EXP_IO4_PIN GPIO_PIN_6
#define EXP_IO5_PORT GPIOG
#define EXP_IO5_PIN GPIO_PIN_7
#define SYNC_OUT_PORT GPIOG
#define SYNC_OUT_PIN GPIO_PIN_13     /* TIM23_CH2 (AF13) one-pulse at sweep start -> 74LVC1G125 -> pin 23 */
#define SYNC_IN_PORT GPIOF
#define SYNC_IN_PIN GPIO_PIN_11      /* TIM24_CH1 (AF14) capture / EXTI11, from 74LVC1G17 (pin 24) */

/* ---------------------------------------------------------------- reference clock */
#define CLK_SEL_PORT GPIOG
#define CLK_SEL_PIN GPIO_PIN_5       /* 0 = onboard 25 MHz XO (10k pull-down), 1 = external reference */
#define CLK_OUT_EN_N_PORT GPIOG
#define CLK_OUT_EN_N_PIN GPIO_PIN_2  /* 0 = drive the reference to the CLK_OUT SMA (10k pull-up = off) */
#define CLK_EXT_MON_PORT GPIOG
#define CLK_EXT_MON_PIN GPIO_PIN_8   /* TIM8_ETR (AF3): squared external reference, frequency check */

/* ---------------------------------------------------------------- memory add-on (J1104), OCTOSPIM port 2
 * PF4 CLK, PG12 NCS, PG15 DQS, PF0-PF3 IO0-3, PG0/PG1 IO4/5, PG10/PG11 IO6/7 (AF9, except PG10/PG12 AF3). */

#define PIN_SET(n) HAL_GPIO_WritePin(n##_PORT, n##_PIN, GPIO_PIN_SET)
#define PIN_CLR(n) HAL_GPIO_WritePin(n##_PORT, n##_PIN, GPIO_PIN_RESET)
#define PIN_READ(n) (HAL_GPIO_ReadPin(n##_PORT, n##_PIN) == GPIO_PIN_SET)

/* ---------------------------------------------------------------- memory placement
 * DMA buffers live in D2 SRAM (0x30000000, 32 KB) configured non-cacheable by the MPU. */
#define DMA_BUF __attribute__((section(".dma_buffer"), aligned(32)))
#define FAST_RAM __attribute__((section(".dtcm_data")))

void board_init(void);
void board_clock_init(void);
void board_mpu_init(void);
uint32_t board_uid_hash(void);
void board_error(const char *where);

extern uint32_t board_hse_hz;       /* HSE_VALUE: 25 MHz XO or the measured external reference */
extern SPI_HandleTypeDef h_spi_rf, h_spi_esp, h_spi_imu, h_spi_exp;
extern UART_HandleTypeDef h_uart_esp, h_uart_gnss, h_uart_exp;
extern I2C_HandleTypeDef h_i2c_sys, h_i2c_acc, h_i2c_exp;
extern ADC_HandleTypeDef h_adc1, h_adc2;
extern DMA_HandleTypeDef h_dma_adc, h_dma_gnss_rx, h_dma_esp_rx, h_dma_esp_spi_tx;
extern TIM_HandleTypeDef h_tim_adc, h_tim_settle, h_tim_time, h_tim_enc, h_tim_buzz;
extern TIM_HandleTypeDef h_tim_sync_out, h_tim_sync_in, h_tim_clkmon;   /* TIM23, TIM24, TIM8 */

/* Switch the reference mux (external = CLK_IN SMA) and re-program PLL1/PLL2 for hse_hz, running from HSI
 * during the change. On a lock failure the onboard 25 MHz XO is restored and false is returned. */
bool board_clock_reconfigure(uint32_t hse_hz, bool external);
extern SD_HandleTypeDef h_sd;


/* Independent watchdog: init once at start-up, kick every super-loop pass. */
void board_watchdog_init(void);
void board_watchdog_kick(void);
extern IWDG_HandleTypeDef h_iwdg;

#endif
