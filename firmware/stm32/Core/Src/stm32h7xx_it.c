/* Interrupt handlers and HAL callbacks. */
#include "board.h"
#include "../../app/expansion.h"
#include "../../app/link.h"
#include "../../app/pdsink.h"
#include "../../app/pod.h"
#include "../../app/refclk.h"
#include "../../app/timebase.h"
#include "../../app/ui.h"
#include "../../nav/gnss.h"
#include "../../nav/navtask.h"
#include "../../radar/sweep.h"

/* ---------------------------------------------------------------- Cortex-M7 */
/* NMI: clock security system (HSE / external reference lost) -> hardware already runs on HSI */
void NMI_Handler(void) { HAL_RCC_NMI_IRQHandler(); }
void HAL_RCC_CSSCallback(void) { refclk_on_css(); }
void HardFault_Handler(void) { board_error("hardfault"); }
void MemManage_Handler(void) { board_error("memmanage"); }
void BusFault_Handler(void) { board_error("busfault"); }
void UsageFault_Handler(void) { board_error("usagefault"); }
void SVC_Handler(void) {}
void DebugMon_Handler(void) {}
void PendSV_Handler(void) {}
void SysTick_Handler(void) { HAL_IncTick(); }

/* ---------------------------------------------------------------- peripherals */
void DMA2_Stream0_IRQHandler(void) { HAL_DMA_IRQHandler(&h_dma_adc); }
void DMA1_Stream1_IRQHandler(void) { HAL_DMA_IRQHandler(&h_dma_gnss_rx); }
void DMA1_Stream2_IRQHandler(void) { HAL_DMA_IRQHandler(&h_dma_esp_rx); }
void DMA1_Stream3_IRQHandler(void) { HAL_DMA_IRQHandler(&h_dma_esp_spi_tx); }
void SPI4_IRQHandler(void) { HAL_SPI_IRQHandler(&h_spi_esp); }
void USART1_IRQHandler(void) { HAL_UART_IRQHandler(&h_uart_esp); }
void USART2_IRQHandler(void) { HAL_UART_IRQHandler(&h_uart_gnss); }
void TIM7_IRQHandler(void) { HAL_TIM_IRQHandler(&h_tim_settle); }
void TIM2_IRQHandler(void) { HAL_TIM_IRQHandler(&h_tim_time); }
void TIM24_IRQHandler(void) { HAL_TIM_IRQHandler(&h_tim_sync_in); }
void SDMMC1_IRQHandler(void) { HAL_SD_IRQHandler(&h_sd); }

void EXTI3_IRQHandler(void) { HAL_GPIO_EXTI_IRQHandler(TRIG_N_PIN); }
void EXTI4_IRQHandler(void) { HAL_GPIO_EXTI_IRQHandler(MARK_N_PIN); }
void EXTI9_5_IRQHandler(void)
{
    HAL_GPIO_EXTI_IRQHandler(ACC_INT_PIN);  /* PD7 */
    HAL_GPIO_EXTI_IRQHandler(IMU_INT_PIN);  /* PB8 */
    HAL_GPIO_EXTI_IRQHandler(MAG_DRDY_PIN); /* PB9 */
}
void EXTI15_10_IRQHandler(void)
{
    HAL_GPIO_EXTI_IRQHandler(CHG_INT_N_PIN); /* PD12 */
    HAL_GPIO_EXTI_IRQHandler(PD_INT_N_PIN);  /* PD13 */
    HAL_GPIO_EXTI_IRQHandler(ESP_HS_PIN);    /* PE15 */
}

/* ---------------------------------------------------------------- HAL callbacks */
void HAL_GPIO_EXTI_Callback(uint16_t pin)
{
    switch (pin) {
    case TRIG_N_PIN:
        sweep_on_trigger_edge();
        break;
    case MARK_N_PIN:
        ui_on_mark();
        break;
    case IMU_INT_PIN:
        navtask_on_imu_drdy();
        break;
    case MAG_DRDY_PIN:
        navtask_on_mag_drdy();
        break;
    case ACC_INT_PIN:
        pod_on_int();
        break;
    case ESP_HS_PIN:
        link_on_hs_rising();
        break;
    case PD_INT_N_PIN:
        pdsink_on_alert();
        break;
    default:
        break;
    }
}

void HAL_ADC_ConvCpltCallback(ADC_HandleTypeDef *h)
{
    if (h == &h_adc1)
        sweep_on_capture_done();
}

void HAL_ADC_ErrorCallback(ADC_HandleTypeDef *h)
{
    if (h == &h_adc1)
        sweep_on_capture_done(); /* treat as a (possibly corrupt) step; the peak/unlock flags catch it */
}

void HAL_TIM_PeriodElapsedCallback(TIM_HandleTypeDef *h)
{
    if (h == &h_tim_settle)
        sweep_on_settle_done();
    else if (h == &h_tim_time)
        timebase_on_overflow();
}

void HAL_TIM_IC_CaptureCallback(TIM_HandleTypeDef *h)
{
    if (h == &h_tim_time && h->Channel == HAL_TIM_ACTIVE_CHANNEL_1)
        gnss_on_pps_capture(HAL_TIM_ReadCapturedValue(h, TIM_CHANNEL_1));
    else if (h == &h_tim_sync_in && h->Channel == HAL_TIM_ACTIVE_CHANNEL_1)
        exp_on_sync_in(HAL_TIM_ReadCapturedValue(h, TIM_CHANNEL_1));
}

void HAL_SPI_TxCpltCallback(SPI_HandleTypeDef *h)
{
    if (h == &h_spi_esp)
        link_on_spi_done();
}

void HAL_SPI_ErrorCallback(SPI_HandleTypeDef *h)
{
    if (h == &h_spi_esp)
        link_on_spi_done();
}

void HAL_UARTEx_RxEventCallback(UART_HandleTypeDef *h, uint16_t pos)
{
    if (h == &h_uart_esp)
        link_on_uart_rx_event(pos);
}

/* B7: the HAL ends DMA reception on any UART error while DMAR is set (overrun, framing, noise) and
 * calls this hook. The weak default does nothing, so reception stayed dead for the rest of the
 * session - and an overrun is near certain on the GNSS link, which changes baud rate at start-up.
 * Clear the flags and restart the circular receive. The consumers derive their read pointer from
 * the DMA counter, so restarting from the top of the buffer is the correct recovery: reset the
 * decoder's read index too, via the same entry points used at init. */
void HAL_UART_ErrorCallback(UART_HandleTypeDef *h)
{
    __HAL_UART_CLEAR_OREFLAG(h);
    __HAL_UART_CLEAR_NEFLAG(h);
    __HAL_UART_CLEAR_FEFLAG(h);
    __HAL_UART_CLEAR_PEFLAG(h);
    h->ErrorCode = HAL_UART_ERROR_NONE;
    if (h == &h_uart_esp)
        link_uart_restart();
    else if (h == &h_uart_gnss)
        gnss_uart_restart();
}

