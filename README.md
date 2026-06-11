# STM32 Logic Analyzer

A custom Logic Analyzer built using the **STM32F446RE Nucleo** board and a **Python GUI** for real-time digital signal visualization and protocol analysis.

## Features

* 4 - channel digital signal capture
* UART and I²C protocol analysis
* Real-time waveform visualization
* Python-based desktop GUI
* Custom STM32 peripheral drivers

## Firmware Highlights

The firmware is built entirely on top of a self-developed STM32 driver library without using HAL. The project includes custom drivers for:

* GPIO
* RCC
* USART
* SPI
* I²C
* TIM2

A timer-driven sampling engine periodically captures GPIO states and streams the acquired data to the host PC for visualization and decoding.

## Tech Stack

**Firmware**

* Embedded C
* STM32F446RE
* STM32CubeIDE

**Desktop Application**

* Python
* PyQtGraph
* PySerial

## Future Improvements
* Making it more reliable by using DMA and increasing the clock speed for precise Sampling
* Including more protocols SPI , CAN... 
<br>

