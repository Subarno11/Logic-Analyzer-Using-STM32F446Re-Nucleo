/*

 * LogicAnalyzer_main.c

 *

 *  Created on: 05-Jun-2026

 *      Author: Subarno Pal

 */

#include "stm32f446xx.h"

//extern void initialise_monitor_handles();



/*

 * Usefull Macros

 */

#define CHANNEL_PORT			GPIOC

#define CHANNEL_PIN_CH0			GPIO_PIN_NO_0

#define CHANNEL_PIN_CH1			GPIO_PIN_NO_1

#define CHANNEL_PIN_CH2			GPIO_PIN_NO_2

#define CHANNEL_PIN_CH3			GPIO_PIN_NO_3

#define BUFFER_SIZE 			5000



volatile uint8_t capture_buffer[BUFFER_SIZE];

volatile uint16_t sample_index = 0;





USART_Handle_t usart2_handle;

TIM_Handle_t tim2_handle;



volatile uint8_t CH0_data;

volatile uint8_t CH1_data;

volatile uint8_t CH2_data;

volatile uint8_t CH3_data;

volatile uint8_t final_data;

/*

 * GPIOs Used :

 * PC0 -> Channel-0

 * PC1 -> Channel-1

 * PC2 -> Channel-2

 * PC3 -> Channel-3

 *

 * PA2 -> USART2_TX to PC

 * PA3 -> USART2_RX to PC

 */



void Channel_GPIO_Inits(void){

	GPIO_Handle_t channel_handle;



	channel_handle.pGPIOx = CHANNEL_PORT;

	channel_handle.GPIO_PinConfig.GPIO_PinMode = GPIO_MODE_IN;

	channel_handle.GPIO_PinConfig.GPIO_PinOPType = GPIO_OP_TYPE_PP;

	channel_handle.GPIO_PinConfig.GPIO_PinPuPdControl = GPIO_NO_PUPD;

	channel_handle.GPIO_PinConfig.GPIO_PinSpeed = GPIO_SPEED_FAST;



	//For CH-0

	channel_handle.GPIO_PinConfig.GPIO_PinNumber = CHANNEL_PIN_CH0;

	GPIO_Init(&channel_handle);



	//For CH-1

	channel_handle.GPIO_PinConfig.GPIO_PinNumber = CHANNEL_PIN_CH1;

	GPIO_Init(&channel_handle);



	//For CH-2

	channel_handle.GPIO_PinConfig.GPIO_PinNumber = CHANNEL_PIN_CH2;

	GPIO_Init(&channel_handle);



	//For CH-3

	channel_handle.GPIO_PinConfig.GPIO_PinNumber = CHANNEL_PIN_CH3;

	GPIO_Init(&channel_handle);

}



void USART2_GPIOInit(void){

	GPIO_Handle_t usart_gpios;



	usart_gpios.pGPIOx = GPIOA;



	usart_gpios.GPIO_PinConfig.GPIO_PinMode = GPIO_MODE_ALTFN;

	usart_gpios.GPIO_PinConfig.GPIO_PinOPType = GPIO_OP_TYPE_PP;

	usart_gpios.GPIO_PinConfig.GPIO_PinPuPdControl = GPIO_PU;

	usart_gpios.GPIO_PinConfig.GPIO_PinSpeed = GPIO_SPEED_FAST;

	usart_gpios.GPIO_PinConfig.GPIO_PinAltFunMode = GPIO_PIN_ALTFN_7;



	//Initializing PA2 -> USART2 Tx

	usart_gpios.GPIO_PinConfig.GPIO_PinNumber = GPIO_PIN_NO_2;

	GPIO_Init(&usart_gpios);



	//Initializing PA3 -> USART2 Rx

	usart_gpios.GPIO_PinConfig.GPIO_PinNumber = GPIO_PIN_NO_3;

	GPIO_Init(&usart_gpios);

}



void USART2_Init(void){

	usart2_handle.pUSARTx = USART2;

	usart2_handle.USART_Config.USART_Baud = USART_STD_BAUD_115200;

	usart2_handle.USART_Config.USART_HWFlowControl = USART_HW_FLOW_CTRL_NONE;

	usart2_handle.USART_Config.USART_Mode = USART_MODE_ONLY_TX;

	usart2_handle.USART_Config.USART_NoOfStopBits = USART_STOPBITS_1;

	usart2_handle.USART_Config.USART_ParityControl = USART_PARITY_DISABLE;

	usart2_handle.USART_Config.USART_WordLength = USART_WORDLEN_8BITS;



	USART_Init(&usart2_handle);



}



void TIM2_Inits(){

	tim2_handle.pTIMx = TIM2;

	tim2_handle.TIM_Config.TIM_AutoReload = 7;

	tim2_handle.TIM_Config.TIM_Prescaler = 0; //Values configured such that Sampling Interval = 4 us



	TIM_Init(&tim2_handle);

}



void delay(){

	for(uint32_t i =0; i< 50000; i++){

		//Wait

	}

}



int main(){



	//initialise_monitor_handles();



	//printf("Program is running\n");



	Channel_GPIO_Inits();



	USART2_GPIOInit();



	USART2_Init();



	USART_PeripheralControl(USART2, ENABLE);



	TIM2_Inits();



	TIM_UpdateInterruptControl(TIM2, ENABLE);



	TIM_IRQInterruptConfig(IRQ_NO_TIM2, ENABLE);



	TIM_PeripheralControl(TIM2, ENABLE);

	while(1)

	{

	    while(sample_index < BUFFER_SIZE)

	    {

	    	//Trigger the ISR untill required number of Samples reached

	    }



	    TIM_PeripheralControl(TIM2, DISABLE);



	    uint8_t start = 0xAA;

	    USART_SendData(&usart2_handle,&start,1);



	    USART_SendData(&usart2_handle, (uint8_t *)capture_buffer, BUFFER_SIZE);



	    sample_index = 0;



	    TIM2->TIM_CNT = 0;

	    TIM_PeripheralControl(TIM2, ENABLE);

	}



	return 0;

}



void TIM2_IRQHandler(void){



	TIM_IRQHandling(&tim2_handle);



}



void TIM_ApplicationEventCallBack(TIM_Handle_t *pTIMHandle , uint8_t AppEv){

	if(AppEv == TIM_EVENT_UPDATE){

		if(sample_index < BUFFER_SIZE){

			// OPTIMIZED: Read the entire input port in one go.

			// PC0, PC1, PC2, PC3 are the lowest 4 bits of GPIOC->IDR.

			// Mask with 0x0F to get all 4 channels instantly!

			capture_buffer[sample_index++] = (uint8_t)(CHANNEL_PORT->IDR & 0x0F);

		}



		if(sample_index >= BUFFER_SIZE){

			TIM_PeripheralControl(TIM2, DISABLE);

		}

	}

}
