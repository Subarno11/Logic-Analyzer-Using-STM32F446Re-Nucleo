/*
 * LogicAnalyzer_main.c
 *
 *  Created on: 05-Jun-2026
 *      Author: Subarno Pal
 */

#include "stm32f446xx.h"

/*
 * Useful Macros
 */
#define CHANNEL_PORT             GPIOC

#define CHANNEL_PIN_CH0          GPIO_PIN_NO_0
#define CHANNEL_PIN_CH1          GPIO_PIN_NO_1
#define CHANNEL_PIN_CH2          GPIO_PIN_NO_2
#define CHANNEL_PIN_CH3          GPIO_PIN_NO_3

#define BUFFER_SIZE              5000

/*
 * Trigger Configuration —
 * TRIGGER_CHANNEL : 0 = CH0, 1 = CH1, 2 = CH2, 3 = CH3
 * TRIGGER_EDGE    : 1 = Rising Edge,  0 = Falling Edge
 *
 * Recommended settings:
 *   UART           -> TRIGGER_EDGE 0  (falling = start bit)
 *   SPI  (SCLK)    -> TRIGGER_EDGE 1  (rising  = clock)
 *   I2C  (SDA)     -> TRIGGER_EDGE 0  (falling = START condition)
 */
#define TRIGGER_CHANNEL          0
#define TRIGGER_EDGE             0

#define PRE_TRIGGER_SAMPLES      1000    // samples before trigger point
#define POST_TRIGGER_SAMPLES     4000    // samples after  trigger point

/*
 * GPIOs Used:
 * PC0 -> Channel-0
 * PC1 -> Channel-1
 * PC2 -> Channel-2
 * PC3 -> Channel-3
 *
 * PA2 -> USART2_TX to PC
 * PA3 -> USART2_RX to PC
 */

/* ── Buffers & State ─────────────────────────────────────────────────── */
volatile uint8_t  capture_buffer[BUFFER_SIZE];

volatile uint16_t circ_index      = 0;
volatile uint8_t  triggered       = 0;
volatile uint16_t post_trig_count = 0;
volatile uint8_t  capture_done    = 0;
volatile uint8_t  prev_trig_bit   = 0;

/* ── Peripheral Handles ──────────────────────────────────────────────── */
USART_Handle_t usart2_handle;
TIM_Handle_t   tim2_handle;


/* ── GPIO Init: Analog Input Channels ───────────────────────────────── */
void Channel_GPIO_Inits(void)
{
    GPIO_Handle_t channel_handle;

    channel_handle.pGPIOx                          = CHANNEL_PORT;
    channel_handle.GPIO_PinConfig.GPIO_PinMode     = GPIO_MODE_IN;
    channel_handle.GPIO_PinConfig.GPIO_PinOPType   = GPIO_OP_TYPE_PP;
    channel_handle.GPIO_PinConfig.GPIO_PinPuPdControl = GPIO_NO_PUPD;
    channel_handle.GPIO_PinConfig.GPIO_PinSpeed    = GPIO_SPEED_FAST;

    channel_handle.GPIO_PinConfig.GPIO_PinNumber   = CHANNEL_PIN_CH0;
    GPIO_Init(&channel_handle);

    channel_handle.GPIO_PinConfig.GPIO_PinNumber   = CHANNEL_PIN_CH1;
    GPIO_Init(&channel_handle);

    channel_handle.GPIO_PinConfig.GPIO_PinNumber   = CHANNEL_PIN_CH2;
    GPIO_Init(&channel_handle);

    channel_handle.GPIO_PinConfig.GPIO_PinNumber   = CHANNEL_PIN_CH3;
    GPIO_Init(&channel_handle);
}


/* ── GPIO Init: USART2 Pins ──────────────────────────────────────────── */
void USART2_GPIOInit(void)
{
    GPIO_Handle_t usart_gpios;

    usart_gpios.pGPIOx                                = GPIOA;
    usart_gpios.GPIO_PinConfig.GPIO_PinMode           = GPIO_MODE_ALTFN;
    usart_gpios.GPIO_PinConfig.GPIO_PinOPType         = GPIO_OP_TYPE_PP;
    usart_gpios.GPIO_PinConfig.GPIO_PinPuPdControl    = GPIO_PU;
    usart_gpios.GPIO_PinConfig.GPIO_PinSpeed          = GPIO_SPEED_FAST;
    usart_gpios.GPIO_PinConfig.GPIO_PinAltFunMode     = GPIO_PIN_ALTFN_7;

    // PA2 -> USART2 TX
    usart_gpios.GPIO_PinConfig.GPIO_PinNumber         = GPIO_PIN_NO_2;
    GPIO_Init(&usart_gpios);

    // PA3 -> USART2 RX
    usart_gpios.GPIO_PinConfig.GPIO_PinNumber         = GPIO_PIN_NO_3;
    GPIO_Init(&usart_gpios);
}


/* ── USART2 Init ─────────────────────────────────────────────────────── */
void USART2_Init(void)
{
    usart2_handle.pUSARTx                            = USART2;
    usart2_handle.USART_Config.USART_Baud            = USART_STD_BAUD_115200;
    usart2_handle.USART_Config.USART_HWFlowControl   = USART_HW_FLOW_CTRL_NONE;
    usart2_handle.USART_Config.USART_Mode            = USART_MODE_ONLY_TX;
    usart2_handle.USART_Config.USART_NoOfStopBits    = USART_STOPBITS_1;
    usart2_handle.USART_Config.USART_ParityControl   = USART_PARITY_DISABLE;
    usart2_handle.USART_Config.USART_WordLength      = USART_WORDLEN_8BITS;

    USART_Init(&usart2_handle);
}


/* ── TIM2 Init: 4 µs sampling interval ──────────────────────────────── */
void TIM2_Inits(void)
{
    tim2_handle.pTIMx                    = TIM2;
    tim2_handle.TIM_Config.TIM_AutoReload = 7;
    tim2_handle.TIM_Config.TIM_Prescaler  = 0;  // 4 µs interval @ system clock

    TIM_Init(&tim2_handle);
}


/* ── Helper: reset all capture state ────────────────────────────────── */
void Reset_Capture(void)
{
    triggered       = 0;
    post_trig_count = 0;
    capture_done    = 0;
    circ_index      = 0;
    prev_trig_bit   = 0;
    TIM2->TIM_CNT   = 0;
}


/* ── Main ────────────────────────────────────────────────────────────── */
int main(void)
{
    Channel_GPIO_Inits();

    USART2_GPIOInit();
    USART2_Init();
    USART_PeripheralControl(USART2, ENABLE);

    TIM2_Inits();
    TIM_UpdateInterruptControl(TIM2, ENABLE);
    TIM_IRQInterruptConfig(IRQ_NO_TIM2, ENABLE);

    while(1)
    {
        // ── Arm the trigger ──
        Reset_Capture();
        TIM_PeripheralControl(TIM2, ENABLE);

        // ── Wait until pre+post capture is complete ──
        while(!capture_done);

        // ── Rearrange circular buffer into linear order ──
        // The oldest sample is at (circ_index % BUFFER_SIZE)
        // After reordering: index 0        = oldest (PRE_TRIGGER_SAMPLES ago)
        //                   index 1000     = trigger point
        //                   index 4999     = newest
        uint8_t  ordered_buffer[BUFFER_SIZE];
        uint16_t start_idx = circ_index % BUFFER_SIZE;

        for(uint16_t i = 0; i < BUFFER_SIZE; i++)
        {
            ordered_buffer[i] = capture_buffer[(start_idx + i) % BUFFER_SIZE];
        }

        // ── Send over USART ──
        uint8_t start_marker = 0xAA;
        USART_SendData(&usart2_handle, &start_marker, 1);
        USART_SendData(&usart2_handle, ordered_buffer, BUFFER_SIZE);
    }

    return 0;
}


/* ── TIM2 IRQ Handler ────────────────────────────────────────────────── */
void TIM2_IRQHandler(void)
{
    TIM_IRQHandling(&tim2_handle);
}


/* ── Timer Callback: sampling + trigger logic ────────────────────────── */
void TIM_ApplicationEventCallBack(TIM_Handle_t *pTIMHandle, uint8_t AppEv)
{
    if(AppEv == TIM_EVENT_UPDATE)
    {
        if(capture_done) return;   // safety guard

        // Read all 4 channels in one shot
        uint8_t sample   = (uint8_t)(CHANNEL_PORT->IDR & 0x0F);
        uint8_t trig_bit = (sample >> TRIGGER_CHANNEL) & 1;

        if(!triggered)
        {
            // ── Pre-trigger: fill circular buffer continuously ──
            capture_buffer[circ_index % BUFFER_SIZE] = sample;
            circ_index++;

            // Only arm the trigger edge detector after the
            // pre-trigger region is fully filled
            if(circ_index >= PRE_TRIGGER_SAMPLES)
            {
                // Detect configured edge
#if TRIGGER_EDGE == 1
                if(prev_trig_bit == 0 && trig_bit == 1)   // Rising edge
#else
                if(prev_trig_bit == 1 && trig_bit == 0)   // Falling edge
#endif
                {
                    triggered = 1;
                    post_trig_count = 0;
                }
            }
        }
        else
        {
            // ── Post-trigger: fill remaining samples ──
            capture_buffer[circ_index % BUFFER_SIZE] = sample;
            circ_index++;
            post_trig_count++;

            if(post_trig_count >= POST_TRIGGER_SAMPLES)
            {
                capture_done = 1;
                TIM_PeripheralControl(TIM2, DISABLE);
            }
        }

        prev_trig_bit = trig_bit;
    }
}
