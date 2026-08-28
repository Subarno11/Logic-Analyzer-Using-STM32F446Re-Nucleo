#include <SPI.h>

volatile byte receivedData;
volatile bool dataReady = false;

void setup() {
  Serial.begin(9600);
  
  // SPI hardware requires MISO to be explicitly set as OUTPUT on the Slave
  pinMode(MISO, OUTPUT);
  
  // Turn on SPI in Slave Mode by setting the SPI Enable (SPE) bit in the Control Register
  SPCR |= _BV(SPE);
  
  SPDR = 0x00;        // ← pre-load zero so MISO line doesn't float
  // Turn on SPI Interrupts so the ISR triggers whenever a byte arrives
  SPI.attachInterrupt();
  
  Serial.println("Slave Initialized. Waiting for data...");
}

// SPI Interrupt Service Routine (ISR)
// This functions runs automatically in the background when a byte is fully received
ISR(SPI_STC_vect) {
  receivedData = SPDR; // Read the byte from the SPI Data Register
  dataReady = true;    // Set a flag notifying the main loop
}

void loop() {
  // Check if a new byte has arrived
  if (dataReady) {
    Serial.print("Received: ");
    Serial.println(receivedData);
    
    dataReady = false; // Reset the flag
  }
}