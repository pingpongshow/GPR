"""Check every STM32 alternate-function assignment against ST's open pin database (data/STM32H723ZGTx.xml)."""
import os
import re
import sys

NEED = {'PA0': 'TIM2_CH1', 'PA1': 'TIM2_CH2', 'PA2': 'USART2_TX', 'PA3': 'USART2_RX', 'PA5': 'SPI1_SCK',
        'PA7': 'SPI1_MOSI', 'PA8': 'TIM1_CH1', 'PA9': 'USART1_TX', 'PA10': 'USART1_RX', 'PA11': 'USB_OTG_HS_DM',
        'PA12': 'USB_OTG_HS_DP', 'PA13': 'DEBUG_JTMS-SWDIO', 'PA14': 'DEBUG_JTCK-SWCLK', 'PB3': 'DEBUG_JTDO-SWO',
        'PB6': 'I2C1_SCL', 'PB7': 'I2C1_SDA', 'PB10': 'I2C2_SCL', 'PB11': 'I2C2_SDA', 'PB12': 'SPI2_NSS',
        'PB13': 'SPI2_SCK', 'PB14': 'SPI2_MISO', 'PB15': 'SPI2_MOSI', 'PC4': 'ADC1_INP4', 'PC5': 'ADC1_INN4',
        'PB1': 'ADC2_INP5', 'PB0': 'ADC2_INN5', 'PC0': 'ADC1_INP10', 'PC6': 'TIM3_CH1', 'PC7': 'TIM3_CH2',
        'PC8': 'SDMMC1_D0', 'PC9': 'SDMMC1_D1', 'PC10': 'SDMMC1_D2', 'PC11': 'SDMMC1_D3', 'PC12': 'SDMMC1_CK',
        'PD2': 'SDMMC1_CMD', 'PE11': 'SPI4_NSS', 'PE12': 'SPI4_SCK', 'PE13': 'SPI4_MISO', 'PE14': 'SPI4_MOSI',
        'PH0': 'RCC_OSC_IN', 'PC14': 'RCC_OSC32_IN', 'PC15': 'RCC_OSC32_OUT',
        # LQFP-144 additions: memory add-on (OCTOSPIM port 2), expansion bus, sync, reference clock
        'PF4': 'OCTOSPIM_P2_CLK', 'PG12': 'OCTOSPIM_P2_NCS', 'PG15': 'OCTOSPIM_P2_DQS',
        'PF0': 'OCTOSPIM_P2_IO0', 'PF1': 'OCTOSPIM_P2_IO1', 'PF2': 'OCTOSPIM_P2_IO2', 'PF3': 'OCTOSPIM_P2_IO3',
        'PG0': 'OCTOSPIM_P2_IO4', 'PG1': 'OCTOSPIM_P2_IO5', 'PG10': 'OCTOSPIM_P2_IO6', 'PG11': 'OCTOSPIM_P2_IO7',
        'PF7': 'SPI5_SCK', 'PF8': 'SPI5_MISO', 'PF9': 'SPI5_MOSI', 'PF6': 'SPI5_NSS',
        'PF14': 'I2C4_SCL', 'PF15': 'I2C4_SDA', 'PG14': 'USART6_TX', 'PG9': 'USART6_RX',
        'PG13': 'TIM23_CH2', 'PF11': 'TIM24_CH1', 'PF12': 'TIM24_CH2', 'PF13': 'TIM24_CH3', 'PG8': 'TIM8_ETR',
        'PC2_C': 'ADC3_INP0', 'PC3_C': 'ADC3_INP1', 'PF5': 'ADC3_INP4'}


def check(xml):
    x = open(xml).read()
    pins = {}
    for m in re.finditer(r'<Pin Name="([^"]+)" Position="(\d+)" Type="([^"]+)"[^>]*?(?:/>|>(.*?)</Pin>)', x, re.S):
        name = m.group(1).split('-')[0].split(' ')[0].split('(')[0]
        pins[name] = (m.group(2), re.findall(r'<Signal Name="([^"]+)"', m.group(4) or ''))
    rows, bad = [], 0
    for p, sig in NEED.items():
        pos, sigs = pins.get(p, ('?', []))
        ok = sig in sigs
        bad += not ok
        rows.append((p, pos, sig, ok))
    return rows, bad


if __name__ == '__main__':
    rows, bad = check(os.path.join(os.path.dirname(__file__), 'data', 'STM32H723ZGTx.xml'))
    for r in rows:
        print(*r)
    sys.exit(1 if bad else 0)
