/*
 * Timer_test.c
 *
 *  Created on: 08-Jun-2026
 *      Author: Subarno Pal
 */


#include "stm32f446xx.h"

TIM_Handle_t tim2_handle;

void LED_GPIO_Inits(void){
	GPIO_Handle_t led_handle;

	led_handle.pGPIOx = GPIOA;
	led_handle.GPIO_PinConfig.GPIO_PinMode = GPIO_MODE_OUT;
	led_handle.GPIO_PinConfig.GPIO_PinNumber = GPIO_PIN_NO_5;
	led_handle.GPIO_PinConfig.GPIO_PinOPType = GPIO_OP_TYPE_PP;
	led_handle.GPIO_PinConfig.GPIO_PinPuPdControl = GPIO_NO_PUPD;
	led_handle.GPIO_PinConfig.GPIO_PinSpeed = GPIO_SPEED_FAST;

	GPIO_Init(&led_handle);

}

void TIM2_Inits(){
	tim2_handle.pTIMx = TIM2;
	tim2_handle.TIM_Config.TIM_AutoReload = 999;
	tim2_handle.TIM_Config.TIM_Prescaler = 15999;

	TIM_Init(&tim2_handle);
}
int main(void){
	LED_GPIO_Inits();

	TIM2_Inits();

	TIM_UpdateInterruptControl(TIM2, ENABLE);

	TIM_IRQInterruptConfig(IRQ_NO_TIM2, ENABLE);

	TIM_PeripheralControl(TIM2, ENABLE);

	while(1);

	return 0;
}

void TIM2_IRQHandler(void){

	TIM_IRQHandling(&tim2_handle);

}

void TIM_ApplicationEventCallBack(TIM_Handle_t *pTIMHandle , uint8_t AppEv){
	if(AppEv == TIM_EVENT_UPDATE){
		GPIO_ToggleOutputPin(GPIOA, GPIO_PIN_NO_5);
	}

}
