/**
 * board_pins.h — 方案 A 无感 FOC AIO / STM32H743VIT6 (LQFP-100)
 *
 * 与 hw_a_foc_mpc/pinout_h743.md / .csv 一一对应。
 * 采样方案：2 相采样 + 第三相重构（iC = -(iA + iB)），谷底触发。
 * 本文件只定义引脚，不含初始化代码。
 */
#ifndef BOARD_PINS_H
#define BOARD_PINS_H

#include <stdint.h>

/* ---------------- 时钟 ---------------- */
#define BOARD_HSE_HZ            25000000UL
#define BOARD_SYSCLK_HZ        480000000UL

/* ---------------- 相电流采样 ---------------- */
/* 三路全采：ADC1 注入 = 4 轴 A 相；ADC2 注入 = 4 轴 B 相；ADC3 注入 = 4 轴 C 相。
 * 三路 ADC 均由 TIM1_TRGO（计数谷底）触发，注入序列各 4 个转换。
 * 注意：SVM 某相钳位 100% 时该相下桥不导通，必须插入 min-pulse（见 pinout 2.1.1）。 */
#define ADC_INJ_LEN                  4u

#define M1_SOA_PORT             GPIOA
#define M1_SOA_PIN              0u      /* PA0  ADC1_INP16 */
#define M1_SOA_ADC_CH           ADC_CHANNEL_16

#define M2_SOA_PORT             GPIOA
#define M2_SOA_PIN              1u      /* PA1  ADC1_INP17 */
#define M2_SOA_ADC_CH           ADC_CHANNEL_17

#define M3_SOA_PORT             GPIOA
#define M3_SOA_PIN              2u      /* PA2  ADC1_INP14 */
#define M3_SOA_ADC_CH           ADC_CHANNEL_14

#define M4_SOA_PORT             GPIOA
#define M4_SOA_PIN              3u      /* PA3  ADC1_INP15 */
#define M4_SOA_ADC_CH           ADC_CHANNEL_15

#define M1_SOB_PORT             GPIOC
#define M1_SOB_PIN              4u      /* PC4  ADC2_INP4 */
#define M1_SOB_ADC_CH           ADC_CHANNEL_4

#define M2_SOB_PORT             GPIOC
#define M2_SOB_PIN              5u      /* PC5  ADC2_INP8 */
#define M2_SOB_ADC_CH           ADC_CHANNEL_8

#define M3_SOB_PORT             GPIOB
#define M3_SOB_PIN              1u      /* PB1  ADC2_INP5 */
#define M3_SOB_ADC_CH           ADC_CHANNEL_5

#define M4_SOB_PORT             GPIOA
#define M4_SOB_PIN              4u      /* PA4  ADC2_INP18 */
#define M4_SOB_ADC_CH           ADC_CHANNEL_18

/* ADC3 只有 4 个模拟脚，全部给 SOC：PC0/PC1/PC2_C/PC3_C */
#define M1_SOC_PORT             GPIOC
#define M1_SOC_PIN              1u      /* PC1  ADC3_INP11 */
#define M1_SOC_ADC_CH           ADC_CHANNEL_11

#define M2_SOC_PORT             GPIOC
#define M2_SOC_PIN              2u      /* PC2_C ADC3_INP0 */
#define M2_SOC_ADC_CH           ADC_CHANNEL_0

#define M3_SOC_PORT             GPIOC
#define M3_SOC_PIN              3u      /* PC3_C ADC3_INP1 */
#define M3_SOC_ADC_CH           ADC_CHANNEL_1

#define M4_SOC_PORT             GPIOC
#define M4_SOC_PIN              0u      /* PC0  ADC3_INP10 */
#define M4_SOC_ADC_CH           ADC_CHANNEL_10

/* ---------------- 母线电压 ---------------- */
/* ADC3 已被 SOC 占满，VBUS 走 ADC1 常规组 + DMA */
#define ADC_VBUS_PORT           GPIOA
#define ADC_VBUS_PIN            5u      /* PA5  ADC1_INP19 */
#define ADC_VBUS_ADC_CH         ADC_CHANNEL_19
#define VBUS_DIV_R_TOP_OHM      10000u
#define VBUS_DIV_R_BOT_OHM      3000u
#define VBUS_FULL_SCALE_V       12.6f

/* ---------------- PWM（3-PWM 模式，中心对齐，20 kHz） ---------------- */
#define FOC_PWM_HZ              20000u
#define FOC_DUTY_MAX            0.92f   /* 保证谷底低边窗口 >= 2 us */

#define M1_PWM_A_PORT           GPIOA   /* TIM1_CH1  PA8  */
#define M1_PWM_A_PIN            8u
#define M1_PWM_B_PORT           GPIOA   /* TIM1_CH2  PA9  */
#define M1_PWM_B_PIN            9u
#define M1_PWM_C_PORT           GPIOA   /* TIM1_CH3  PA10 */
#define M1_PWM_C_PIN            10u
#define M1_PWM_TIM              TIM1

#define M2_PWM_A_PORT           GPIOC   /* TIM8_CH1  PC6 */
#define M2_PWM_A_PIN            6u
#define M2_PWM_B_PORT           GPIOC   /* TIM8_CH2  PC7 */
#define M2_PWM_B_PIN            7u
#define M2_PWM_C_PORT           GPIOC   /* TIM8_CH3  PC8 */
#define M2_PWM_C_PIN            8u
#define M2_PWM_TIM              TIM8

#define M3_PWM_A_PORT           GPIOB   /* TIM4_CH1  PB6 */
#define M3_PWM_A_PIN            6u
#define M3_PWM_B_PORT           GPIOB   /* TIM4_CH2  PB7 */
#define M3_PWM_B_PIN            7u
#define M3_PWM_C_PORT           GPIOB   /* TIM4_CH3  PB8 */
#define M3_PWM_C_PIN            8u
#define M3_PWM_TIM              TIM4

#define M4_PWM_A_PORT           GPIOA   /* TIM3_CH1  PA6 */
#define M4_PWM_A_PIN            6u
#define M4_PWM_B_PORT           GPIOA   /* TIM3_CH2  PA7 */
#define M4_PWM_B_PIN            7u
#define M4_PWM_C_PORT           GPIOB   /* TIM3_CH3  PB0 */
#define M4_PWM_C_PIN            0u
#define M4_PWM_TIM              TIM3

/* ---------------- DRV8316 控制 / 故障 ---------------- */
#define DRV_EN_PORT             GPIOD   /* PD1：4 颗 INLx 并联，高 = 三相使能 */
#define DRV_EN_PIN              1u

#define DRV_NFAULT_PORT         GPIOD   /* PD0：4 颗 nFAULT 线与，EXTI0 */
#define DRV_NFAULT_PIN          0u
#define DRV_NFAULT_EXTI         EXTI_LINE_0
#define DRV_NFAULT_PULLUP_OHM   10000u

/* SPI2：4 颗 DRV8316R 共用总线，独立片选 */
#define DRV_SPI                 SPI2
#define DRV_CS1_PORT            GPIOE   /* PE4 */
#define DRV_CS1_PIN             4u
#define DRV_CS2_PORT            GPIOE   /* PE7 */
#define DRV_CS2_PIN             7u
#define DRV_CS3_PORT            GPIOE   /* PE8 */
#define DRV_CS3_PIN             8u
#define DRV_CS4_PORT            GPIOE   /* PE9 */
#define DRV_CS4_PIN             9u

#define DRV_SPI_SCK_PORT        GPIOB   /* PB13 */
#define DRV_SPI_SCK_PIN         13u
#define DRV_SPI_MISO_PORT       GPIOB   /* PB14 */
#define DRV_SPI_MISO_PIN        14u
#define DRV_SPI_MOSI_PORT       GPIOB   /* PB15 */
#define DRV_SPI_MOSI_PIN        15u

/* CSA 增益：0.15 V/A（±11 A，6 A/轴 必须用此档，0.3 V/A 只能 ±5.5 A） */
#define DRV_CSA_GAIN_VA         0.15f

/* ---------------- IMU（SPI1） ---------------- */
#define IMU_SPI                 SPI1
#define IMU_SCK_PORT            GPIOB   /* PB3 */
#define IMU_SCK_PIN             3u
#define IMU_MISO_PORT           GPIOB   /* PB4 */
#define IMU_MISO_PIN            4u
#define IMU_MOSI_PORT           GPIOB   /* PB5 */
#define IMU_MOSI_PIN            5u
#define IMU_CS_PORT             GPIOA   /* PA15 */
#define IMU_CS_PIN              15u
#define IMU_INT_PORT            GPIOD   /* PD2 */
#define IMU_INT_PIN             2u
#define IMU_INT_EXTI            EXTI_LINE_2

/* ---------------- 黑匣子 Flash（QUADSPI） ---------------- */
#define QSPI_CLK_PORT           GPIOB   /* PB2  */
#define QSPI_CLK_PIN            2u
#define QSPI_NCS_PORT           GPIOB   /* PB10 */
#define QSPI_NCS_PIN            10u
#define QSPI_IO0_PORT           GPIOD   /* PD11 */
#define QSPI_IO0_PIN            11u
#define QSPI_IO1_PORT           GPIOD   /* PD12 */
#define QSPI_IO1_PIN            12u
#define QSPI_IO2_PORT           GPIOE   /* PE2  */
#define QSPI_IO2_PIN            2u
#define QSPI_IO3_PORT           GPIOD   /* PD13 */
#define QSPI_IO3_PIN            13u

/* ---------------- 串口 ---------------- */
#define ELRS_UART               USART2  /* PD5/PD6 */
#define ELRS_TX_PORT            GPIOD
#define ELRS_TX_PIN             5u
#define ELRS_RX_PORT            GPIOD
#define ELRS_RX_PIN             6u

#define DBG_UART                USART3  /* PD8/PD9 */
#define DBG_TX_PORT             GPIOD
#define DBG_TX_PIN              8u
#define DBG_RX_PORT             GPIOD
#define DBG_RX_PIN              9u

/* ---------------- USB / 调试 / 状态 ---------------- */
#define USB_DM_PORT             GPIOA   /* PA11 */
#define USB_DM_PIN              11u
#define USB_DP_PORT             GPIOA   /* PA12 */
#define USB_DP_PIN              12u

#define SWDIO_PORT              GPIOA   /* PA13 */
#define SWDIO_PIN               13u
#define SWCLK_PORT              GPIOA   /* PA14 */
#define SWCLK_PIN               14u
#define NRST_PORT               GPIOA   /* NRST 引脚 14（非 GPIO） */

#define STATUS_LED_PORT         GPIOE   /* PE15 */
#define STATUS_LED_PIN          15u

#endif /* BOARD_PINS_H */
