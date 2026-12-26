#include "link.h"

#include <stdarg.h>
#include <stdio.h>
#include <string.h>

#include "board.h"
#include "cmd.h"
#include "gpr_protocol.h"
#include "sdlog.h"

/* ---------------------------------------------------------------- TX: byte ring of encoded frames */
#define TXRING 32768u
static uint8_t s_ring[TXRING];            /* AXI SRAM */
static volatile uint32_t s_head, s_tail;  /* head = write, tail = read */
DMA_BUF static uint8_t s_spi_tx[LINK_SPI_XFER];
static volatile bool s_spi_busy;
static volatile bool s_hs;
static uint16_t s_seq;
static uint32_t s_dropped;
static uint32_t s_last_rx_ms;

/* ---------------------------------------------------------------- RX (UART1 DMA circular) */
#define RXBUF 2048u
DMA_BUF static uint8_t s_rx[RXBUF];
static volatile uint16_t s_rx_pos;
static uint16_t s_rx_rd;
static gpr_decoder_t s_dec;

static uint32_t ring_used(void)
{
    return (s_head - s_tail) & (TXRING - 1);
}

bool link_send_raw(const uint8_t *frame, uint32_t len)
{
    if (len >= TXRING - 1 - ring_used()) {
        s_dropped++;
        return false;
    }
    uint32_t h = s_head;
    for (uint32_t i = 0; i < len; i++)
        s_ring[(h + i) & (TXRING - 1)] = frame[i];
    __DMB();
    s_head = (h + len) & (TXRING - 1);
    return true;
}

bool link_send(uint8_t type, const void *payload, uint16_t len)
{
    static uint8_t f[GPR_HDR_SIZE + GPR_MAX_PAYLOAD + GPR_CRC_SIZE];
    uint32_t n = gpr_frame_encode(f, sizeof(f), type, 0, s_seq++, payload, len);
    if (!n)
        return false;
    if (type != GPR_MSG_LOG_TEXT)
        sdlog_write(f, n);
    return link_send_raw(f, n);
}

void link_log_raw(const uint8_t *frame, uint32_t len)
{
    sdlog_write(frame, len);
}

void link_printf(const char *fmt, ...)
{
    char buf[200];
    va_list ap;
    va_start(ap, fmt);
    int n = vsnprintf(buf, sizeof(buf), fmt, ap);
    va_end(ap);
    if (n > 0)
        link_send(GPR_MSG_LOG_TEXT, buf, (uint16_t)(n < (int)sizeof(buf) ? n : (int)sizeof(buf) - 1));
}

bool link_esp_connected(void)
{
    return (HAL_GetTick() - s_last_rx_ms) < 3000;
}

/* ---------------------------------------------------------------- SPI pump */
static void spi_kick(void)
{
    if (s_spi_busy || !PIN_READ(ESP_HS) || ring_used() == 0)
        return;
    uint32_t n = ring_used();
    if (n > LINK_SPI_XFER)
        n = LINK_SPI_XFER;
    uint32_t t = s_tail;
    for (uint32_t i = 0; i < n; i++)
        s_spi_tx[i] = s_ring[(t + i) & (TXRING - 1)];
    /* pad with zeros: the ESP32 decoder resynchronises on the magic */
    memset(s_spi_tx + n, 0, LINK_SPI_XFER - n);
    s_tail = (t + n) & (TXRING - 1);
    s_spi_busy = true;
    PIN_CLR(ESP_CS);
    if (HAL_SPI_Transmit_DMA(&h_spi_esp, s_spi_tx, LINK_SPI_XFER) != HAL_OK) {
        PIN_SET(ESP_CS);
        s_spi_busy = false;
    }
}

void link_on_spi_done(void)
{
    PIN_SET(ESP_CS);
    s_spi_busy = false;
}

void link_on_hs_rising(void)
{
    s_hs = true;
}

void link_on_uart_rx_event(uint16_t pos)
{
    s_rx_pos = pos;
}

void link_init(void)
{
    s_head = s_tail = 0;
    gpr_decoder_init(&s_dec);
    HAL_UARTEx_ReceiveToIdle_DMA(&h_uart_esp, s_rx, RXBUF);
    s_rx_rd = 0;
    __HAL_DMA_DISABLE_IT(&h_dma_esp_rx, DMA_IT_HT);
}

void link_poll(void)
{
    /* RX: consume new bytes from the circular DMA buffer */
    uint16_t pos = (uint16_t)(RXBUF - __HAL_DMA_GET_COUNTER(&h_dma_esp_rx));
    pos &= (RXBUF - 1);   /* NDTR reloads through 0 in circular mode: pos == RXBUF would never be reached by s_rx_rd */
    while (s_rx_rd != pos) {
        if (gpr_decoder_push(&s_dec, s_rx[s_rx_rd])) {
            const gpr_hdr_t *h = (const gpr_hdr_t *)s_dec.buf;
            s_last_rx_ms = HAL_GetTick();
            cmd_handle(h->type, h->seq, s_dec.buf + GPR_HDR_SIZE, h->len);
        }
        s_rx_rd = (uint16_t)((s_rx_rd + 1) % RXBUF);
    }
    /* TX */
    if (s_hs || PIN_READ(ESP_HS)) {
        s_hs = false;
        spi_kick();
    }
}

void link_uart_restart(void)
{
    /* Called from HAL_UART_ErrorCallback after the HAL has torn reception down (B7). */
    s_rx_rd = 0;
    gpr_decoder_init(&s_dec);
    HAL_UARTEx_ReceiveToIdle_DMA(&h_uart_esp, s_rx, RXBUF);
}

